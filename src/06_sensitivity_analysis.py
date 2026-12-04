"""Test how free-flow speed assumptions affect modeled closure criticality."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import osmnx as ox
import pandas as pd
from scipy.stats import spearmanr
import yaml


ROOT = Path(__file__).resolve().parents[1]
SPEED_CLASSES = {"secondary", "tertiary", "link"}
TOP_K = 25
TOP_K_SIZES = (20, TOP_K)
SCENARIOS = (
    ("minor_roads_20pct_slower", 0.8),
    ("minor_roads_20pct_faster", 1.2),
)


def _load_criticality_module():
    module_path = ROOT / "src" / "04_build_criticality.py"
    spec = importlib.util.spec_from_file_location("criticality_stage", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load criticality stage: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _apply_speed_multiplier(graph, multiplier: float, tie_perturbation: float) -> set[str]:
    if not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError("Speed multiplier must be a positive finite number")

    criticality = _load_criticality_module()
    changed_segments = set()
    for _, _, _, data in graph.edges(keys=True, data=True):
        if criticality._as_bool(data.get("is_gateway_connector", False)):
            continue
        highway = criticality._normalize_tag(data.get("highway"))
        if not isinstance(highway, str):
            raise ValueError("Road edge is missing a valid highway class")
        speed_class = "link" if highway.endswith("_link") else highway
        if speed_class not in SPEED_CLASSES:
            continue

        seg_id = data.get("seg_id")
        if seg_id in (None, "", "None"):
            raise ValueError(f"Road edge is missing seg_id: {highway}")
        travel_time = float(data["travel_time"]) / multiplier
        if not math.isfinite(travel_time) or travel_time <= 0:
            raise ValueError(f"Road edge has invalid travel time: {seg_id}")
        digest = hashlib.sha256(str(seg_id).encode("utf-8")).digest()
        tie_break = int.from_bytes(digest[:8], "big") / (2**64 - 1)
        data["travel_time"] = travel_time
        data["routing_weight"] = travel_time + tie_perturbation * tie_break
        if "speed_kph" in data:
            data["speed_kph"] = float(data["speed_kph"]) * multiplier
        changed_segments.add(str(seg_id))

    if not changed_segments:
        raise ValueError("No road edges matched the selected speed classes")
    return changed_segments


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rank_comparison(reference: pd.DataFrame, scenario: pd.DataFrame, column: str) -> dict:
    joined = reference[["seg_id", column]].merge(
        scenario[["seg_id", column]],
        on="seg_id",
        how="inner",
        suffixes=("_reference", "_scenario"),
        validate="one_to_one",
    )
    reference_values = joined[f"{column}_reference"]
    scenario_values = joined[f"{column}_scenario"]
    if reference_values.nunique() > 1 and scenario_values.nunique() > 1:
        rho = float(spearmanr(reference_values, scenario_values).statistic)
    else:
        rho = None

    comparison = {"spearman_rank_correlation": rho}
    for top_k in TOP_K_SIZES:
        reference_top = set(
            joined.sort_values(
                [f"{column}_reference", "seg_id"], ascending=[False, True]
            ).head(top_k).seg_id
        )
        scenario_top = set(
            joined.sort_values(
                [f"{column}_scenario", "seg_id"], ascending=[False, True]
            ).head(top_k).seg_id
        )
        overlap = reference_top & scenario_top
        union = reference_top | scenario_top
        comparison.update({
            f"top_{top_k}_overlap_count": len(overlap),
            f"top_{top_k}_jaccard": len(overlap) / len(union) if union else None,
            f"reference_top_{top_k}_seg_ids": sorted(reference_top),
            f"scenario_top_{top_k}_seg_ids": sorted(scenario_top),
        })
    return comparison


def run_sensitivity(config_path: Path, limit: int | None = None) -> None:
    if limit is not None and limit <= 0:
        raise ValueError("Limit must be a positive integer")
    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    paths = config["paths"]
    graph_path = ROOT / paths["graph"]
    results_path = ROOT / paths["criticality"]
    for path in (graph_path, results_path):
        if not path.exists():
            raise FileNotFoundError(f"Required sensitivity input does not exist: {path}")

    reference = pd.read_csv(results_path, dtype={"seg_id": str})
    if reference.seg_id.duplicated().any():
        raise ValueError("Reference criticality table contains duplicate seg_id values")
    work_dir = ROOT / "data" / "interim" / "speed_sensitivity"
    output_dir = ROOT / "data" / "processed" / "speed_sensitivity"
    work_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        output_dir.mkdir(parents=True, exist_ok=True)

    base_graph = ox.io.load_graphml(graph_path)
    summaries = {}
    for scenario_name, multiplier in SCENARIOS:
        scenario_graph_path = work_dir / f"{scenario_name}.graphml"
        graph = base_graph.copy()
        changed_segments = _apply_speed_multiplier(
            graph,
            multiplier,
            float(config.get("tie_perturbation_seconds", 0.01)),
        )
        ox.io.save_graphml(graph, scenario_graph_path)

        scenario_config = dict(config)
        scenario_paths = dict(paths)
        scenario_paths["graph"] = str(scenario_graph_path.relative_to(ROOT))
        scenario_paths["zone_snaps"] = str(
            (work_dir / f"{scenario_name}_zone_snaps.csv").relative_to(ROOT)
        )
        scenario_paths["checkpoints"] = str(
            (work_dir / "checkpoints" / scenario_name).relative_to(ROOT)
        )
        if limit is None:
            scenario_output = output_dir / f"{scenario_name}.csv"
            scenario_paths["criticality"] = str(scenario_output.relative_to(ROOT))
            scenario_paths["criticality_preview"] = str(
                (work_dir / f"{scenario_name}_preview.csv").relative_to(ROOT)
            )
        else:
            scenario_paths["criticality_preview"] = str(
                (work_dir / f"{scenario_name}_preview.csv").relative_to(ROOT)
            )
        scenario_config["paths"] = scenario_paths
        scenario_config_path = work_dir / f"{scenario_name}_config.yaml"
        scenario_config_path.write_text(
            yaml.safe_dump(scenario_config, sort_keys=False),
            encoding="utf-8",
        )

        criticality = _load_criticality_module()
        criticality.build_criticality(scenario_config_path, limit=limit)
        if limit is not None:
            print(f"Limited preview written under {work_dir}")
            continue

        scenario_results = pd.read_csv(scenario_output, dtype={"seg_id": str})
        if scenario_results.seg_id.duplicated().any():
            raise ValueError(f"Scenario contains duplicate seg_id values: {scenario_name}")
        if set(scenario_results.seg_id) != set(reference.seg_id):
            raise ValueError(f"Scenario and reference segment IDs differ: {scenario_name}")
        summaries[scenario_name] = {
            "speed_multiplier_for_secondary_tertiary_and_link_classes": multiplier,
            "changed_segment_count": len(changed_segments),
            "results": {
                "path": str(scenario_output.relative_to(ROOT)),
                "sha256": _sha256(scenario_output),
            },
            "scenario_graph": {
                "sha256": _sha256(scenario_graph_path),
            },
            "added_person_minutes": _rank_comparison(
                reference,
                scenario_results,
                "added_person_minutes",
            ),
            "stranded_workers": _rank_comparison(
                reference,
                scenario_results,
                "stranded_workers",
            ),
        }

    if limit is not None:
        return

    summary = {
        "status": "provisional",
        "method": (
            "Recompute all single-segment closures while scaling assumed speeds for "
            "secondary, tertiary, and link road classes; keep topology, demand, "
            "gateways, and all other assumptions fixed."
        ),
        "speed_interpretation": (
            "A multiplier of 0.8 means 20% lower assumed speed and 1.2 means "
            "20% higher assumed speed; travel times change inversely."
        ),
        "inputs": {
            "network_graph": {
                "path": str(graph_path.relative_to(ROOT)),
                "sha256": _sha256(graph_path),
            },
            "demand": {
                "path": str((ROOT / paths["demand"]).relative_to(ROOT)),
                "sha256": _sha256(ROOT / paths["demand"]),
            },
            "gateways": {
                "path": str((ROOT / paths["gateways"]).relative_to(ROOT)),
                "sha256": _sha256(ROOT / paths["gateways"]),
            },
            "county_boundary": {
                "path": str((ROOT / paths["boundary"]).relative_to(ROOT)),
                "sha256": _sha256(ROOT / paths["boundary"]),
            },
            "road_geometry": {
                "path": str((ROOT / paths["geometry"]).relative_to(ROOT)),
                "sha256": _sha256(ROOT / paths["geometry"]),
            },
            "reference_results": {
                "path": str(results_path.relative_to(ROOT)),
                "sha256": _sha256(results_path),
            },
            "config": {
                "path": str(config_path.resolve().relative_to(ROOT)),
                "sha256": _sha256(config_path.resolve()),
            },
        },
        "configured_speed_defaults_mph": config.get("speeds_mph", {}),
        "tie_perturbation_seconds": config.get("tie_perturbation_seconds"),
        "top_k_sizes": list(TOP_K_SIZES),
        "scenarios": summaries,
        "limitations": [
            "The speed multipliers are stress-test assumptions, not empirically calibrated speeds.",
            "The comparison reuses the saved network and its documented mixed-endpoint provenance caveat.",
            "This tests sensitivity to speed assumptions only; it does not validate traffic, congestion, or closure effects.",
        ],
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Speed sensitivity results: {output_dir}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument(
        "--limit",
        type=int,
        help="Calculate only the first N closures per scenario as a smoke test",
    )
    arguments = parser.parse_args()
    run_sensitivity(arguments.config, arguments.limit)
