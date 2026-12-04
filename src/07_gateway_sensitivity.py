"""Test how out-of-county gateway assignment affects closure criticality."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

import osmnx as ox
import pandas as pd
import yaml


ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load project module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _nearest_crossing_gateways(gateways: list[dict], graph) -> list[dict]:
    representatives = []
    for gateway in gateways:
        gateway_node = gateway["node"]
        for member in gateway["members"]:
            if member not in graph:
                raise ValueError(f"Gateway crossing node is absent from graph: {member}")
            node = graph.nodes[member]
            representatives.append({
                "gateway_id": gateway["gateway_id"],
                "node": gateway_node,
                "x": float(node["x"]),
                "y": float(node["y"]),
                "members": [member],
            })
    if not representatives:
        raise ValueError("Gateway metadata contains no boundary crossing members")
    return representatives


def _assignment_change_summary(
    demand: pd.DataFrame,
    reference_assignments: dict[str, dict[str, int]],
    alternative_assignments: dict[str, dict[str, int]],
) -> dict:
    changed_by_role = {}
    for role in ("home", "work"):
        reference = reference_assignments[role]
        alternative = alternative_assignments[role]
        if reference.keys() != alternative.keys():
            raise ValueError(f"{role} zone sets differ between gateway assignments")
        changed_by_role[role] = {
            tract for tract, node in reference.items()
            if node != alternative[tract]
        }

    changed_home = demand.home_tract.isin(changed_by_role["home"])
    changed_work = demand.work_tract.isin(changed_by_role["work"])
    affected = changed_home | changed_work
    return {
        "changed_home_tracts": len(changed_by_role["home"]),
        "changed_work_tracts": len(changed_by_role["work"]),
        "affected_od_pairs": int(affected.sum()),
        "total_od_pairs": int(len(demand)),
        "affected_workers": float(demand.loc[affected, "workers"].sum()),
        "total_workers": float(demand["workers"].sum()),
    }


def _assert_reference_assignments(
    assignments: dict[str, dict[str, int]],
    snaps_path: Path,
) -> None:
    if not snaps_path.exists():
        raise FileNotFoundError(f"Saved reference zone assignments are missing: {snaps_path}")
    saved = pd.read_csv(snaps_path, dtype={"tract": str, "node": str})
    expected = {
        (role, tract): str(node)
        for role, role_assignments in assignments.items()
        for tract, node in role_assignments.items()
    }
    observed = {
        (row.role, row.tract): row.node
        for row in saved.itertuples(index=False)
    }
    if expected != observed:
        raise ValueError(
            "Current gateway inputs do not reproduce the saved reference zone assignments"
        )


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
            raise FileNotFoundError(f"Required gateway sensitivity input does not exist: {path}")

    criticality = _load_module(
        "criticality_stage",
        ROOT / "src" / "04_build_criticality.py",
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
    required = {"home_tract", "work_tract", "workers"}
    if not required.issubset(demand.columns):
        raise ValueError(f"Demand table is missing fields: {sorted(required-set(demand.columns))}")
    gateways = json.loads(input_paths["gateways"].read_text(encoding="utf-8"))
    alternative_gateways = _nearest_crossing_gateways(gateways, graph)
    snap_warning_m = float(config.get("snap_warning_m", 2000))
    reference_assignments, _ = criticality._map_zones(
        demand,
        graph,
        gateways,
        input_paths["boundary"],
        snap_warning_m,
    )
    _assert_reference_assignments(
        reference_assignments,
        ROOT / paths.get("zone_snaps", "data/interim/zone_snap_distances.csv"),
    )
    alternative_assignments, _ = criticality._map_zones(
        demand,
        graph,
        alternative_gateways,
        input_paths["boundary"],
        snap_warning_m,
    )
    assignment_changes = _assignment_change_summary(
        demand,
        reference_assignments,
        alternative_assignments,
    )

    work_dir = ROOT / "data" / "interim" / "gateway_sensitivity"
    output_dir = ROOT / "data" / "processed" / "gateway_sensitivity"
    work_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        output_dir.mkdir(parents=True, exist_ok=True)
    alternative_gateway_path = work_dir / "nearest_crossing_gateways.json"
    alternative_gateway_path.write_text(
        json.dumps(alternative_gateways, indent=2),
        encoding="utf-8",
    )

    scenario_config = dict(config)
    scenario_paths = dict(paths)
    scenario_paths["gateways"] = str(alternative_gateway_path.relative_to(ROOT))
    scenario_paths["zone_snaps"] = str(
        (work_dir / "nearest_crossing_zone_snaps.csv").relative_to(ROOT)
    )
    scenario_paths["checkpoints"] = str(
        (work_dir / "checkpoints" / "nearest_crossing").relative_to(ROOT)
    )
    scenario_paths["criticality_preview"] = str(
        (work_dir / "nearest_crossing_preview.csv").relative_to(ROOT)
    )
    if limit is None:
        scenario_output = output_dir / "nearest_crossing.csv"
        scenario_paths["criticality"] = str(scenario_output.relative_to(ROOT))
    scenario_config["paths"] = scenario_paths
    scenario_config_path = work_dir / "nearest_crossing_config.yaml"
    scenario_config_path.write_text(
        yaml.safe_dump(scenario_config, sort_keys=False),
        encoding="utf-8",
    )
    criticality.build_criticality(scenario_config_path, limit=limit)
    if limit is not None:
        print(f"Limited preview written under {work_dir}")
        return

    reference = pd.read_csv(input_paths["criticality"], dtype={"seg_id": str})
    alternative = pd.read_csv(scenario_output, dtype={"seg_id": str})
    for label, frame in (("reference", reference), ("alternative", alternative)):
        if frame.seg_id.duplicated().any():
            raise ValueError(f"{label.title()} criticality table contains duplicate seg_id values")
    if set(reference.seg_id) != set(alternative.seg_id):
        raise ValueError("Alternative and reference results have different segment IDs")

    summary = {
        "status": "provisional",
        "method": (
            "Keep the existing 17 gateway groups and their network connections fixed. "
            "Compare assigning out-of-county zones to the nearest group centroid with "
            "assigning them to the group containing the nearest individual boundary crossing."
        ),
        "interpretation": (
            "The alternative changes only the representative coordinates used for "
            "nearest-gateway assignment; it does not rebuild or split gateway groups."
        ),
        "assignment_changes": assignment_changes,
        "reference_gateway_group_count": len(gateways),
        "alternative_crossing_representative_count": len(alternative_gateways),
        "inputs": {
            key: {
                "path": str(path.relative_to(ROOT)),
                "sha256": rank_metrics._sha256(path),
            }
            for key, path in input_paths.items()
        },
        "alternative_gateway_representatives": {
            "path": str(alternative_gateway_path.relative_to(ROOT)),
            "sha256": rank_metrics._sha256(alternative_gateway_path),
        },
        "alternative_results": {
            "path": str(scenario_output.relative_to(ROOT)),
            "sha256": rank_metrics._sha256(scenario_output),
        },
        "metrics_vs_reference": {
            column: rank_metrics._rank_comparison(reference, alternative, column)
            for column in ("baseline_volume", "added_person_minutes", "stranded_workers")
        },
        "limitations": [
            "This tests gateway representative-point assignment, not the gateway grouping radius or alternative network topology.",
            "The result reuses saved intermediate inputs and the network provenance caveat documented in README.md.",
            "Gateway assignment remains a straight-line approximation and this analysis is not external validation.",
        ],
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Gateway sensitivity results: {output_dir}")
    print(f"OD pairs with changed gateway assignment: {assignment_changes['affected_od_pairs']:,}")
    print(f"Workers on changed OD pairs: {assignment_changes['affected_workers']:,.0f}")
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
