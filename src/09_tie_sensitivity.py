"""Test how deterministic route tie-breaking affects closure criticality."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import osmnx as ox
import pandas as pd
import yaml


ROOT = Path(__file__).resolve().parents[1]
ALTERNATIVE_PERTURBATIONS_SECONDS = (0.001, 0.1)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load project module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _apply_tie_perturbation(graph, perturbation_seconds: float) -> set[str]:
    if not math.isfinite(perturbation_seconds) or perturbation_seconds < 0:
        raise ValueError("Tie perturbation must be a nonnegative finite number")
    criticality = _load_module(
        "criticality_stage",
        ROOT / "src" / "04_build_criticality.py",
    )
    changed_segments = set()
    for _, _, _, data in graph.edges(keys=True, data=True):
        if criticality._as_bool(data.get("is_gateway_connector", False)):
            continue
        seg_id = data.get("seg_id")
        if seg_id in (None, "", "None"):
            raise ValueError("Road edge is missing seg_id")
        travel_time = float(data["travel_time"])
        if not math.isfinite(travel_time) or travel_time <= 0:
            raise ValueError(f"Road edge has invalid travel time: {seg_id}")
        digest = hashlib.sha256(str(seg_id).encode("utf-8")).digest()
        tie_break = int.from_bytes(digest[:8], "big") / (2**64 - 1)
        data["routing_weight"] = (
            travel_time + perturbation_seconds * tie_break
        )
        changed_segments.add(str(seg_id))
    if not changed_segments:
        raise ValueError("No road edges were available for tie perturbation")
    return changed_segments


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
            raise FileNotFoundError(f"Required tie sensitivity input does not exist: {path}")

    criticality = _load_module(
        "criticality_stage",
        ROOT / "src" / "04_build_criticality.py",
    )
    rank_metrics = _load_module(
        "speed_sensitivity",
        ROOT / "src" / "06_sensitivity_analysis.py",
    )
    reference = pd.read_csv(input_paths["criticality"], dtype={"seg_id": str})
    if reference.seg_id.duplicated().any():
        raise ValueError("Reference criticality table contains duplicate segment IDs")
    base_graph = ox.io.load_graphml(input_paths["graph"])
    baseline_perturbation = float(config["tie_perturbation_seconds"])

    work_dir = ROOT / "data" / "interim" / "tie_sensitivity"
    output_dir = ROOT / "data" / "processed" / "tie_sensitivity"
    work_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        output_dir.mkdir(parents=True, exist_ok=True)
    scenario_summaries = {}

    for perturbation_seconds in ALTERNATIVE_PERTURBATIONS_SECONDS:
        scenario_name = f"perturbation_{perturbation_seconds:g}s"
        scenario_dir = work_dir / scenario_name
        scenario_dir.mkdir(parents=True, exist_ok=True)
        graph = base_graph.copy()
        changed_segments = _apply_tie_perturbation(graph, perturbation_seconds)
        scenario_graph_path = scenario_dir / "network.graphml"
        ox.io.save_graphml(graph, scenario_graph_path)

        scenario_config = dict(config)
        scenario_paths = dict(paths)
        scenario_paths["graph"] = str(scenario_graph_path.relative_to(ROOT))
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
        scenario_config["tie_perturbation_seconds"] = perturbation_seconds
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

        scenario_results = pd.read_csv(scenario_output, dtype={"seg_id": str})
        if scenario_results.seg_id.duplicated().any():
            raise ValueError(f"Scenario contains duplicate segment IDs: {scenario_name}")
        if set(reference.seg_id) != set(scenario_results.seg_id):
            raise ValueError(f"Scenario and reference segment IDs differ: {scenario_name}")
        scenario_summaries[scenario_name] = {
            "tie_perturbation_seconds": perturbation_seconds,
            "changed_segment_count": len(changed_segments),
            "scenario_graph": {
                "path": str(scenario_graph_path.relative_to(ROOT)),
                "sha256": _sha256(scenario_graph_path),
            },
            "results": {
                "path": str(scenario_output.relative_to(ROOT)),
                "sha256": _sha256(scenario_output),
            },
            "metrics_vs_reference": {
                column: rank_metrics._rank_comparison(
                    reference,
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
        "reference_tie_perturbation_seconds": baseline_perturbation,
        "method": (
            "Keep the saved network topology, travel times, demand, and gateways fixed. "
            "Recompute routing weights using the same stable segment-ID hash and alternative "
            "perturbation magnitudes, then recompute all segment closures."
        ),
        "interpretation": (
            "The perturbation is added to routing_weight, which Dijkstra uses both to choose "
            "routes and to calculate delay differences. It leaves the saved travel_time "
            "attributes unchanged, but contributes to the modeled routing-cost objective."
        ),
        "inputs": {
            key: {
                "path": str(path.relative_to(ROOT)),
                "sha256": _sha256(path),
            }
            for key, path in input_paths.items()
        },
        "scenarios": scenario_summaries,
        "limitations": [
            "Alternative perturbation magnitudes are deterministic tie-break stress tests, not travel-time uncertainty estimates.",
            "The analysis uses the saved network and its documented provenance caveat.",
            "This does not validate traffic conditions or closure impacts against observations.",
        ],
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Tie sensitivity results: {output_dir}")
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
