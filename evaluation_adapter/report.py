"""Markdown/JSON reporting for the internal evaluation suites."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DISCLAIMER = (
    "> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，"
    "保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；"
    "快路径确实零模型调用才记 0。"
)


def _fmt(value: Any) -> str:
    if value is None:
        return "unknown"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def aggregate(results: dict[str, dict[str, Any]], configuration: dict[str, Any],
              manifest: dict[str, Any]) -> dict[str, Any]:
    llm_calls = sum(int(result["metrics"].get("llm_calls_total", 0) or 0) for result in results.values())
    outbound = 0
    for result in results.values():
        outbound += int(result["metrics"].get("external_outbound_attempts", 0) or 0)
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "internal_only": True,
        "official_scoring": False,
        "configuration": configuration,
        "datasets": manifest,
        "suites": {
            key: {
                "status": result["status"],
                "measured": result["measured"],
                "reason": result["reason"],
                "cases": result["cases"],
                "cases_evaluated": result["cases_evaluated"],
                "cases_passed": result["cases_passed"],
                "case_pass_rate": result["case_pass_rate"],
                "mock_mode_case_pass_rate": result.get("mock_mode_case_pass_rate"),
                "metrics": result["metrics"],
            }
            for key, result in results.items()
        },
        "totals": {
            "turns": sum(result["cases"] for result in results.values()),
            "llm_calls": llm_calls,
            "external_outbound_attempts": outbound,
            "paid_calls_authorised": configuration.get("paid", False),
        },
        "unknowns": {"T0": None, "T": None, "T2": None, "official_protocol": None},
        "cost_note": (
            "未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；"
            "本报告只记录提交次数 evidence，不估算金额。"
        ),
    }


def render_markdown(payload: dict[str, Any]) -> str:
    lines = ["# DriveMind V3 · S3 内部自测报告", "", DISCLAIMER, "",
             f"生成时间（UTC）：{payload['generated_at']}",
             f"运行配置：mode={payload['configuration']['run_mode']}，"
             f"planner={payload['configuration']['planner']}，"
             f"付费调用授权={payload['configuration']['paid']}", "",
             f"统计说明：{payload['configuration']['reason']}", "",
             "## 汇总", "",
             "| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |",
             "| --- | --- | ---: | ---: | ---: | --- |"]
    for key, suite in payload["suites"].items():
        metrics = suite["metrics"]
        highlight = ""
        if key == "m6_a1":
            highlight = (f"usage 已知轮次 {_fmt(metrics.get('usage_known_rounds'))}/{metrics.get('rounds')}；"
                         f"messages 证据 {_fmt(metrics.get('messages_evidence_rounds'))}；"
                         f"记忆探针正确率 {_fmt(metrics.get('memory_probe_accuracy'))}")
        elif key in {"a2", "a2_fault"}:
            rate = metrics.get("tool_selection_accuracy") if key == "a2" else metrics.get("fault_completion_rate")
            highlight = f"指标 {_fmt(rate)}；LLM 调用 {_fmt(metrics.get('llm_calls_total'))}"
        elif key == "a3":
            latency = metrics.get("latency_ms", {})
            highlight = (f"p50 {_fmt(latency.get('p50'))} ms，p95 {_fmt(latency.get('p95'))} ms；"
                         f"零调用率 {_fmt(metrics.get('fast_zero_llm_rate'))}；"
                         f"衔接正确率 {_fmt(metrics.get('continuity_accuracy'))}")
        elif key == "a4":
            highlight = (f"payload 估算增幅 {_fmt(metrics.get('payload_increase_ratio'))}；"
                         f"真实 token 增幅 {_fmt(metrics.get('input_token_increase_ratio'))}")
        elif key == "a5":
            highlight = f"UI 解析正确率 {_fmt(metrics.get('ui_resolution_accuracy'))}（组件级）"
        lines.append(
            f"| {key} · {suite['status']} | {_fmt(suite['status'])} | {suite['cases']} | "
            f"{suite['cases_passed']} | {_fmt(suite['case_pass_rate']) if suite['case_pass_rate'] is not None else '—'} | "
            f"{highlight} |"
        )
    lines += ["", "## 未知与边界", "", "",
              "| 项目 | 值 | 说明 |", "| --- | --- | --- |"]
    for name, value in payload["unknowns"].items():
        lines.append(f"| {name} | {_fmt(value)} | 官方未公布，缺失保持 null |")
    if not payload["configuration"]["paid"]:
        lines.append("| 真实模型 usage | unknown | 未授权付费调用或未配置凭证，未发起真实模型请求 |")
    lines += ["", "## 套件详情", ""]
    for key, suite in payload["suites"].items():
        lines.append(f"### {key} · {suite['status']}")
        lines.append("")
        lines.append(f"- 用例：{suite['cases']}，已评估 {suite['cases_evaluated']}，通过 {suite['cases_passed']}")
        if suite["case_pass_rate"] is None:
            lines.append("- 通过率：不报告（套件状态不是 measured/component/partial，"
                         f"调试模式 mock planner 通过率为 {_fmt(suite.get('mock_mode_case_pass_rate'))}，不构成指标）")
        lines.append(f"- 说明：{suite['reason']}")
        preview = {key: value for key, value in suite["metrics"].items() if key != "token_curve"}
        lines.append(f"- 指标：`{json.dumps(preview, ensure_ascii=False)[:2000]}`")
        if "token_curve" in suite["metrics"]:
            lines.append("- token 曲线（逐轮）见 `metrics-m6_a1.json` 与 `cases-m6_a1.jsonl`。")
        lines.append("")
    lines += ["## 费用与证据", "",
              f"- LLM 发起尝试（external outbound）：{payload['totals']['external_outbound_attempts']}",
              f"- 账本记录的外部 LLM 调用计数：{payload['totals']['llm_calls']}",
              f"- {payload['cost_note']}", "",
              "原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。", ""]
    return "\n".join(lines)


def write_reports(payload: dict[str, Any], output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "report.json"
    markdown_path = output_dir / "report.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(payload) + "\n", encoding="utf-8")
    return {"json": str(json_path), "markdown": str(markdown_path)}
