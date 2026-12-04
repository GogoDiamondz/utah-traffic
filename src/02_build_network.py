"""Download and prepare the modeled Utah County road network."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time

import geopandas as gpd
import networkx as nx
import osmnx as ox
from osmnx._errors import ResponseStatusCodeError
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
from shapely.ops import unary_union
import yaml


ROOT = Path(__file__).resolve().parents[1]
OSM_HIGHWAYS = (
    "motorway", "motorway_link", "trunk", "trunk_link", "primary",
    "primary_link", "secondary", "secondary_link", "tertiary",
    "tertiary_link",
)


def _segment_id(u: int, v: int, key: int) -> str:
    return f"{min(u, v)}:{max(u, v)}:{key}"


def _first_value(value):
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value


def _cluster_gateway_crossings(
    graph: nx.MultiDiGraph,
    crossing_ids: list[int],
    clustering_radius: float,
) -> list[list[int]]:
    if not math.isfinite(clustering_radius) or clustering_radius <= 0:
        raise ValueError("Gateway grouping radius must be positive and finite")
    if not crossing_ids:
        raise ValueError("Cannot cluster an empty set of gateway crossings")

    coordinates = [
        (graph.nodes[node]["x"], graph.nodes[node]["y"])
        for node in crossing_ids
    ]
    pairs = cKDTree(coordinates).query_pairs(clustering_radius)
    clusters = nx.Graph()
    clusters.add_nodes_from(crossing_ids)
    clusters.add_edges_from(
        (crossing_ids[i], crossing_ids[j]) for i, j in pairs
    )
    return sorted(
        (sorted(group) for group in nx.connected_components(clusters)),
        key=lambda group: group[0],
    )


def _write_segment_geojson(graph: nx.MultiDiGraph, output: Path, crs: str) -> int:
    _, edges = ox.convert.graph_to_gdfs(graph, nodes=True, edges=True, fill_edge_geometry=True)
    edges = edges.loc[edges["seg_id"].notna()].copy()
    features = []
    for seg_id, group in edges.groupby("seg_id", sort=True):
        geometry = unary_union(list(group.geometry))
        if geometry.geom_type not in {"LineString", "MultiLineString"}:
            raise ValueError(f"Segment {seg_id} has unsupported geometry {geometry.geom_type}")
        def property_value(column):
            if column not in group:
                return None
            values = [_first_value(value) for value in group[column] if value is not None]
            return next((value for value in values if value is not None), None)

        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": {
                "seg_id": str(seg_id),
                "name": property_value("name"),
                "highway": property_value("highway"),
                "near_boundary": bool(group["near_boundary"].any()),
            },
        })

    geo = gpd.GeoDataFrame(
        [feature["properties"] for feature in features],
        geometry=[feature["geometry"] for feature in features],
        crs=crs,
    ).to_crs("EPSG:4326")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(geo.to_json(drop_id=True), encoding="utf-8")
    return len(geo)


def build_network(config_path: Path) -> None:
    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    paths = config["paths"]
    graph_path = ROOT / paths["graph"]
    gateway_path = ROOT / paths.get("gateways", "data/interim/gateways.json")
    boundary_path = ROOT / paths.get("boundary", "data/interim/county_boundary.geojson")
    geometry_path = ROOT / paths.get("geometry", "data/processed/edge_geometry.geojson")
    metadata_path = ROOT / paths.get("network_metadata", "data/interim/network_metadata.json")
    local_crs = config.get("projected_crs", "EPSG:26912")

    ox.settings.use_cache = True
    overpass_url = config.get("overpass_url", ox.settings.overpass_url).rstrip("/")
    # OSMnx caches by request parameters, but not by Overpass endpoint. Keep each
    # endpoint in its own cache namespace so changing endpoints cannot replay a
    # response fetched from another server.
    endpoint_key = hashlib.sha256(overpass_url.encode("utf-8")).hexdigest()[:12]
    ox.settings.cache_folder = str(ROOT / "cache" / endpoint_key)
    ox.settings.overpass_url = overpass_url
    ox.settings.log_console = True
    place = ox.geocode_to_gdf("Utah County, Utah, USA")
    county = place.geometry.iloc[0]
    county_metric = gpd.GeoSeries([county], crs="EPSG:4326").to_crs(local_crs).iloc[0]
    county_boundary = county_metric
    buffer_m = float(config.get("buffer_m", 3000))
    query_polygon = gpd.GeoSeries(
        [county_metric.buffer(buffer_m)], crs=local_crs
    ).to_crs("EPSG:4326").iloc[0]
    custom_filter = '["highway"~"^(' + "|".join(OSM_HIGHWAYS) + ')$"]'

    overpass_attempt_limit = int(config.get("overpass_attempt_limit", 4))
    if overpass_attempt_limit < 1:
        raise ValueError("overpass_attempt_limit must be at least 1")
    for attempt in range(overpass_attempt_limit):
        try:
            graph = ox.graph.graph_from_polygon(
                query_polygon,
                network_type="drive",
                simplify=True,
                retain_all=True,
                truncate_by_edge=True,
                custom_filter=custom_filter,
            )
            break
        except ResponseStatusCodeError:
            if attempt == overpass_attempt_limit - 1:
                raise
            delay = 30 * (2**attempt)
            print(f"Overpass request failed; retrying cached query in {delay} seconds")
            time.sleep(delay)
    if graph.number_of_nodes() == 0:
        raise ValueError("OpenStreetMap returned an empty road graph")

    component = max(nx.strongly_connected_components(graph), key=len)
    graph = graph.subgraph(component).copy()
    if graph.number_of_nodes() < 100:
        raise ValueError(
            f"Largest strongly connected component is unexpectedly small: "
            f"{graph.number_of_nodes()} nodes"
        )

    graph = ox.projection.project_graph(graph, to_crs=local_crs)
    county_metric = gpd.GeoSeries([county], crs="EPSG:4326").to_crs(local_crs).iloc[0]
    boundary = county_metric.boundary
    component_node_count = graph.number_of_nodes()

    speed_mph = config["speeds_mph"]
    speed_defaults = {}
    for highway in OSM_HIGHWAYS:
        mph = speed_mph.get("link") if highway.endswith("_link") else speed_mph.get(highway)
        if mph is None:
            raise ValueError(f"No configured default speed for OSM highway class {highway}")
        speed_defaults[highway] = float(mph) * 1.609344
    graph = ox.routing.add_edge_speeds(graph, hwy_speeds=speed_defaults)
    graph = ox.routing.add_edge_travel_times(graph)

    inside = {
        node for node, data in graph.nodes(data=True)
        if county_metric.covers(Point(data["x"], data["y"]))
    }
    crossing_nodes = set()
    for u, v, _ in graph.edges(keys=True):
        if (u in inside) != (v in inside):
            crossing_nodes.add(v if u in inside else u)
    if not crossing_nodes:
        raise ValueError("No modeled road nodes cross the Utah County boundary")

    crossing_ids = sorted(crossing_nodes)
    clustering_radius = float(config.get("gateway_grouping_m", 2000))
    candidate_groups = _cluster_gateway_crossings(
        graph,
        crossing_ids,
        clustering_radius,
    )

    gateway_records = []
    next_virtual_node = min(graph.nodes) - 1
    for group_index, members in enumerate(candidate_groups, start=1):
        while next_virtual_node in graph:
            next_virtual_node -= 1
        gateway_node = next_virtual_node
        next_virtual_node -= 1
        x = sum(graph.nodes[node]["x"] for node in members) / len(members)
        y = sum(graph.nodes[node]["y"] for node in members) / len(members)
        graph.add_node(gateway_node, x=x, y=y, gateway=True, gateway_id=group_index)
        for node in members:
            line = LineString([(x, y), (graph.nodes[node]["x"], graph.nodes[node]["y"])])
            connector = {
                "length": 0.0,
                "travel_time": 0.0,
                "speed_kph": 0.0,
                "highway": "gateway_connector",
                "geometry": line,
                "is_gateway_connector": True,
            }
            graph.add_edge(gateway_node, node, **connector)
            graph.add_edge(node, gateway_node, **connector)
        gateway_records.append({
            "gateway_id": group_index,
            "node": gateway_node,
            "x": x,
            "y": y,
            "members": members,
        })

    perturbation = float(config.get("tie_perturbation_seconds", 0.01))
    for u, v, key, data in graph.edges(keys=True, data=True):
        if data.get("is_gateway_connector"):
            continue
        seg_id = _segment_id(int(u), int(v), int(key))
        data["seg_id"] = seg_id
        digest = hashlib.sha256(seg_id.encode("utf-8")).digest()
        tie_break = int.from_bytes(digest[:8], "big") / (2**64 - 1)
        data["routing_weight"] = float(data["travel_time"]) + perturbation * tie_break
        geometry = data.get("geometry")
        if geometry is None:
            geometry = LineString([
                (graph.nodes[u]["x"], graph.nodes[u]["y"]),
                (graph.nodes[v]["x"], graph.nodes[v]["y"]),
            ])
            data["geometry"] = geometry
        data["near_boundary"] = bool(geometry.distance(boundary) <= float(config.get("boundary_flag_m", 5000)))

    for node, data in graph.nodes(data=True):
        data.setdefault("gateway", False)

    graph.graph["project_crs"] = local_crs
    graph.graph["county"] = "Utah County, Utah"
    graph.graph["osm_download_date"] = datetime.now(timezone.utc).date().isoformat()
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    ox.io.save_graphml(graph, graph_path)
    feature_count = _write_segment_geojson(graph, geometry_path, local_crs)
    gateway_path.parent.mkdir(parents=True, exist_ok=True)
    gateway_path.write_text(json.dumps(gateway_records, indent=2), encoding="utf-8")
    boundary_path.parent.mkdir(parents=True, exist_ok=True)
    gpd.GeoDataFrame(
        {"name": ["Utah County"]},
        geometry=[county_boundary],
        crs=local_crs,
    ).to_crs("EPSG:4326").to_file(boundary_path, driver="GeoJSON")
    metadata = {
        "osm_download_date": graph.graph["osm_download_date"],
        "county_boundary_source": "OSM geocoder: Utah County, Utah, USA",
        "projected_crs": local_crs,
        "query_buffer_m": buffer_m,
        "gateway_grouping_m": clustering_radius,
        "largest_strong_component_nodes": component_node_count,
        "gateway_count": len(gateway_records),
        "road_segment_count": feature_count,
        "graphml": str(graph_path.relative_to(ROOT)),
        "gateway_file": str(gateway_path.relative_to(ROOT)),
        "boundary_file": str(boundary_path.relative_to(ROOT)),
        "geometry_file": str(geometry_path.relative_to(ROOT)),
    }
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(
        f"Network ready: nodes={graph.number_of_nodes():,}, "
        f"directed_edges={graph.number_of_edges():,}, gateways={len(gateway_records)}, "
        f"segments={feature_count:,}"
    )
    print(f"Graph: {graph_path}")
    print(f"Geometry: {geometry_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    args = parser.parse_args()
    build_network(args.config)
