"""Test how boundary-crossing grouping radius affects closure criticality."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

import osmnx as ox
import pandas as pd
import yaml
from shapely.geometry import LineString


ROOT = Path(__file__).resolve().parents[1]
ALTERNATIVE_RADII_M = (1000.0, 4000.0)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load project module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rebuild_gateway_groups(
    graph,
    reference_gateways: list[dict],
    radius_m: float,
    network_module,
    criticality_module,
) -> list[dict]:
    old_gateway_nodes = [
        criticality_module._node_id(item["node"], graph.nodes)
        for item in reference_gateways
    ]
    crossing_ids = sorted({
        member
        for gateway in reference_gateways
        for member in gateway["members"]
    })
    if len(crossing_ids) != sum(len(item["members"]) for item in reference_gateways):
        raise ValueError("A boundary crossing appears in multiple gateway groups")
    graph.remove_nodes_from(old_gateway_nodes)
    groups = network_module._cluster_gateway_crossings(graph, crossing_ids, radius_m)

    gateway_records = []
    next_virtual_node = min(graph.nodes) - 1
    for group_index, members in enumerate(groups, start=1):
        while next_virtual_node in graph:
            next_virtual_node -= 1
        gateway_node = next_virtual_node
        next_virtual_node -= 1
        x = sum(float(graph.nodes[node]["x"]) for node in members) / len(members)
        y = sum(float(graph.nodes[node]["y"]) for node in members) / len(members)
        graph.add_node(gateway_node, x=x, y=y, gateway=True, gateway_id=group_index)
        for node in members:
            connector = {
                "length": 0.0,
                "travel_time": 0.0,
                "speed_kph": 0.0,
                "highway": "gateway_connector",
                "geometry": LineString([
                    (x, y),
                    (float(graph.nodes[node]["x"]), float(graph.nodes[node]["y"])),
                ]),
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
    return gateway_records


def run_sensitivity(config_path: Path, limit: int | None = None) -> None:
    if limit is not None and limit <= 0:
        raise ValueError("Limit must be a positive integer")
    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    paths = config["paths"]
    input_paths = {
        key: ROOT / paths[key]
        for key in ("graph", "demand", "gateways", "boundary", "geometry", "criticality")
    }
    for path in input_paths.values():
        if not path.exists():
            raise FileNotFoundError(f"Required gateway grouping input does not exist: {path}")

    network = _load_module("network_stage", ROOT / "src" / "02_build_network.py")
    criticality = _load_module(
        "criticality_stage",
        ROOT / "src" / "04_build_criticality.py",
    )
    gateway_sensitivity = _load_module(
        "gateway_sensitivity",
        ROOT / "src" / "07_gateway_sensitivity.py",
    )
    rank_metrics = _load_module(
        "speed_sensitivity",
        ROOT / "src" / "06_sensitivity_analysis.py",
    )
    graph = ox.io.load_graphml(input_paths["graph"])
    demand = pd.read_csv(
        input_paths["demand"],
        dtype={"home_tract": str, "work_tract": str},
    )
    gateways = json.loads(input_paths["gateways"].read_text(encoding="utf-8"))
    reference_assignments, _ = criticality._map_zones(
        demand,
        graph,
        gateways,
        input_paths["boundary"],
        float(config.get("snap_warning_m", 2000)),
    )
    gateway_sensitivity._assert_reference_assignments(
        reference_assignments,
        ROOT / paths.get("zone_snaps", "data/interim/zone_snap_distances.csv"),
    )
    reference_results = pd.read_csv(
        input_paths["criticality"],
        dtype={"seg_id": str},
    )

    work_dir = ROOT / "data" / "interim" / "gateway_grouping_sensitivity"
    output_dir = ROOT / "data" / "processed" / "gateway_grouping_sensitivity"
    work_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        output_dir.mkdir(parents=True, exist_ok=True)
    scenario_summaries = {}

    for radius_m in ALTERNATIVE_RADII_M:
        scenario_name = f"radius_{int(radius_m)}m"
        scenario_dir = work_dir / scenario_name
        scenario_dir.mkdir(parents=True, exist_ok=True)
        scenario_graph = graph.copy()
        scenario_gateways = _rebuild_gateway_groups(
            scenario_graph,
            gateways,
            radius_m,
            network,
            criticality,
        )
        scenario_graph_path = scenario_dir / "network.graphml"
        scenario_gateway_path = scenario_dir / "gateways.json"
        ox.io.save_graphml(scenario_graph, scenario_graph_path)
        scenario_gateway_path.write_text(
            json.dumps(scenario_gateways, indent=2),
            encoding="utf-8",
        )

        scenario_config = dict(config)
        scenario_paths = dict(paths)
        scenario_paths["graph"] = str(scenario_graph_path.relative_to(ROOT))
        scenario_paths["gateways"] = str(scenario_gateway_path.relative_to(ROOT))
        scenario_paths["zone_snaps"] = str(
            (scenario_dir / "zone_snaps.csv").relative_to(ROOT)
        )
        scenario_paths["checkpoints"] = str(
            (scenario_dir / "checkpoints").relative_to(ROOT)
        )
        scenario_paths["criticality_preview"] = str(
            (scenario_dir / "preview.csv").relative_to(ROOT)
        )
        if limit is None:
            scenario_output = output_dir / f"{scenario_name}.csv"
            scenario_paths["criticality"] = str(scenario_output.relative_to(ROOT))
        scenario_config["gateway_grouping_m"] = radius_m
        scenario_config["paths"] = scenario_paths
        scenario_config_path = scenario_dir / "config.yaml"
        scenario_config_path.write_text(
            yaml.safe_dump(scenario_config, sort_keys=False),
            encoding="utf-8",
        )
        criticality.build_criticality(scenario_config_path, limit=limit)
        if limit is not None:
            print(f"Limited preview written under {scenario_dir}")
            continue

        scenario_results = pd.read_csv(
            scenario_output,
            dtype={"seg_id": str},
        )
        if scenario_results.seg_id.duplicated().any():
            raise ValueError(f"Scenario contains duplicate segment IDs: {scenario_name}")
        if set(reference_results.seg_id) != set(scenario_results.seg_id):
            raise ValueError(f"Scenario and reference segment IDs differ: {scenario_name}")
        alternative_assignments, _ = criticality._map_zones(
            demand,
            scenario_graph,
            scenario_gateways,
            input_paths["boundary"],
            float(config.get("snap_warning_m", 2000)),
        )
        scenario_summaries[scenario_name] = {
            "gateway_grouping_radius_m": radius_m,
            "gateway_group_count": len(scenario_gateways),
            "boundary_crossing_count": sum(
                len(item["members"]) for item in scenario_gateways
            ),
            "assignment_changes": gateway_sensitivity._assignment_change_summary(
                demand,
                reference_assignments,
                alternative_assignments,
            ),
            "scenario_graph": {
                "path": str(scenario_graph_path.relative_to(ROOT)),
                "sha256": rank_metrics._sha256(scenario_graph_path),
            },
            "scenario_gateways": {
                "path": str(scenario_gateway_path.relative_to(ROOT)),
                "sha256": rank_metrics._sha256(scenario_gateway_path),
            },
            "results": {
                "path": str(scenario_output.relative_to(ROOT)),
                "sha256": rank_metrics._sha256(scenario_output),
            },
            "metrics_vs_reference": {
                column: rank_metrics._rank_comparison(
                    reference_results,
                    scenario_results,
                    column,
                )
                for column in ("baseline_volume", "added_person_minutes", "stranded_workers")
            },
        }

    if limit is not None:
        return

    summary = {
        "status": "provisional",
        "reference_gateway_grouping_radius_m": float(config["gateway_grouping_m"]),
        "method": (
            "Recluster the same saved boundary crossing nodes using alternative radii, "
            "recreate virtual gateway nodes and connectors, and recompute all segment closures."
        ),
        "reference_gateway_group_count": len(gateways),
        "boundary_crossing_count": sum(len(item["members"]) for item in gateways),
        "inputs": {
            key: {
                "path": str(path.relative_to(ROOT)),
                "sha256": rank_metrics._sha256(path),
            }
            for key, path in input_paths.items()
        },
        "scenarios": scenario_summaries,
        "limitations": [
            "The 1 km and 4 km radii are stress-test values, not calibrated gateway distances.",
            "The analysis uses the existing 24 crossing nodes; it does not refresh OSM or alter the road source.",
            "The network provenance caveat documented in README.md remains applicable.",
            "This is not external validation of gateway placement, travel time, or closure impacts.",
        ],
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Gateway grouping sensitivity results: {output_dir}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument(
        "--limit",
        type=int,
        help="Calculate only the first N closures as a smoke test",
    )
    arguments = parser.parse_args()
    run_sensitivity(arguments.config, arguments.limit)
