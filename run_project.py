"""Repository entry point for reproducibility checks and the demonstration app."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable


def run(command: list[str]) -> int:
    completed = subprocess.run(command, cwd=ROOT, check=False)
    return completed.returncode


def run_checks() -> int:
    manifest = ROOT / "data" / "processed" / "reproducibility_manifest.json"
    commands = (
        [PYTHON, "-m", "compileall", "-q", "app.py", "src", "tests"],
        [PYTHON, "-m", "pytest", "-q"],
        [PYTHON, "src/10_build_manifest.py", "--check"],
        [PYTHON, "src/11_build_ai_evidence.py", "--check"],
    )
    if not manifest.exists():
        print("Reproducibility manifest is missing.")
        return 1
    for command in commands:
        status = run(command)
        if status != 0:
            return status
    return 0


def run_app() -> int:
    return run([
        PYTHON,
        "-m",
        "streamlit",
        "run",
        "app.py",
        "--server.headless",
        "true",
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("check", help="Compile sources, run tests, and verify the manifest")
    subcommands.add_parser("app", help="Start the Streamlit demonstration app")
    subcommands.add_parser(
        "refresh-osm",
        help="Stage, validate, and promote a fresh OSM network refresh",
    )
    arguments = parser.parse_args()

    if arguments.command == "check":
        raise SystemExit(run_checks())
    if arguments.command == "app":
        raise SystemExit(run_app())
    return_code = run([PYTHON, "src/12_refresh_network.py", "--promote"])
    raise SystemExit(return_code)
