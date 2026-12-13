"""Aggregate S5 real-evaluation evidence into internal reports.

The S5 runner writes one directory per suite (raw cases, full metrics, ledgers,
run summary and budget evidence). This module only reads those immutable
artifacts plus the frozen dataset manifest and produces:

- ``report.json``: machine-readable internal metrics and unknowns;
- ``chart-data.json``: the raw arrays needed to draw charts;
- ``report.md``: human-readable baseline/retest summary.

It never calls a provider, never rewrites raw evidence, and never presents the
internal numbers as the organiser's official score.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from drivemind.config import ROOT

from .runner import DATASETS, SUITES


def load_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_cases(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


def _failure_row(case: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": case.get("id"),
        "phase": case.get("phase"),
        "query": case.get("query"),
        "status": case.get("status"),
        "path": case.get("path"),
        "error": case.get("error"),
        "failures": case.get("failures") or [],
        "reply": (case.get("reply") or "")[:400],
        "latency_ms": case.get("latency_ms"),
        "llm_calls": case.get("llm_calls"),
    }


def _headline_metrics(suite: str, metrics: dict[str, Any]) -> dict[str, Any]:
    """Small comparable metric dictionary used by the baseline/retest comparison."""
    if not metrics:
        return {}
    if suite == "m6_a1":
        cp = metrics.get("checkpoints") or {}
        io = metrics.get("internal_observations") or {}
        rounds = metrics.get("rounds_detail") or []
        round29 = next((row for row in rounds if row.get("round") == 29), None)
        return {
            "memory_probe_accuracy": metrics.get("memory_probe_accuracy"),
            "checkpoint_10_input_tokens": (cp.get("10") or {}).get("input_tokens"),
            "checkpoint_15_input_tokens": (cp.get("15") or {}).get("input_tokens"),
            "checkpoint_29_input_tokens": (round29 or {}).get("input_tokens"),
            "checkpoint_30_input_tokens": (cp.get("30") or {}).get("input_tokens"),
            "post25_max_input_tokens": io.get("max_input_tokens_post_warmup_known"),
            "window_ratio_28_30_vs_14_16": io.get("window_delta_ratio"),
            "probes_failed_count": len(metrics.get("probes_failed") or []),
            "total_calls": metrics.get("llm_calls_total"),
        }
    if suite == "a2":
        return {
            "tool_selection_accuracy": metrics.get("tool_selection_accuracy"),
            "tool_selection_position_accuracy": metrics.get("tool_selection_position_accuracy"),
            "task_completion_rate": metrics.get("task_completion_rate"),
            "cases_skipped": metrics.get("cases_skipped"),
            "total_calls": metrics.get("llm_calls_total"),
        }
    if suite == "a2_fault":
        return {
            "injected_cases": metrics.get("injected_cases"),
            "injected_confirmation_rate": metrics.get("injected_confirmation_rate"),
            "honest_failure_rate": metrics.get("honest_failure_rate"),
            "independent_operation_case_completion_rate":
                metrics.get("independent_operation_case_completion_rate"),
            "expectation_pass_rate": metrics.get("fault_completion_rate"),
            "total_calls": metrics.get("llm_calls_total"),
        }
    if suite == "a3":
        latency = metrics.get("latency_ms") or {}
        return {
            "fast_cases": metrics.get("fast_cases"),
            "fast_zero_llm_rate": metrics.get("fast_zero_llm_rate"),
            "latency_mean_ms": latency.get("mean"),
            "latency_p95_ms": latency.get("p95"),
            "latency_max_ms": latency.get("max"),
            "continuity_probes": metrics.get("continuity_probes"),
            "continuity_accuracy": metrics.get("continuity_accuracy"),
            "probes_failed_count": len(metrics.get("probes_failed") or []),
        }
    if suite == "a4":
        paired = metrics.get("paired_comparison") or {}
        accuracy = metrics.get("accuracy_comparison") or {}
        base = (metrics.get("base3") or {}).get("provider_input_tokens") or {}
        full = (metrics.get("all10") or {}).get("provider_input_tokens") or {}
        return {
            "base3_input_tokens_mean": base.get("mean"),
            "all10_input_tokens_mean": full.get("mean"),
            "paired_input_token_increase_ratio": paired.get("input_token_increase_ratio_paired"),
            "paired_usage_known": paired.get("paired_usage_known"),
            "tool_selection_base3": accuracy.get("tool_selection_base3"),
            "tool_selection_all10": accuracy.get("tool_selection_all10"),
            "task_completion_base3": accuracy.get("task_completion_base3"),
            "task_completion_all10": accuracy.get("task_completion_all10"),
        }
    if suite == "semantic":
        return {
            "tool_selection_accuracy": metrics.get("tool_selection_accuracy"),
            "task_completion_rate": metrics.get("task_completion_rate"),
            "total_calls": metrics.get("llm_calls_total"),
        }
    if suite == "a5":
        return {"ui_resolution_accuracy": metrics.get("ui_resolution_accuracy")}
    return {}


def build_report(runs_root: Path, *, label: str, product_sha: str | None = None,
                 budget_ledger: Path | None = None, balance_path: Path | None = None,
                 preflight_ledger: Path | None = None,
                 compare_summary: Path | None = None) -> dict[str, Any]:
    runs_root = Path(runs_root)
    frozen = load_json(DATASETS / "FROZEN.json") or {}
    evidence_index = load_json(DATASETS / "evidence_index.json") or {}
    suites: dict[str, Any] = {}
    case_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    chart: dict[str, Any] = {}

    for key, spec in SUITES.items():
        suite_dir = runs_root / key
        metrics = load_json(suite_dir / f"metrics-{key}.json")
        if metrics is None:
            suites[key] = {"status": "not_run", "title": spec.title}
            continue
        run = load_json(suite_dir / f"run-{key}.json") or {}
        cases = _read_cases(suite_dir / f"cases-{key}.jsonl")
        for case in cases:
            case_lookup[(key, case.get("id", ""))] = case
        failures = [_failure_row(case) for case in cases
                    if not case.get("ok") and not case.get("skipped")]
        skipped = [{"id": case.get("id"), "reason": case.get("skip_reason")}
                   for case in cases if case.get("skipped")]
        # Injected faults are expected failures, not provider/environment defects.
        model_errors = [
            _failure_row(case) for case in cases
            if case.get("error") in {"model_timeout", "model_error", "invalid_model_plan"}
            and not (case.get("fault") and (case.get("injected") or case.get("model_fault_injected")))
        ]
        suites[key] = {
            "status": run.get("status"),
            "title": spec.title,
            "measured": run.get("measured"),
            "planner": run.get("planner"),
            "run_mode": run.get("run_mode"),
            "settings": run.get("settings"),
            "cases": run.get("cases"),
            "case_limit": run.get("case_limit"),
            "cases_passed": run.get("cases_passed"),
            "case_pass_rate": run.get("case_pass_rate"),
            "metrics": metrics,
            "budget": run.get("budget"),
            "failures": failures,
            "skipped": skipped,
            "model_errors": model_errors,
            "ledgers": run.get("ledgers"),
        }

        if key == "m6_a1":
            chart["m6_token_curve"] = metrics.get("token_curve", [])
            rounds = metrics.get("rounds_detail") or []
            round29 = next((row for row in rounds if row.get("round") == 29), None)
            if isinstance(round29, dict):
                round29_turn = next(
                    (case for case in cases if case.get("id") == round29.get("id")), {})
                ledger_attempts: list[dict[str, Any]] = []
                turn_id = round29_turn.get("turn_id") if isinstance(round29_turn, dict) else None
                if turn_id:
                    for ledger_path in sorted(suite_dir.glob("ledger-*.jsonl")):
                        for line in ledger_path.read_text(encoding="utf-8").splitlines():
                            if not line.strip():
                                continue
                            try:
                                row = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if not isinstance(row, dict) or str(row.get("turn_id")) != str(turn_id):
                                continue
                            for attempt in row.get("model_attempts") or []:
                                if not isinstance(attempt, dict):
                                    continue
                                messages = attempt.get("messages")
                                tools_count = tools_chars = None
                                if isinstance(messages, list) and messages:
                                    try:
                                        payload = json.loads(messages[-1].get("content") or "{}")
                                        tools = payload.get("tools")
                                        if isinstance(tools, list):
                                            tools_count = len(tools)
                                            tools_chars = len(json.dumps(tools, ensure_ascii=False))
                                    except (json.JSONDecodeError, TypeError, AttributeError):
                                        pass
                                ledger_attempts.append({
                                    "outbound": bool(attempt.get("outbound")),
                                    "status": attempt.get("status"),
                                    "messages_chars": (len(json.dumps(messages, ensure_ascii=False))
                                                       if isinstance(messages, list) and messages else 0),
                                    "tools_count": tools_count,
                                    "tools_schema_chars": tools_chars,
                                })
                            break
                suites[key]["round_29_evidence"] = {
                    "id": round29.get("id"),
                    "round": 29,
                    "input_tokens": round29.get("input_tokens"),
                    "output_tokens": round29.get("output_tokens"),
                    "llm_calls": round29.get("llm_calls"),
                    "model_attempts": round29.get("model_attempts"),
                    "path": round29.get("path"),
                    "attempts": ledger_attempts,
                    "note": "完整会话第 29 轮（不孤立重放）；tools_count/schema_chars 取自该轮实际 messages",
                }
        elif key == "a2":
            chart["a2_per_case"] = [
                {"id": item.get("id"), "tool_selection_match": item.get("tool_selection_match"),
                 "task_ok": item.get("ok"), "status": item.get("status"),
                 "llm_calls": item.get("llm_calls")}
                for item in metrics.get("per_case", [])
            ]
        elif key == "a2_fault":
            chart["a2_fault_per_case"] = [
                {"id": item.get("id"), "fault_kind": item.get("fault_kind"),
                 "fault_injected_confirmed": item.get("fault_injected_confirmed"),
                 "independent_operations_completed": item.get("independent_operations_completed"),
                 "honest_failure_reported": item.get("honest_failure_reported"),
                 "expectation_task_ok": item.get("expectation_task_ok")}
                for item in metrics.get("per_case", [])
            ]
        elif key == "a3":
            chart["a3_fast_latencies"] = metrics.get("fast_case_details", [])
            chart["a3_continuity"] = metrics.get("probe_details", [])
        elif key == "a4":
            pairs = metrics.get("paired_comparison", {}).get("paired_ids", [])
            base_cases = {case.get("id"): case for case in _read_cases(suite_dir / "cases-a4-base3.jsonl")}
            full_cases = {case.get("id"): case for case in _read_cases(suite_dir / "cases-a4-all10.jsonl")}

            def tool_match(case: dict[str, Any]) -> bool | None:
                if case is None:
                    return None
                expected = case.get("expected_tools") or []
                actual = case.get("actual_tools") or []
                if len(expected) != len(actual):
                    return False
                for entry, got in zip(expected, actual):
                    allowed = [entry] if isinstance(entry, str) else list(entry)
                    if got not in allowed:
                        return False
                return True

            chart["a4_paired_tokens"] = [
                {
                    "id": case_id,
                    "base3_input_tokens": base_cases.get(case_id, {}).get("input_tokens"),
                    "all10_input_tokens": full_cases.get(case_id, {}).get("input_tokens"),
                    "base3_tool_match": tool_match(base_cases.get(case_id)),
                    "all10_tool_match": tool_match(full_cases.get(case_id)),
                }
                for case_id in pairs
            ]
        elif key == "semantic":
            chart["semantic_per_case"] = [
                {"id": item.get("id"), "tool_selection_match": item.get("tool_selection_match"),
                 "task_ok": item.get("ok"), "status": item.get("status"),
                 "reply": (item.get("reply") or "")[:200]}
                for item in cases
            ]

    facets: dict[str, Any] = {}
    for facet, payload in (evidence_index.get("facets") or {}).items():
        rows = []
        for reference in payload.get("cases", []):
            suite, case_id = reference.get("suite"), reference.get("id")
            case = case_lookup.get((suite, case_id))
            rows.append({
                "suite": suite,
                "id": case_id,
                "note": reference.get("note"),
                "evidence_available": case is not None,
                "ok": None if case is None else bool(case.get("ok")),
                "status": None if case is None else case.get("status"),
                "failures": [] if case is None else (case.get("failures") or []),
            })
        facets[facet] = {
            "description": payload.get("description"),
            "passed": sum(1 for row in rows if row["ok"] is True),
            "failed": sum(1 for row in rows if row["ok"] is False),
            "not_run": sum(1 for row in rows if row["ok"] is None),
            "evidence": rows,
        }

    ledger = load_json(Path(budget_ledger), None) if budget_ledger else None
    preflight = load_json(Path(preflight_ledger), None) if preflight_ledger else None
    balance = load_json(Path(balance_path), None) if balance_path else None

    def ledger_totals(data: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(data, dict):
            return None
        return {
            "requests": data.get("requests"),
            "calls": data.get("calls"),
            "unknown_usage_calls": data.get("unknown_usage_calls"),
            "input_tokens": data.get("input_tokens"),
            "output_tokens": data.get("output_tokens"),
            "cache_hit_tokens": data.get("cache_hit_tokens"),
            "cache_miss_tokens": data.get("cache_miss_tokens"),
        }

    baseline_totals = ledger_totals(ledger)
    preflight_totals = ledger_totals(preflight)
    combined_totals: dict[str, Any] | None = None
    if baseline_totals and preflight_totals:
        combined_totals = {}
        for name in ("requests", "calls", "unknown_usage_calls", "input_tokens", "output_tokens",
                     "cache_hit_tokens", "cache_miss_tokens"):
            left, right = baseline_totals.get(name), preflight_totals.get(name)
            combined_totals[name] = ((left or 0) + (right or 0)
                                     if isinstance(left, int) and isinstance(right, int) else None)
    report = {
        "label": label,
        "internal_only": True,
        "official_score": False,
        "generated_at": datetime.now(UTC).isoformat(),
        "product_sha": product_sha or _git_sha(),
        "baseline_commit": frozen.get("baseline_commit"),
        "runs_root": str(runs_root),
        "datasets": {
            "frozen_at": frozen.get("frozen_at"),
            "baseline_commit": frozen.get("baseline_commit"),
            "files": {
                name: {"frozen_sha256": info.get("frozen_sha256"),
                       "original_sha256": info.get("original_sha256"),
                       "rows": info.get("rows"), "phases": info.get("phases")}
                for name, info in (frozen.get("files") or {}).items()
            },
            "changes": frozen.get("changes"),
        },
        "suites": suites,
        "facets": facets,
        "budget": {
            "ledger": ledger,
            "preflight_ledger": preflight,
            "ledger_totals": {
                "baseline": baseline_totals,
                "preflight": preflight_totals,
                "combined": combined_totals,
            },
            "balance_check": balance,
            "note": (
                "费用为评测侧按官方峰时 list price 的保守估算（每请求前预留、usage 返回后结算）；"
                "未返回 usage 的请求保留保守预留并标记 unknown，绝不当 0。真实账单以供应商控制台为准。"
            ),
        },
        "unknowns": {
            "T0": None, "T": None, "T2": None,
            "official_protocol": None,
            "official_question_bank": None,
            "official_statistical_window": None,
            "note": "官方阈值/题库/统计窗口未公布，全部保持 null；内部自测不是官方评分。",
        },
        "limitations": [
            "业务数据为赛事要求的 Mock/自造 fixture，真实地图/语音服务不在本量化评测中重复计费。",
            "A5 scripted 只作组件证据，真实浏览器端到端由 ZCode 负责。",
            "M6/A1 的官方 token 上界 T0/T 未公布；报告的是内部实际 usage 与透明公式。",
            "contest 执行上限独立配置（默认 8s）；真实模型超时按实际失败记录，不隐藏。",
        ],
    }
    if compare_summary is not None:
        baseline = load_json(Path(compare_summary))
        if isinstance(baseline, dict) and isinstance(baseline.get("suites"), dict):
            rows: dict[str, Any] = {}
            for key in SUITES:
                base_suite = (baseline.get("suites") or {}).get(key) or {}
                new_suite = suites.get(key) or {}
                if base_suite.get("status") == "not_run" or new_suite.get("status") == "not_run":
                    rows[key] = {"status": "not_run"}
                    continue
                base_metrics = _headline_metrics(key, base_suite.get("metrics") or {})
                new_metrics = _headline_metrics(key, new_suite.get("metrics") or {})
                metric_rows: dict[str, Any] = {}
                for name in sorted(set(base_metrics) | set(new_metrics)):
                    before, after = base_metrics.get(name), new_metrics.get(name)
                    delta = (round(after - before, 6)
                             if isinstance(before, (int, float)) and isinstance(after, (int, float))
                             else None)
                    metric_rows[name] = {"baseline": before, "retest": after, "delta": delta}
                rows[key] = {
                    "baseline_status": base_suite.get("status"),
                    "retest_status": new_suite.get("status"),
                    "baseline_cases_passed": base_suite.get("cases_passed"),
                    "retest_cases_passed": new_suite.get("cases_passed"),
                    "baseline_case_pass_rate": base_suite.get("case_pass_rate"),
                    "retest_case_pass_rate": new_suite.get("case_pass_rate"),
                    "metrics": metric_rows,
                }
            baseline_combined = ((baseline.get("budget") or {}).get("ledger_totals") or {}).get("combined")
            baseline_calls = (baseline_combined.get("calls")
                              if isinstance(baseline_combined, dict)
                              else ((baseline.get("budget") or {}).get("ledger") or {}).get("calls"))
            report["comparison"] = {
                "baseline_label": baseline.get("label"),
                "baseline_product_sha": baseline.get("product_sha"),
                "retest_product_sha": report.get("product_sha"),
                "baseline_generated_at": baseline.get("generated_at"),
                "same_frozen_datasets": (
                    (baseline.get("datasets") or {}).get("files") ==
                    (report.get("datasets") or {}).get("files")
                ),
                "baseline_total_calls": baseline_calls,
                "retest_total_calls": (ledger or {}).get("calls"),
                "rows": rows,
                "note": (
                    "同一冻结数据集；产品 SHA 从 baseline 变为最终集成 SHA。数值为内部自测口径，"
                    "官方 T0/T/T2 仍为 null；失败/策略差异保留在各自报告中。"
                ),
            }
    chart["budget_by_suite"] = {
        key: ((value.get("budget") or {}).get("snapshot_after") or {}).get("suites", {})
        for key, value in suites.items() if value.get("budget")
    }
    report["chart_data_file"] = "chart-data.json"
    return {"report": report, "chart": chart}


def _git_sha() -> str:
    try:
        import subprocess

        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
    except Exception:
        return "unknown"


def _fmt(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# S5 真实量化评测报告（{report['label']}）")
    lines.append("")
    lines.append("> 内部自测证据，不是赛事官方评分；未知官方阈值保持 null，未返回 usage 不记 0。")
    lines.append("")
    lines.append("## 元信息")
    lines.append("")
    lines.append(f"- 标签：{report['label']}")
    lines.append(f"- 生成时间：{report['generated_at']}")
    lines.append(f"- 产品 SHA：`{report['product_sha']}`")
    lines.append(f"- 冻结基线：`{report['baseline_commit']}`")
    lines.append(f"- 运行目录：`{report['runs_root']}`")
    run_settings = next((suite.get("settings") for suite in report["suites"].values()
                         if suite.get("settings")), None)
    if run_settings:
        lines.append(f"- 模式/模型：`{run_settings.get('run_mode')}` / `{run_settings.get('deepseek_model')}` "
                     f"/ thinking={run_settings.get('deepseek_thinking')} / timeout={run_settings.get('timeout_s')}s")
    lines.append("")
    lines.append("## 主指标（内部口径）")
    lines.append("")
    for key, suite in report["suites"].items():
        title = suite.get("title") or key
        status = suite.get("status")
        metrics = suite.get("metrics") or {}
        lines.append(f"### {key} · {title}")
        lines.append("")
        lines.append(f"- status: `{status}` / planner: `{suite.get('planner')}` / mode: `{suite.get('run_mode')}`")
        if key == "m6_a1":
            internal = metrics.get("internal_observations") or {}
            cp = metrics.get("checkpoints") or {}
            lines.append(f"- 30 轮：{metrics.get('rounds')}（warmup {metrics.get('warmup_rounds')} / test {metrics.get('test_rounds')}）")
            lines.append(f"- 第 10/15/30 轮 input tokens（按原始轮号）："
                         f"{_fmt((cp.get('10') or {}).get('input_tokens'))} / "
                         f"{_fmt((cp.get('15') or {}).get('input_tokens'))} / "
                         f"{_fmt((cp.get('30') or {}).get('input_tokens'))}")
            lines.append(f"- 15→30 点差/比率：{_fmt(internal.get('point_delta_input_tokens'))} / "
                         f"{_fmt(internal.get('point_delta_ratio'))}")
            lines.append(f"- 14–16 窗口均值 / 28–30 窗口均值 / 比率："
                         f"{_fmt(internal.get('window_14_16_mean_input_tokens'))} / "
                         f"{_fmt(internal.get('window_28_30_mean_input_tokens'))} / "
                         f"{_fmt(internal.get('window_delta_ratio'))}")
            lines.append(f"- 后 25 轮已知最大 input：{_fmt(internal.get('max_input_tokens_post_warmup_known'))}")
            lines.append(f"- 记忆探针准确率：{_fmt(metrics.get('memory_probe_accuracy'))} "
                         f"(失败 {metrics.get('probes_failed')})")
            lines.append(f"- 真实零调用轮：{len(internal.get('real_zero_call_rounds') or [])} / "
                         f"unknown usage 轮：{internal.get('unknown_usage_rounds')}")
            round29 = suite.get("round_29_evidence")
            if round29:
                lines.append(f"- 第 29 轮（完整会话内）：input={_fmt(round29.get('input_tokens'))} / "
                             f"output={_fmt(round29.get('output_tokens'))} / "
                             f"llm_calls={round29.get('llm_calls')} / path={round29.get('path')}")
                for attempt in round29.get("attempts") or []:
                    lines.append(f"  - attempt outbound={attempt.get('outbound')} "
                                 f"status={attempt.get('status')} messages_chars={attempt.get('messages_chars')} "
                                 f"tools_count={attempt.get('tools_count')} "
                                 f"tools_schema_chars={attempt.get('tools_schema_chars')}")
        elif key == "a2" or key == "semantic":
            lines.append(f"- 有序工具选择正确率：{_fmt(metrics.get('tool_selection_accuracy'))} "
                         f"({metrics.get('tool_selection_correct')}/{metrics.get('tool_selection_denominator')})")
            lines.append(f"- 整任务完成率：{_fmt(metrics.get('task_completion_rate'))} "
                         f"({metrics.get('task_completion_correct')}/{metrics.get('task_completion_denominator')})")
            lines.append(f"- 跳过：{metrics.get('cases_skipped')}；per-case 证据见 cases 文件")
        elif key == "a2_fault":
            lines.append(f"- 故障实际注入确认：{metrics.get('injected_cases')} / {metrics.get('cases_evaluated')}")
            lines.append(f"- 独立操作完成率（有独立步骤的用例）："
                         f"{_fmt(metrics.get('independent_operation_case_completion_rate'))} "
                         f"({metrics.get('independent_operation_completed_cases')}/"
                         f"{metrics.get('independent_operation_expected_cases')})")
            lines.append(f"- 独立步骤完成数/期望步骤：{metrics.get('independent_operation_completed_steps')} / "
                         f"{metrics.get('independent_operation_expected_steps')}")
            lines.append(f"- 如实告知失败率：{_fmt(metrics.get('honest_failure_rate'))}")
            lines.append(f"- 数据集预期通过率（不等于完整任务成功）：{_fmt(metrics.get('fault_completion_rate'))}")
        elif key == "a3":
            latency = metrics.get("latency_ms") or {}
            lines.append(f"- 快路径：{metrics.get('fast_cases')} 条；零真实 LLM 率：{_fmt(metrics.get('fast_zero_llm_rate'))}")
            lines.append(f"- 时延 mean/p50/p95/max：{_fmt(latency.get('mean'))} / {_fmt(latency.get('p50'))} / "
                         f"{_fmt(latency.get('p95'))} / {_fmt(latency.get('max'))} ms")
            lines.append(f"- 衔接探针：{metrics.get('continuity_probes')}/10；正确率："
                         f"{_fmt(metrics.get('continuity_accuracy'))}（失败 {metrics.get('probes_failed')}）")
        elif key == "a4":
            paired = metrics.get("paired_comparison") or {}
            accuracy = metrics.get("accuracy_comparison") or {}
            lines.append(f"- 同初始状态：{metrics.get('same_initial_state')}；配对样本："
                         f"{paired.get('paired_usage_known')}/{paired.get('paired_cases')}"
                         f"（unknown {paired.get('unknown_pairs')}）")
            base = (metrics.get("base3") or {}).get("provider_input_tokens") or {}
            full = (metrics.get("all10") or {}).get("provider_input_tokens") or {}
            lines.append(f"- input tokens 均值（有模型调用的样本，各 {base.get('samples')} 条）："
                         f"{_fmt(base.get('mean'))} / {_fmt(full.get('mean'))}")
            lines.append(f"- 配对（含真实零调用）input 均值："
                         f"{_fmt(paired.get('base3_input_tokens_mean_paired'))} / "
                         f"{_fmt(paired.get('all10_input_tokens_mean_paired'))}")
            lines.append(f"- 配对 token 增幅（仅两边 usage 均已知的 case id）：{_fmt(paired.get('input_token_increase_ratio_paired'))}")
            lines.append(f"- 工具选择正确率 base3/all10：{_fmt(accuracy.get('tool_selection_base3'))} / "
                         f"{_fmt(accuracy.get('tool_selection_all10'))}")
            lines.append(f"- 整任务完成率 base3/all10：{_fmt(accuracy.get('task_completion_base3'))} / "
                         f"{_fmt(accuracy.get('task_completion_all10'))}")
        elif key == "a5":
            lines.append(f"- 组件 UI 指代准确率：{_fmt(metrics.get('ui_resolution_accuracy'))}（仅辅助证据，非端到端）")
        for failure in suite.get("failures", [])[:8]:
            lines.append(f"- 失败 `{failure.get('id')}`：{failure.get('failures')} / status={failure.get('status')}")
        lines.append("")
    comparison = report.get("comparison")
    if comparison:
        lines.append("## Baseline vs Retest 对比（同一冻结数据集）")
        lines.append("")
        lines.append(f"- baseline 产品 SHA：`{comparison.get('baseline_product_sha')}`"
                     f"（{comparison.get('baseline_label')}，{comparison.get('baseline_generated_at')}）")
        lines.append(f"- retest 产品 SHA：`{comparison.get('retest_product_sha')}`")
        lines.append(f"- 冻结数据集一致：{comparison.get('same_frozen_datasets')}；"
                     f"模型调用 baseline/retest：{comparison.get('baseline_total_calls')}/"
                     f"{comparison.get('retest_total_calls')}")
        lines.append(f"- 说明：{comparison.get('note')}")
        lines.append("")
        for key, row in (comparison.get("rows") or {}).items():
            if not isinstance(row, dict) or row.get("status") == "not_run":
                lines.append(f"### {key}")
                lines.append("- status: not_run（一侧缺失，未比较）")
                lines.append("")
                continue
            lines.append(f"### {key}")
            lines.append(f"- cases passed（baseline → retest）："
                         f"{row.get('baseline_cases_passed')} → {row.get('retest_cases_passed')}；"
                         f"case pass rate：{_fmt(row.get('baseline_case_pass_rate'))} → "
                         f"{_fmt(row.get('retest_case_pass_rate'))}")
            for name, values in (row.get("metrics") or {}).items():
                if not isinstance(values, dict):
                    continue
                before = _fmt(values.get("baseline"))
                after = _fmt(values.get("retest"))
                delta = values.get("delta")
                delta_text = (f"{delta:+.6f}".rstrip("0").rstrip(".")
                              if isinstance(delta, (int, float)) else "n/a")
                lines.append(f"- {name}：{before} → {after}（Δ {delta_text}）")
            lines.append("")
    lines.append("## M1–M3 证据索引（内部映射）")
    lines.append("")
    lines.append("| facet | passed | failed | not_run |")
    lines.append("| --- | ---: | ---: | ---: |")
    for facet, payload in report["facets"].items():
        lines.append(f"| {facet} | {payload['passed']} | {payload['failed']} | {payload['not_run']} |")
    lines.append("")
    lines.append("## 预算与费用")
    lines.append("")
    budget = report["budget"]
    ledger = budget.get("ledger") or {}
    preflight = budget.get("preflight_ledger") or {}
    totals = budget.get("ledger_totals") or {}
    if ledger:
        label = report.get("label") or "run"
        lines.append(f"- {label} 硬上限：{ledger.get('cap_cny')} CNY；已结算估算：{ledger.get('spent_cny')}；"
                     f"剩余：{ledger.get('remaining_cny')}")
        lines.append(f"- {label} 请求数/上限：{ledger.get('requests')}/{ledger.get('max_requests')}；"
                     f"unknown usage 请求：{ledger.get('unknown_usage_calls')}")
        lines.append(f"- {label} 供应商 usage：input {ledger.get('input_tokens')} tokens，"
                     f"output {ledger.get('output_tokens')} tokens；"
                     f"cache hit/miss {ledger.get('cache_hit_tokens')}/{ledger.get('cache_miss_tokens')}")
        suite_calls = {
            name: item.get("calls") for name, item in (ledger.get("suites") or {}).items()
            if isinstance(item, dict)
        }
        lines.append(f"- 各 suite 实际模型调用数（{label}）：{suite_calls}")
    else:
        lines.append("- 未提供本轮预算账本文件。")
    if preflight:
        lines.append(f"- 预检账本：cap {preflight.get('cap_cny')} CNY；已结算估算 "
                     f"{preflight.get('spent_cny')}；请求 {preflight.get('requests')} 次；"
                     f"input {preflight.get('input_tokens')} / output {preflight.get('output_tokens')} tokens")
    combined = totals.get("combined")
    if combined:
        lines.append(f"- **累计（预检 + baseline）**：请求 {combined.get('requests')} 次 / 模型调用 "
                     f"{combined.get('calls')} 次；input {combined.get('input_tokens')} tokens，"
                     f"output {combined.get('output_tokens')} tokens；cache hit/miss "
                     f"{combined.get('cache_hit_tokens')}/{combined.get('cache_miss_tokens')}；"
                     f"unknown usage {combined.get('unknown_usage_calls')}")
        lines.append("- Token 合计口径：`requests` 为预算守卫预留请求数（含结算），`calls` 为实际返回 usage "
                     "的模型调用数；preflight 与 baseline 使用独立 cap，累计 cap 不可相加为单一上限。")
    balance = budget.get("balance_check") or {}
    if balance:
        if balance.get("balances"):
            lines.append(f"- 余额核对（只读）：{balance.get('balances')} checked_at={balance.get('checked_at')}")
        elif balance.get("observations"):
            latest = balance["observations"][-1]
            lines.append(f"- 余额核对（只读，最近一次）：{latest.get('currency')} {latest.get('total_balance')} "
                         f"checked_at={latest.get('checked_at')}")
            lines.append(f"- 余额观察：{balance.get('interpretation')}")
    lines.append(f"- 说明：{budget.get('note')}")
    lines.append("")
    lines.append("## 数据集散列（冻结）")
    lines.append("")
    lines.append("| 文件 | rows | frozen sha256 | original sha256 |")
    lines.append("| --- | ---: | --- | --- |")
    for name, info in (report["datasets"].get("files") or {}).items():
        lines.append(f"| {name} | {info.get('rows')} | `{info.get('frozen_sha256')}` | "
                     f"`{info.get('original_sha256')}` |")
    lines.append("")
    lines.append("## 未知与限制")
    lines.append("")
    for unknown, value in report["unknowns"].items():
        if unknown != "note":
            lines.append(f"- {unknown}: {value}")
    for limitation in report["limitations"]:
        lines.append(f"- {limitation}")
    lines.append("")
    lines.append("## 失败 / 待优化（真实失败保留，不删除）")
    lines.append("")
    any_failure = False
    for key, suite in report["suites"].items():
        for failure in suite.get("failures", []):
            any_failure = True
            lines.append(f"- `{key}/{failure.get('id')}`：{failure.get('failures')}；"
                         f"status={failure.get('status')}；reply={failure.get('reply')}")
    core_candidates = [(key, row) for key, suite in report["suites"].items()
                       for row in suite.get("model_errors", [])
                       if row.get("error") in {"model_timeout", "model_error", "invalid_model_plan"}]
    if core_candidates:
        lines.append("")
        lines.append("### 核心/环境相关候选（真实失败，需归属确认，未跨归属修改）")
        for key, row in core_candidates[:20]:
            lines.append(f"- `{key}/{row.get('id')}` error={row.get('error')} status={row.get('status')}")
    if not any_failure and not core_candidates:
        lines.append("- 本轮无失败用例。")
    lines.append("")
    return "\n".join(lines) + "\n"


def write_report(out_dir: Path, report: dict[str, Any], chart: dict[str, Any]) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report_json = out_dir / "report.json"
    report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    chart_path = out_dir / "chart-data.json"
    chart_path.write_text(json.dumps(chart, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path = out_dir / "report.md"
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    return {"json": str(report_json), "chart": str(chart_path), "markdown": str(markdown_path)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate S5 evaluation evidence into internal reports.")
    parser.add_argument("--runs-root", type=Path, required=True,
                        help="Directory containing one subdirectory per suite (baseline/retest separate).")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--product-sha", default=None)
    parser.add_argument("--budget-ledger", type=Path, default=None)
    parser.add_argument("--preflight-ledger", type=Path, default=None)
    parser.add_argument("--balance", type=Path, default=None)
    parser.add_argument("--compare-summary", type=Path, default=None,
                        help="Baseline report.json used for a baseline-vs-retest comparison table.")
    args = parser.parse_args(argv)
    built = build_report(args.runs_root, label=args.label, product_sha=args.product_sha,
                         budget_ledger=args.budget_ledger, balance_path=args.balance,
                         preflight_ledger=args.preflight_ledger,
                         compare_summary=args.compare_summary)
    paths = write_report(args.out, built["report"], built["chart"])
    print(json.dumps(paths, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
