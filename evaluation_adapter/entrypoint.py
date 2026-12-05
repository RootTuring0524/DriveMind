"""CLI entry point for the internal evaluation suites.

Examples::

    .venv\\Scripts\\python.exe -m evaluation_adapter --suite a3 --mode dev
    .venv\\Scripts\\python.exe -m evaluation_adapter --suite all --mode dev --out-dir reports/evaluation/s3-backend
    .venv\\Scripts\\python.exe -m evaluation_adapter --suite a2 --mode contest --allow-paid-calls

Paid model calls only happen with an explicit ``--allow-paid-calls`` flag, a
live/contest mode and configured credentials. Without that, model-dependent
suites run in local mock mode and are marked ``blocked``; they never fabricate
real token usage.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

from drivemind.contracts import Mode

from .report import aggregate, write_reports
from .runner import DATASETS, SUITES, RunOptions, dataset_manifest, run_suite, write_suite_evidence


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--suite", choices=["all", "list", *sorted(SUITES)], default="all")
    cli.add_argument("--mode", choices=[mode.value for mode in Mode], default="dev")
    cli.add_argument("--catalog", choices=["base3", "all10"], default="all10")
    cli.add_argument("--planner", choices=["auto", "scripted"], default="auto",
                     help="scripted = component-only UI measurement with fixture seed plans")
    cli.add_argument("--allow-paid-calls", action="store_true",
                     help="Explicitly authorise real model calls (requires configured credentials).")
    cli.add_argument("--datasets-dir", type=Path, default=DATASETS)
    cli.add_argument("--out-dir", type=Path, default=Path("reports/evaluation/s3-backend"))
    cli.add_argument("--timeout", type=float, default=None, help="Override per-turn timeout seconds.")
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    manifest = dataset_manifest(args.datasets_dir)
    if args.suite == "list":
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0
    keys = sorted(SUITES) if args.suite == "all" else [args.suite]
    options = RunOptions(
        mode=Mode(args.mode), catalog=args.catalog, planner=args.planner,
        allow_paid_calls=args.allow_paid_calls, datasets_dir=args.datasets_dir,
        output_dir=args.out_dir, timeout_s=args.timeout,
    )
    from .runner import configuration

    config = configuration(options)
    results: dict[str, dict] = {}
    exit_code = 0
    for key in keys:
        suite_options = options
        if key == "a5" and args.planner == "auto":
            # A5 measures local UI resolution behind a deterministic seed view;
            # the seed plan is instrumentation, not a model-quality claim.
            suite_options = replace(options, planner="scripted")
        try:
            result = asyncio.run(run_suite(key, suite_options))
        except (ValueError, OSError) as exc:
            print(f"[error] suite {key}: {exc}", file=sys.stderr)
            exit_code = 2
            continue
        results[key] = result
        written = write_suite_evidence(result, args.out_dir)
        print(f"[{result['status']}] {key}: cases={result['cases']} "
              f"passed={result['cases_passed']} rate={result['case_pass_rate']} "
              f"planner={result['planner']} mode={result['run_mode']} "
              f"files={list(written)}")
    if results:
        payload = aggregate(results, config, manifest)
        paths = write_reports(payload, args.out_dir)
        print(f"report: {paths['markdown']} | {paths['json']}")
    if exit_code:
        return exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
