"""Write a machine-readable internal evaluation report."""
import json
import platform
import subprocess
from pathlib import Path

from benchmark.metrics import summarize


def git_output(*args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], capture_output=True, encoding="utf-8", check=False)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def write_report(output: Path, dataset: Path, results: list[dict], *, error: str | None = None) -> dict:
    status = git_output("status", "--porcelain")
    report = {
        "scope": "DriveMind internal synthetic evaluation",
        "mode": "mock",
        "dataset": str(dataset),
        "commit": git_output("rev-parse", "HEAD"),
        "working_tree_dirty": bool(status) if status is not None else None,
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
