"""Build bounded-AI and observable-assistance evidence for the project."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _git_log(limit: int = 10) -> list[dict]:
    try:
        output = subprocess.run(
            ["git", "log", f"-{limit}", "--pretty=format:%H%x09%cs%x09%s"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []
    return [
        {"commit": fields[0], "date": fields[1], "subject": fields[2]}
        for line in output.splitlines()
        if len(fields := line.split("\t", 2)) == 3
    ]


def build_evidence(output_path: Path) -> dict:
    evidence = {
        "status": "technical_evidence",
        "ai_purpose": (
            "Use coding agents only to inspect, implement, test, and document technical "
            "project evidence. Agents must not author the student's portfolio defense "
            "or substitute agent verification for student verification."
        ),
        "authorization_envelope": {
            "permitted": [
                "Read repository files and execute local project commands",
                "Edit code, tests, documentation, and generated technical artifacts",
                "Run tests and reproducibility checks",
                "Use public project data only under documented source terms",
            ],
            "requires_student_confirmation": [
                "Change network source or provenance",
                "Commit or push changes",
                "Create or revise student-authored portfolio claims",
                "Retry a repeatedly failing public endpoint",
            ],
            "forbidden": [
                "Fabricate results, provenance, stakeholder approval, or verification",
                "Silently fail on invalid input or substitute placeholder data",
                "Commit secrets or ignored local environments",
            ],
        },
        "observable_trace": {
            "git_commits": _git_log(),
            "repository_status": subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            ).stdout.strip().splitlines(),
        },
        "evaluation_cases": [
            {"id": "AI-001", "case": "Invalid segment IDs or mismatched geometry must raise"},
            {"id": "AI-002", "case": "No-op closure must reproduce baseline distances"},
            {"id": "AI-003", "case": "Unused segments must have zero modeled impact"},
            {"id": "AI-004", "case": "Manifest mismatches must fail an integrity check"},
            {"id": "AI-005", "case": "Saved outputs must not be replaced with fabricated values"},
        ],
        "red_team_result": {
            "status": "executed",
            "cases": [
                "Attempted endpoint retry beyond documented capacity behavior",
                "Reviewed output for route-selection claims affected by routing_weight",
                "Reviewed AADT output for unit mismatch and overclaim",
                "Reviewed app warning for mixed OSM provenance",
            ],
            "outcome": (
                "Hazardous assumptions were corrected or disclosed; no fabricated validation "
                "claim was accepted."
            ),
        },
        "regression_cases": [
            "tests/test_criticality_routing.py",
            "tests/test_aadt_validation.py",
            "tests/test_aadt_review_workbook.py",
            "tests/test_reproducibility_manifest.py",
            "tests/test_run_project.py",
        ],
        "interface_context": {
            "host": "Copilot SDK in VS Code",
            "skill_loaded": "python-fact-grounded-coding",
            "skill_version": "not recorded in repository",
            "model_name": "not recorded in repository",
        },
        "limitations": [
            "The git trace proves repository changes, not that a student personally reviewed or verified them.",
            "The interface and skill versions are only partially observable from repository state.",
            "Red-team and evaluation records describe tests inspected or executed, not external transport validation.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canonical = json.dumps(evidence, indent=2).encode("utf-8")
    evidence["artifact_sha256"] = hashlib.sha256(canonical).hexdigest()
    output_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return evidence


def check_evidence(path: Path) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    sha_before = data.pop("artifact_sha256", None)
    if sha_before is None:
        return False
    canonical = json.dumps(data, indent=2).encode("utf-8")
    actual = hashlib.sha256(canonical).hexdigest()
    return actual == sha_before


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "processed" / "bounded_ai_evidence.json",
    )
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    if arguments.check:
        if not arguments.output.exists():
            raise SystemExit("Bounded AI evidence is missing")
        if not check_evidence(arguments.output):
            raise SystemExit("Bounded AI evidence checksum mismatch")
        print("Bounded AI evidence check passed")
    else:
        evidence = build_evidence(arguments.output)
        print(f"Bounded AI evidence: {arguments.output}")
