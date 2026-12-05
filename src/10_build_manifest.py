"""Build a reproducibility manifest and artifact registry for saved project outputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from importlib.metadata import PackageNotFoundError, version

import yaml


ROOT = Path(__file__).resolve().parents[1]


TRACKED_ARTIFACTS = (
    "config.yaml",
    "requirements.txt",
    "run_project.py",
    "src/11_build_ai_evidence.py",
    "src/13_build_aadt_review_workbook.py",
    "AGENTS.md",
    "README.md",
    "app.py",
    "data/raw/utah_county_boundary_osm_2026-11-20.geojson",
    "data/raw/udot_aadt_history_2023.xlsx",
    "data/raw/udot_routes_alrs_county_bbox_2026-12-04.json",
    "data/raw/ut_od_main_JT00_2023.csv.gz",
    "data/raw/ut_xwalk.csv.gz",
    "data/interim/county_boundary.geojson",
    "data/interim/network.graphml",
    "data/interim/od_zones.csv",
    "data/interim/gateways.json",
    "data/interim/zone_snap_distances.csv",
    "data/processed/edge_geometry.geojson",
    "data/processed/edge_criticality.csv",
    "data/processed/aadt_validation.csv",
    "data/processed/aadt_validation_summary.json",
    "data/processed/aadt_validation_spot_check.csv",
    "data/processed/aadt_candidate_review_updated.xlsx",
    "data/processed/speed_sensitivity/summary.json",
    "data/processed/gateway_sensitivity/summary.json",
    "data/processed/gateway_grouping_sensitivity/summary.json",
    "data/processed/tie_sensitivity/summary.json",
    "docs/artifact_registry.md",
    "docs/aadt_candidate_review_guide.md",
    "docs/bounded_ai_package.md",
    "docs/feedback_revision_plan.md",
    "data/processed/bounded_ai_evidence.json",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _git_value(arguments: list[str]) -> str | None:
    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None


def _package_versions(requirements_path: Path) -> dict[str, str]:
    packages = {}
    for raw_line in requirements_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        name = line.split("==", 1)[0].strip()
        pinned = line.split("==", 1)[1].strip() if "==" in line else None
        try:
            installed = version(name)
        except PackageNotFoundError:
            installed = None
        packages[name] = {
            "pinned": pinned,
            "installed": installed,
            "matches": pinned is not None and pinned == installed,
        }
    return packages


def build_manifest(output_path: Path) -> dict:
    config_path = ROOT / "config.yaml"
    requirements_path = ROOT / "requirements.txt"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    artifacts = []
    missing = []
    for relative in TRACKED_ARTIFACTS:
        path = ROOT / relative
        if not path.exists():
            missing.append(relative)
            artifacts.append({
                "path": relative,
                "status": "missing",
                "sha256": None,
                "size_bytes": None,
            })
            continue
        artifacts.append({
            "path": relative,
            "status": "present",
            "sha256": _sha256(path),
            "size_bytes": path.stat().st_size,
        })

    manifest = {
        "status": "provisional" if missing else "complete",
        "project": config.get("project"),
        "generated_by": "src/10_build_manifest.py",
        "git": {
            "commit": _git_value(["rev-parse", "HEAD"]),
            "branch": _git_value(["branch", "--show-current"]),
            "dirty": bool(_git_value(["status", "--porcelain"])),
        },
        "python": {
            "executable": sys.executable,
            "version": sys.version.split()[0],
        },
        "config": str(config_path.relative_to(ROOT)),
        "requirements": str(requirements_path.relative_to(ROOT)),
        "package_versions": _package_versions(requirements_path),
        "missing_expected_artifacts": missing,
        "artifacts": artifacts,
        "limitations": [
            "A saved manifest does not prove external source validity or student verification.",
            "Missing local intermediate artifacts are expected for ignored cache/download state.",
            "The existing processed network may retain the documented mixed-Overpass-endpoint provenance caveat.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def check_manifest(manifest_path: Path) -> bool:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    changed = []
    missing = []
    for artifact in manifest["artifacts"]:
        path = ROOT / artifact["path"]
        if not path.exists():
            missing.append(artifact["path"])
        elif artifact["sha256"] is not None and _sha256(path) != artifact["sha256"]:
            changed.append(artifact["path"])
    if missing or changed:
        print("Manifest check failed")
        if missing:
            print("Missing:")
            for path in missing:
                print(f"  {path}")
        if changed:
            print("Changed:")
            for path in changed:
                print(f"  {path}")
        return False
    print("Manifest check passed")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "processed" / "reproducibility_manifest.json",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check paths and hashes in an existing manifest",
    )
    arguments = parser.parse_args()
    if arguments.check:
        if not arguments.output.exists():
            raise FileNotFoundError(f"Manifest does not exist: {arguments.output}")
        raise SystemExit(0 if check_manifest(arguments.output) else 1)
    manifest = build_manifest(arguments.output)
    print(f"Reproducibility manifest: {arguments.output}")
    print(f"Present={len([a for a in manifest['artifacts'] if a['status'] == 'present'])}; Missing={len(manifest['missing_expected_artifacts'])}")
