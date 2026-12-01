"""Write a machine-readable internal evaluation report."""
import json
import platform
import subprocess
from pathlib import Path

from benchmark.metrics import summarize


def write_report(output: Path, dataset: Path, results: list[dict], *, error: str | None = None) -> dict:
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=False)
    report = {
        "scope": "DriveMind internal synthetic evaluation",
        "mode": "mock",
        "dataset": str(dataset),
        "commit": revision.stdout.strip() if revision.returncode == 0 else None,
        "working_tree_dirty": bool(status.stdout.strip()) if status.returncode == 0 else None,
        "environment": {"python": platform.python_version(), "os": platform.system(),
                        "architecture": platform.machine()},
        "summary": summarize(results),
        "cases": results,
    }
    if error:
        report["error"] = error
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
