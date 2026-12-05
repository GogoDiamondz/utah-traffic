"""Map tract demand to the road network and calculate single-segment closures."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import Point


ROOT = Path(__file__).resolve().parents[1]
RESULT_COLUMNS = [
    "seg_id",
    "name",
    "highway",
    "baseline_volume",
    "added_person_minutes",
    "stranded_workers",
    "avg_delay_min",
    "near_boundary",
]


def _file_fingerprint(paths: list[Path], settings: dict) -> str:
    digest = hashlib.sha256(json.dumps(settings, sort_keys=True).encode("utf-8"))
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _normalize_tag(value):
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    if isinstance(value, str) and value.startswith("["):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return value
        return parsed[0] if isinstance(parsed, list) and parsed else value
    return value


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _node_id(value, graph_nodes):
    if value in graph_nodes:
        return value
    string_value = str(value)
    if string_value in graph_nodes:
        return string_value
    try:
        int_value = int(value)
    except (TypeError, ValueError):
        int_value = None
    if int_value in graph_nodes:
        return int_value
    raise ValueError(f"Node {value!r} from gateway metadata is absent from the saved graph")


def _map_zones(demand: pd.DataFrame, graph: nx.MultiDiGraph, gateways: list[dict], boundary_path: Path, snap_warning_m: float):
    graph_crs = graph.graph["crs"]
    county = gpd.read_file(boundary_path).to_crs(graph_crs).geometry.union_all()
    transformer = Transformer.from_crs("EPSG:4326", graph_crs, always_xy=True)
    gateway_nodes = [_node_id(item["node"], graph.nodes) for item in gateways]
    gateway_xy = [(float(item["x"]), float(item["y"])) for item in gateways]
    gateway_tree = cKDTree(gateway_xy)
    road_nodes = [node for node, data in graph.nodes(data=True) if not _as_bool(data.get("gateway", False))]
    road_xy = [(float(graph.nodes[node]["x"]), float(graph.nodes[node]["y"])) for node in road_nodes]
    road_tree = cKDTree(road_xy)

    center_specs = [
        ("home", "home_tract", "home_lat", "home_lon"),
        ("work", "work_tract", "work_lat", "work_lon"),
    ]
    assignments = {}
    snap_rows = []
    for role, tract_col, lat_col, lon_col in center_specs:
        centers = demand[[tract_col, lat_col, lon_col]].drop_duplicates()
        if centers[tract_col].duplicated().any():
            raise ValueError(f"Multiple {role} centers found for a tract")
        if centers[[lat_col, lon_col]].isna().any().any():
            raise ValueError(f"Missing {role} tract center coordinates in demand")
        role_assignments = {}
        for tract, lat, lon in centers.itertuples(index=False, name=None):
            x, y = transformer.transform(float(lon), float(lat))
            point = Point(x, y)
            if county.covers(point):
                distance, nearest = road_tree.query((x, y))
                node = road_nodes[int(nearest)]
                is_gateway = False
            else:
                distance, nearest = gateway_tree.query((x, y))
                node = gateway_nodes[int(nearest)]
                is_gateway = True
            role_assignments[str(tract)] = node
            snap_rows.append({
                "role": role,
                "tract": str(tract),
                "node": str(node),
                "distance_m": float(distance),
                "gateway_assignment": is_gateway,
                "warning": float(distance) > snap_warning_m and not is_gateway,
            })
        assignments[role] = role_assignments
    return assignments, pd.DataFrame(snap_rows)


def _build_routing_graph(graph: nx.MultiDiGraph):
    node_list = list(graph.nodes)
    node_index = {node: index for index, node in enumerate(node_list)}
    options = defaultdict(list)
    segment_metadata = {}
    for u, v, _, data in graph.edges(keys=True, data=True):
        travel_time = float(data.get("travel_time", 0.0))
        weight = float(data.get("routing_weight", travel_time))
        weight = max(weight, 1e-6)
        seg_id = data.get("seg_id")
        if _as_bool(data.get("is_gateway_connector", False)) or seg_id in (None, "", "None"):
            seg_id = None
        else:
            seg_id = str(seg_id)
            meta = segment_metadata.setdefault(seg_id, {
                "seg_id": seg_id,
                "name": _normalize_tag(data.get("name")),
                "highway": _normalize_tag(data.get("highway")),
                "near_boundary": False,
                "baseline_volume": 0.0,
            })
            meta["near_boundary"] = meta["near_boundary"] or _as_bool(data.get("near_boundary", False))
            if meta["name"] is None:
                meta["name"] = _normalize_tag(data.get("name"))
            if meta["highway"] is None:
                meta["highway"] = _normalize_tag(data.get("highway"))
        options[(node_index[u], node_index[v])].append((weight, seg_id, travel_time))

    for values in options.values():
        values.sort(key=lambda item: (item[0], item[1] or ""))
    best = {pair: values[0] for pair, values in options.items()}
    ordered_pairs = sorted(best)
    rows = np.fromiter((pair[0] for pair in ordered_pairs), dtype=np.int32, count=len(ordered_pairs))
    cols = np.fromiter((pair[1] for pair in ordered_pairs), dtype=np.int32, count=len(ordered_pairs))
    weights = np.fromiter((best[pair][0] for pair in ordered_pairs), dtype=np.float64, count=len(ordered_pairs))
    matrix = csr_matrix((weights, (rows, cols)), shape=(len(node_list), len(node_list)))
    matrix.sort_indices()
    positions = {}
    for row, col in ordered_pairs:
        start, end = matrix.indptr[row], matrix.indptr[row + 1]
        offset = int(np.searchsorted(matrix.indices[start:end], col))
        if offset >= end - start or matrix.indices[start + offset] != col:
            raise RuntimeError(f"Unable to index routing edge {(row, col)}")
        positions[(row, col)] = start + offset

    closure_arcs = defaultdict(list)
    for pair, values in options.items():
        winning_segment = best[pair][1]
        if winning_segment is None:
            continue
        alternative = next((option for option in values if option[1] != winning_segment), None)
        closure_arcs[winning_segment].append((positions[pair], alternative))
    return node_list, node_index, matrix, best, closure_arcs, segment_metadata


def _baseline_routes(demand_pairs, matrix, best, segment_metadata):
    origins = sorted({pair["origin"] for pair in demand_pairs})
    origin_rows = {origin: row for row, origin in enumerate(origins)}
    distances, predecessors = dijkstra(
        matrix,
        directed=True,
        indices=np.asarray(origins, dtype=np.int32),
        return_predecessors=True,
    )
    distances = np.atleast_2d(distances)
    predecessors = np.atleast_2d(predecessors)
    affected = defaultdict(list)
    for pair_index, pair in enumerate(demand_pairs):
        origin = pair["origin"]
        target = pair["destination"]
        row = origin_rows[origin]
        if not np.isfinite(distances[row, target]):
            raise ValueError(f"Baseline route is unreachable for OD pair {pair['home']} -> {pair['work']}")
        base_time = 0.0
        path_segments = set()
        current = target
        while current != origin:
            previous = int(predecessors[row, current])
            if previous < 0:
                raise RuntimeError(f"Broken predecessor chain for OD pair {pair['home']} -> {pair['work']}")
            edge_option = best[(previous, current)]
            seg_id = edge_option[1]
            base_time += edge_option[2]
            if seg_id is not None:
                path_segments.add(seg_id)
            current = previous
        for seg_id in path_segments:
            segment_metadata[seg_id]["baseline_volume"] += pair["workers"]
            affected[seg_id].append((pair_index, origin, target, pair["workers"], base_time))
    return affected


def _run_closures(
    segment_ids,
    affected,
    matrix,
    best,
    closure_arcs,
    segment_metadata,
    checkpoint_path,
    fingerprint,
    checkpoint_every,
    limit=None,
):
    completed = {}
    if limit is None and checkpoint_path.exists():
        checkpoint = pd.read_csv(checkpoint_path, dtype={"seg_id": str, "run_fingerprint": str})
        if not checkpoint.empty:
            if set(checkpoint.run_fingerprint.dropna()) != {fingerprint}:
                raise ValueError(f"Checkpoint fingerprint does not match: {checkpoint_path}")
            completed = {
                row["seg_id"]: {column: row[column] for column in RESULT_COLUMNS}
                for row in checkpoint.to_dict("records")
            }
            print(f"Resuming {len(completed):,} completed closure results from {checkpoint_path}")

    pending = [seg_id for seg_id in segment_ids if seg_id not in completed]
    if limit is not None:
        pending = pending[:limit]
    for counter, seg_id in enumerate(pending, start=1):
        meta = segment_metadata[seg_id]
        added_person_minutes = 0.0
        stranded_workers = 0.0
        reachable_workers = 0.0
        if affected.get(seg_id):
            origins = sorted({item[1] for item in affected[seg_id]})
            changed = matrix.copy()
            for position, alternative in closure_arcs.get(seg_id, []):
                changed.data[position] = alternative[0] if alternative is not None else np.inf
            distances = dijkstra(
                changed,
                directed=True,
                indices=np.asarray(origins, dtype=np.int32),
                return_predecessors=True,
            )
            distances, predecessors = distances
            distances = np.atleast_2d(distances)
            predecessors = np.atleast_2d(predecessors)
            origin_rows = {origin: row for row, origin in enumerate(origins)}
            alternatives = {
                position: alternative
                for position, alternative in closure_arcs.get(seg_id, [])
            }
            for _, origin, target, workers, baseline_time in affected[seg_id]:
                row = origin_rows[origin]
                if not np.isfinite(distances[row, target]):
                    stranded_workers += workers
                    continue
                closed_time = 0.0
                current = target
                while current != origin:
                    previous = int(predecessors[row, current])
                    if previous < 0:
                        raise RuntimeError(
                            f"Broken closure predecessor chain for origin {origin} "
                            f"to destination {target} when closing {seg_id}"
                        )
                    edge_option = best[(previous, current)]
                    position = int(matrix.indptr[previous] + np.searchsorted(
                        matrix.indices[matrix.indptr[previous]:matrix.indptr[previous + 1]],
                        current,
                    ))
                    if edge_option[1] == seg_id:
                        edge_option = alternatives.get(position)
                        if edge_option is None:
                            raise RuntimeError(
                                f"Closed segment {seg_id} remains on a closure route"
                            )
                    closed_time += edge_option[2]
                    current = previous
                reachable_workers += workers
                added_person_minutes += max(0.0, closed_time - baseline_time) * workers / 60.0
        completed[seg_id] = {
            "seg_id": seg_id,
            "name": meta["name"],
            "highway": meta["highway"],
            "baseline_volume": meta["baseline_volume"],
            "added_person_minutes": added_person_minutes,
            "stranded_workers": stranded_workers,
            "avg_delay_min": added_person_minutes / reachable_workers if reachable_workers else 0.0,
            "near_boundary": meta["near_boundary"],
        }
        if limit is None and counter % checkpoint_every == 0:
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            checkpoint_rows = list(completed.values())
            checkpoint_df = pd.DataFrame(checkpoint_rows, columns=RESULT_COLUMNS)
            checkpoint_df["run_fingerprint"] = fingerprint
            checkpoint_df.to_csv(checkpoint_path, index=False)
            print(f"Checkpoint: {len(completed):,}/{len(segment_ids):,} segments")

    if limit is None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_df = pd.DataFrame(list(completed.values()), columns=RESULT_COLUMNS)
        checkpoint_df["run_fingerprint"] = fingerprint
        checkpoint_df.to_csv(checkpoint_path, index=False)

    return completed


def build_criticality(config_path: Path, limit: int | None = None) -> None:
    import yaml

    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    paths = config["paths"]
    graph_path = ROOT / paths["graph"]
    demand_path = ROOT / paths["demand"]
    gateway_path = ROOT / paths["gateways"]
    boundary_path = ROOT / paths["boundary"]
    geometry_path = ROOT / paths["geometry"]
    results_path = ROOT / paths["criticality"]
    snaps_path = ROOT / paths.get("zone_snaps", "data/interim/zone_snap_distances.csv")
    checkpoint_dir = ROOT / paths.get("checkpoints", "data/interim/closure_checkpoints")
    for path in (graph_path, demand_path, gateway_path, boundary_path, geometry_path):
        if not path.exists():
            raise FileNotFoundError(f"Required analysis input does not exist: {path}")

    demand = pd.read_csv(demand_path, dtype={"home_tract": str, "work_tract": str})
    required = {"home_tract", "work_tract", "workers", "home_lat", "home_lon", "work_lat", "work_lon"}
    if not required.issubset(demand.columns):
        raise ValueError(f"Demand table is missing fields: {sorted(required-set(demand.columns))}")
    graph = ox.io.load_graphml(graph_path)
    gateways = json.loads(gateway_path.read_text(encoding="utf-8"))
    assignments, snap_rows = _map_zones(
        demand,
        graph,
        gateways,
        boundary_path,
        float(config.get("snap_warning_m", 2000)),
    )
    snaps_path.parent.mkdir(parents=True, exist_ok=True)
    snap_rows.to_csv(snaps_path, index=False)
    demand["origin_node"] = demand.home_tract.map(assignments["home"])
    demand["destination_node"] = demand.work_tract.map(assignments["work"])
    if demand[["origin_node", "destination_node"]].isna().any().any():
        raise ValueError("Some OD tracts did not map to a road node or gateway")
    demand = demand.groupby(["origin_node", "destination_node"], as_index=False, dropna=False).workers.sum()
    same_node = demand.origin_node.eq(demand.destination_node)
    same_node_workers = float(demand.loc[same_node, "workers"].sum())
    demand = demand.loc[~same_node & demand.workers.gt(0)].copy()
    print(
        f"Mapped OD pairs={len(demand):,}; workers={demand.workers.sum():,.0f}; "
        f"same-node trips excluded={same_node_workers:,.0f}"
    )

    _, node_index, matrix, best, closure_arcs, segment_metadata = _build_routing_graph(graph)
    demand_pairs = []
    for origin, destination, workers in demand.itertuples(index=False, name=None):
        demand_pairs.append({
            "home": str(origin),
            "work": str(destination),
            "origin": node_index[origin],
            "destination": node_index[destination],
            "workers": float(workers),
        })
    affected = _baseline_routes(
        demand_pairs,
        matrix,
        best,
        segment_metadata,
    )
    segment_ids = sorted(segment_metadata)
    settings = {
        "county_fips": str(config["county_fips"]),
        "boundary_flag_m": config.get("boundary_flag_m"),
        "tie_perturbation_seconds": config.get("tie_perturbation_seconds"),
        "round_trip_factor": config.get("round_trip_factor", 1),
        "metric_semantics": "elapsed_travel_time_v1",
    }
    fingerprint = _file_fingerprint([graph_path, demand_path], settings)
    checkpoint_path = checkpoint_dir / f"closure_{fingerprint[:16]}.csv"
    print(
        f"Segments={len(segment_ids):,}; segments on baseline paths={len(affected):,}; "
        f"unique OD node pairs={len(demand_pairs):,}"
    )
    completed = _run_closures(
        segment_ids,
        affected,
        matrix,
        best,
        closure_arcs,
        segment_metadata,
        checkpoint_path,
        fingerprint,
        int(config.get("checkpoint_every_segments", 25)),
        limit=limit,
    )
    rows = [completed[seg_id] for seg_id in segment_ids if seg_id in completed]
    result = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    if limit is not None:
        preview_path = ROOT / paths.get("criticality_preview", "data/interim/edge_criticality_preview.csv")
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(preview_path, index=False)
        print(f"Preview only ({len(result):,}/{len(segment_ids):,} segments): {preview_path}")
        return

    geometry = json.loads(geometry_path.read_text(encoding="utf-8"))
    geometry_ids = {
        str(feature.get("properties", {}).get("seg_id", ""))
        for feature in geometry.get("features", [])
    }
    if result.seg_id.duplicated().any() or set(result.seg_id.astype(str)) != geometry_ids:
        raise ValueError("Criticality and GeoJSON segment IDs do not match exactly")
    results_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_results_path = results_path.with_name(results_path.name + ".tmp")
    result.to_csv(temporary_results_path, index=False)
    temporary_results_path.replace(results_path)
    print(
        f"Wrote {len(result):,} segments to {results_path}; "
        f"nonzero added-time scores={(result.added_person_minutes > 0).sum():,}; "
        f"segments with stranded workers={(result.stranded_workers > 0).sum():,}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument(
        "--limit",
        type=int,
        help="Calculate only the first N segment closures and write an interim preview, not production results",
    )
    arguments = parser.parse_args()
    build_criticality(arguments.config, arguments.limit)
