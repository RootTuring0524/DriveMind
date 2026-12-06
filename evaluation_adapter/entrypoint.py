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
from datetime import UTC, datetime
from pathlib import Path

from drivemind.config import Settings
from drivemind.contracts import Mode

from .budget import EvaluationBudget, check_account_balance, estimate_suite_budget
from .report import aggregate, write_reports
from .runner import DATASETS, SUITES, RunOptions, dataset_manifest, load_cases, run_suite, write_suite_evidence


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--suite", choices=["all", "list", *sorted(SUITES)], default="all")
    cli.add_argument("--mode", choices=[mode.value for mode in Mode], default="dev")
    cli.add_argument("--catalog", choices=["base3", "all10"], default="all10")
    cli.add_argument("--planner", choices=["auto", "scripted"], default="auto",
                     help="scripted = component-only UI measurement with fixture seed plans")
    cli.add_argument("--allow-paid-calls", action="store_true",
                     help="Explicitly authorise real model calls (requires credentials and a budget guard).")
    cli.add_argument("--budget-cny", type=float, default=None,
                     help="Hard CNY cap for real-model runs; required with --allow-paid-calls.")
    cli.add_argument("--budget-ledger", type=Path,
                     default=Path("reports/evaluation/s5/budget-ledger.json"),
                     help="Persistent evaluation budget ledger shared by suite processes.")
    cli.add_argument("--max-requests", type=int, default=400,
                     help="Hard request-count cap for real-model runs.")
    cli.add_argument("--max-cases", type=int, default=None,
                     help="Preflight/partial run: evaluate only the first N cases (recorded in evidence).")
    cli.add_argument("--case-ids", default=None,
                     help="Minimal repro/retest: comma-separated case ids to evaluate (recorded in evidence).")
    cli.add_argument("--dry-run", action="store_true",
                     help="Offline budget/preflight estimate only; never sends a model request.")
    cli.add_argument("--check-balance", action="store_true",
                     help="Read-only provider balance check (no model tokens billed) and exit.")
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
    mode = Mode(args.mode)
    keys = sorted(SUITES) if args.suite == "all" else [args.suite]
    if args.check_balance:
        settings = Settings.from_env(mode)
        info = check_account_balance(settings)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        path = args.out_dir / f"balance-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
        path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({**info, "evidence": str(path)}, ensure_ascii=False, indent=2))
        return 0 if info.get("ok") else 1
    if args.dry_run:
        estimates: dict[str, dict] = {}
        for key in keys:
            cases = load_cases(args.datasets_dir / SUITES[key].filename)
            estimate = estimate_suite_budget(
                len(cases[:args.max_cases] if args.max_cases else cases))
            estimate["requires_model"] = SUITES[key].requires_model
            estimates[key] = estimate
        ledger_state = None
        if args.budget_ledger.is_file():
            try:
                ledger_state = json.loads(args.budget_ledger.read_text(encoding="utf-8"))
                ledger_state = {name: ledger_state.get(name) for name in
                                ("cap_cny", "spent_cny", "reserved_cny", "remaining_cny",
                                 "requests", "calls", "unknown_usage_calls")}
            except (OSError, json.JSONDecodeError):
                ledger_state = None
        payload = {
            "dry_run": True,
            "network_calls": 0,
            "suite_keys": keys,
            "mode": args.mode,
            "requested_paid_calls": args.allow_paid_calls,
            "estimates": estimates,
            "estimate_total_upper_cny": round(sum(item["cost_upper_cny"] for item in estimates.values()), 4),
            "budget": {
                "cap_cny": args.budget_cny,
                "ledger": str(args.budget_ledger),
                "max_requests": args.max_requests,
                "ledger_state": ledger_state,
                "note": (
                    "offline worst-case estimate only, not measured usage; per-request guard reserves "
                    "from the actual serialised message length before every HTTP call"
                ),
            },
            "checks": {
                "budget_cny_required_for_paid": args.budget_cny is not None,
                "single_suite_required_for_paid": args.suite != "all",
                "mode_is_contest_or_live": args.mode in {"live", "contest"},
            },
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if args.allow_paid_calls:
        problems = []
        if args.suite == "all":
            problems.append("paid runs must be invoked one suite at a time (not --suite all)")
        if args.budget_cny is None:
            problems.append("--budget-cny is required with --allow-paid-calls")
        if args.mode not in {"live", "contest"}:
            problems.append("paid runs require --mode live or --mode contest")
        if problems:
            print(json.dumps({"ok": False, "paid_safety_refusals": problems}, ensure_ascii=False, indent=2),
                  file=sys.stderr)
            return 2
    options = RunOptions(
        mode=mode, catalog=args.catalog, planner=args.planner,
        allow_paid_calls=args.allow_paid_calls, datasets_dir=args.datasets_dir,
        output_dir=args.out_dir, timeout_s=args.timeout,
        budget_cny=args.budget_cny,
        budget_ledger=args.budget_ledger if args.allow_paid_calls else None,
        max_requests=args.max_requests,
        max_cases=args.max_cases,
        case_ids=[item.strip() for item in args.case_ids.split(",") if item.strip()]
        if args.case_ids else None,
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
        if result.get("budget", {}).get("snapshot_after"):
            print(f"[budget] {key}: {json.dumps(result['budget']['snapshot_after'], ensure_ascii=False)}")
        if result["status"] == "budget_stopped":
            exit_code = 1
    if results:
        payload = aggregate(results, config, manifest)
        paths = write_reports(payload, args.out_dir)
        print(f"report: {paths['markdown']} | {paths['json']}")
    if exit_code:
        return exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
