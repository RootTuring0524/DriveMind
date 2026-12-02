"""Run the internal DriveMind benchmark from the repository checkout."""
import argparse
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmark.dataset_loader import load_dataset
from benchmark.report import write_report
from benchmark.runner import case_result, describe_failure, run_case


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--provider", choices=["mock"], default="mock")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = []
    error = None
    try:
        cases = load_dataset(args.dataset)
    except (OSError, ValueError) as exc:
        error = str(exc)
        print(error, file=sys.stderr)
    else:
        for case in cases:
            try:
                result = run_case(case)
            except Exception as exc:
                result = case_result(case, [], [describe_failure("case runner", exc)])
            results.append(result)
    summary = write_report(args.output, args.dataset, results, error=error)["summary"]
    print(f"Local Mock evaluation: {summary['passed']}/{summary['total']} passed")
    return int(bool(error) or summary["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
