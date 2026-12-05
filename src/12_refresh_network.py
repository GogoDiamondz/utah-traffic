"""Safely refresh and validate the OSM network in a staged directory."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable

LIVE_ARTIFACTS = (
    "data/interim/network.graphml",
    "data/interim/gateways.json",
    "data/interim/county_boundary.geojson",
    "data/interim/network_metadata.json",
    "data/interim/od_zones.csv",
    "data/interim/zone_snap_distances.csv",
    "data/processed/edge_geometry.geojson",
    "data/processed/edge_criticality.csv",
)

PROMOTION_TARGETS = {
    "network.graphml": "data/interim/network.graphml",
    "gateways.json": "data/interim/gateways.json",
    "county_boundary.geojson": "data/interim/county_boundary.geojson",
    "network_metadata.json": "data/interim/network_metadata.json",
    "edge_geometry.geojson": "data/processed/edge_geometry.geojson",
    "od_zones.csv": "data/interim/od_zones.csv",
    "zone_snap_distances.csv": "data/interim/zone_snap_distances.csv",
    "edge_criticality.csv": "data/processed/edge_criticality.csv",
}


def _run(command: list[str]) -> None:
    completed = subprocess.run(command, cwd=ROOT, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"Staged refresh step failed: {' '.join(command)}")


def prepare_stage(stamp: str) -> tuple[Path, Path]:
    stage = ROOT / "data" / "interim" / "osm_refresh" / stamp
    backup = stage / "live_backup"
    backup.mkdir(parents=True, exist_ok=True)
    for relative in LIVE_ARTIFACTS:
        source = ROOT / relative
        if source.exists():
            target = backup / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    config["overpass_attempt_limit"] = 1
    config["paths"] = dict(config["paths"])
    staged_paths = {
        "graph": f"data/interim/osm_refresh/{stamp}/network.graphml",
        "gateways": f"data/interim/osm_refresh/{stamp}/gateways.json",
        "boundary": f"data/interim/osm_refresh/{stamp}/county_boundary.geojson",
        "network_metadata": f"data/interim/osm_refresh/{stamp}/network_metadata.json",
        "geometry": f"data/interim/osm_refresh/{stamp}/edge_geometry.geojson",
        "demand": f"data/interim/osm_refresh/{stamp}/od_zones.csv",
        "zone_snaps": f"data/interim/osm_refresh/{stamp}/zone_snap_distances.csv",
        "checkpoints": f"data/interim/osm_refresh/{stamp}/closure_checkpoints",
        "criticality_preview": f"data/interim/osm_refresh/{stamp}/edge_criticality_preview.csv",
        "criticality": f"data/interim/osm_refresh/{stamp}/edge_criticality.csv",
        "aadt_validation": f"data/interim/osm_refresh/{stamp}/aadt_validation.csv",
        "aadt_validation_summary": f"data/interim/osm_refresh/{stamp}/aadt_validation_summary.json",
    }
    config["paths"].update(staged_paths)
    config_path = stage / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    (stage / "status.json").write_text(
        json.dumps({
            "status": "prepared",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "backup": str(backup.relative_to(ROOT)),
            "live_artifacts_preserved": True,
        }, indent=2),
        encoding="utf-8",
    )
    return stage, config_path


def validate_stage(stage: Path) -> dict:
    required = (
        "network.graphml",
        "gateways.json",
        "county_boundary.geojson",
        "network_metadata.json",
        "edge_geometry.geojson",
        "od_zones.csv",
        "zone_snap_distances.csv",
        "edge_criticality.csv",
        "aadt_validation.csv",
        "aadt_validation_summary.json",
    )
    missing = [name for name in required if not (stage / name).exists()]
    if missing:
        raise RuntimeError(f"Staged refresh is incomplete; missing: {missing}")
    return {
        "status": "validated",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "artifacts": required,
    }


def promote_stage(stage: Path) -> None:
    missing = [name for name in PROMOTION_TARGETS if not (stage / name).is_file()]
    if missing:
        raise RuntimeError(f"Cannot promote missing staged artifacts: {missing}")

    prepared = []
    replaced = []
    temporary_paths = set()
    preserve_paths = set()

    def copy_to_temporary(source: Path, target: Path, suffix: str) -> Path:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.",
            suffix=suffix,
            dir=target.parent,
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        temporary_paths.add(temporary)
        shutil.copy2(source, temporary)
        return temporary

    try:
        for name, relative_target in PROMOTION_TARGETS.items():
            target = ROOT / relative_target
            target.parent.mkdir(parents=True, exist_ok=True)
            staged_copy = copy_to_temporary(stage / name, target, ".refreshing")
            had_original = target.exists()
            rollback_copy = (
                copy_to_temporary(target, target, ".rollback")
                if had_original
                else None
            )
            prepared.append((target, staged_copy, rollback_copy, had_original))

        for item in prepared:
            target, staged_copy, rollback_copy, had_original = item
            staged_copy.replace(target)
            replaced.append(item)
    except Exception as promotion_error:
        rollback_errors = []
        for target, _, rollback_copy, had_original in reversed(replaced):
            try:
                if had_original:
                    rollback_copy.replace(target)
                elif target.exists():
                    target.unlink()
            except OSError as rollback_error:
                if rollback_copy is not None and rollback_copy.exists():
                    preserve_paths.add(rollback_copy)
                    rollback_errors.append(
                        f"{target}: {rollback_error}; backup retained at {rollback_copy}"
                    )
                else:
                    rollback_errors.append(f"{target}: {rollback_error}")

        cleanup_errors = []
        for temporary in temporary_paths - preserve_paths:
            try:
                if temporary.exists():
                    temporary.unlink()
            except OSError as cleanup_error:
                cleanup_errors.append(f"{temporary}: {cleanup_error}")

        details = []
        if rollback_errors:
            details.append(f"rollback failed for {rollback_errors}")
        else:
            details.append("all replaced live artifacts were restored")
        if cleanup_errors:
            details.append(f"temporary-file cleanup failed for {cleanup_errors}")
        message = f"Staged refresh promotion failed; {'; '.join(details)}"
        (stage / "status.json").write_text(
            json.dumps({
                "status": "promotion_failed",
                "failed_at": datetime.now(timezone.utc).isoformat(),
                "promoted": False,
                "live_artifacts_restored": not rollback_errors,
                "error": str(promotion_error),
                "recovery_errors": rollback_errors + cleanup_errors,
            }, indent=2),
            encoding="utf-8",
        )
        raise RuntimeError(message) from promotion_error

    for temporary in temporary_paths:
        if temporary.exists():
            temporary.unlink()

    (stage / "status.json").write_text(
        json.dumps({
            "status": "promoted",
            "promoted_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2),
        encoding="utf-8",
    )


def refresh(stamp: str, promote: bool) -> None:
    stage, config_path = prepare_stage(stamp)
    try:
        _run([PYTHON, "src/02_build_network.py", "--config", str(config_path)])
        _run([
            PYTHON,
            "src/03_build_demand.py",
            "--od",
            str(ROOT / "data/raw/ut_od_main_JT00_2023.csv.gz"),
            "--xwalk",
            str(ROOT / "data/raw/ut_xwalk.csv.gz"),
            "--out",
            str(stage / "od_zones.csv"),
        ])
        _run([PYTHON, "src/04_build_criticality.py", "--config", str(config_path)])
        _run([PYTHON, "src/05_validate_aadt.py", "--config", str(config_path)])
    except Exception as exc:
        (stage / "status.json").write_text(
            json.dumps({
                "status": "failed",
                "failed_at": datetime.now(timezone.utc).isoformat(),
                "live_artifacts_preserved": True,
                "promoted": False,
                "error": str(exc),
            }, indent=2),
            encoding="utf-8",
        )
        raise
    status = validate_stage(stage)
    (stage / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    if promote:
        promote_stage(stage)
    print(f"Staged OSM refresh complete: {stage}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stamp",
        default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
    )
    parser.add_argument(
        "--promote",
        action="store_true",
        help="Promote validated staged artifacts to live paths",
    )
    arguments = parser.parse_args()
    refresh(arguments.stamp, arguments.promote)
