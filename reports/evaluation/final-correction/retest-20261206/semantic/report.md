# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-06T12:35:02.088938+00:00
运行配置：mode=contest，planner=live_model，付费调用授权=True

统计说明：explicitly authorised paid calls with configured credentials and budget guard

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| semantic · budget_stopped | budget_stopped | 6 | 4 | — |  |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |

## 套件详情

### semantic · budget_stopped

- 用例：6，已评估 5，通过 4
- 通过率：不报告（套件状态不是 measured/component/partial，调试模式 mock planner 通过率为 0.8，不构成指标）
- 说明：explicitly authorised paid calls with configured credentials and budget guard; budget guard stopped the suite before all cases ran
- 指标：`{"cases": 6, "cases_evaluated": 5, "cases_skipped": 1, "skipped_ids": [{"id": "sem-06", "reason": "budget_exceeded: request_limit_reached"}], "tool_selection_accuracy": 0.8, "tool_selection_correct": 4, "tool_selection_denominator": 5, "tool_selection_position_accuracy": 0.8, "tool_selection_position_matches": 4, "tool_selection_positions": 5, "task_completion_rate": 0.8, "task_completion_correct": 4, "task_completion_denominator": 5, "cases_correct": 4, "llm_calls_total": 0, "per_case": [{"id": "sem-01", "status": "success", "ok": true, "failures": [], "expected_tools": [["temperature_set"]], "actual_tools": ["temperature_set"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["temperature_set"], "actual": "temperature_set", "match": true}], "llm_calls": 0, "latency_ms": 0.719}, {"id": "sem-02", "status": "success", "ok": true, "failures": [], "expected_tools": [["climate_mode"]], "actual_tools": ["climate_mode"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["climate_mode"], "actual": "climate_mode", "match": true}], "llm_calls": 0, "latency_ms": 0.211}, {"id": "sem-03", "status": "success", "ok": true, "failures": [], "expected_tools": [["dining_search"]], "actual_tools": ["dining_search"], "tool_selection_match": true, "tool_selection_detail": [{"position": 1, "expected": ["dining_search"], "actual": "dining_search", "match": true}], "llm_calls": 0, "latency_ms": 0.837}, {"id": "sem-04", "status": "clarify", "ok": false, "failures": ["tools expected [['volume_set']] got []", "status clarify not in ['success']"], "expected_tools": [["volume_set"]], "actual_tools": [], "tool_selection_match": false, "tool_selection_detail": [{"position": 1, "expected": ["volume_set"], "actual": null, "match": false}], "llm_calls": 0, "latency_ms": 0.054}, {"id": "sem-05", "status": "success", "ok": true, "failures": [], "expected_tools": [["temperature_set"]], "actual_tools": ["temperature_set"], "tool_sele`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：0
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

