# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-06T02:32:21.480204+00:00
运行配置：mode=contest，planner=live_model，付费调用授权=True

统计说明：explicitly authorised paid calls with configured credentials and budget guard

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a2 · measured | measured | 50 | 46 | 0.92 | 指标 0.94；LLM 调用 45 |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |

## 套件详情

### a2 · measured

- 用例：50，已评估 50，通过 46
- 说明：explicitly authorised paid calls with configured credentials and budget guard
- 指标：`{"cases": 50, "cases_evaluated": 50, "cases_skipped": 0, "skipped_ids": [], "tool_selection_accuracy": 0.94, "tool_selection_correct": 47, "tool_selection_denominator": 50, "tool_selection_position_accuracy": 0.9492, "tool_selection_position_matches": 56, "tool_selection_positions": 59, "task_completion_rate": 0.92, "task_completion_correct": 46, "task_completion_denominator": 50, "cases_correct": 46, "llm_calls_total": 45, "per_case": [{"id": "a2-01", "status": "success", "ok": true, "failures": [], "expected_tools": [["temperature_set"]], "actual_tools": ["temperature_set"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["temperature_set"], "actual": "temperature_set", "match": true}], "llm_calls": 0, "latency_ms": 1.924}, {"id": "a2-02", "status": "success", "ok": true, "failures": [], "expected_tools": [["temperature_set"]], "actual_tools": ["temperature_set"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["temperature_set"], "actual": "temperature_set", "match": true}], "llm_calls": 0, "latency_ms": 1.158}, {"id": "a2-03", "status": "success", "ok": true, "failures": [], "expected_tools": [["volume_set"]], "actual_tools": ["volume_set"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["volume_set"], "actual": "volume_set", "match": true}], "llm_calls": 0, "latency_ms": 0.562}, {"id": "a2-04", "status": "success", "ok": true, "failures": [], "expected_tools": [["weather_lookup"]], "actual_tools": ["weather_lookup"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["weather_lookup"], "actual": "weather_lookup", "match": true}], "llm_calls": 1, "latency_ms": 5340.363}, {"id": "a2-05", "status": "success", "ok": true, "failures": [], "expected_tools": [["weather_lookup"]], "actual_tools": ["weather_lookup"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["weather_lookup"], "actual`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：45
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

