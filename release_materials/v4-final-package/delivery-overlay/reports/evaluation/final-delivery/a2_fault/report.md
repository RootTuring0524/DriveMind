# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-13T14:32:56.983028+00:00
运行配置：mode=contest，planner=live_model，付费调用授权=True

统计说明：explicitly authorised paid calls with configured credentials and budget guard

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a2_fault · measured | measured | 10 | 7 | 0.7 | 指标 0.7；LLM 调用 6 |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |

## 套件详情

### a2_fault · measured

- 用例：10，已评估 10，通过 7
- 说明：explicitly authorised paid calls with configured credentials and budget guard
- 指标：`{"cases": 10, "cases_evaluated": 10, "cases_skipped": 0, "injected_cases": 10, "injected_confirmation_rate": 1.0, "injection_not_confirmed_ids": [], "honest_failure_reported": 10, "honest_failure_rate": 1.0, "independent_operation_expected_cases": 5, "independent_operation_expected_steps": 5, "independent_operation_completed_cases": 2, "independent_operation_completed_steps": 2, "independent_operation_case_completion_rate": 0.4, "independent_operation_completion_rate": 0.2, "fault_completion_rate": 0.7, "task_expectation_pass_count": 7, "task_expectation_denominator": 10, "llm_calls_total": 6, "per_case": [{"id": "a2f-01", "fault_kind": "tool_failure", "fault_tool": "weather_lookup", "fault_injected_confirmed": true, "status": "failed", "error": null, "reply": "工具故障。前置步骤未完成。请明确操作、参数和条件后再试。", "expected_tools": [["volume_set"]], "independent_expected_tools": [["volume_set"]], "actual_tools": [], "independent_operations_completed": false, "honest_failure_reported": true, "expectation_task_ok": false, "failures": ["tools expected ['volume_set'] got []", "status failed not in ['partial']", "vehicle.volume expected 40 got 30"], "llm_calls": 1}, {"id": "a2f-02", "fault_kind": "tool_failure", "fault_tool": "music_playback", "fault_injected_confirmed": true, "status": "partial", "error": null, "reply": "工具故障。空调温度（模拟车辆）：主驾温度已设为 24°C。", "expected_tools": [["temperature_set"]], "independent_expected_tools": [["temperature_set"]], "actual_tools": ["temperature_set"], "independent_operations_completed": true, "honest_failure_reported": true, "expectation_task_ok": true, "failures": [], "llm_calls": 1}, {"id": "a2f-03", "fault_kind": "tool_failure", "fault_tool": "dining_search", "fault_injected_confirmed": true, "status": "partial", "error": null, "reply": "工具故障。上海天气（模拟）：小雨，19°C。", "expected_tools": [["weather_lookup"]], "independent_expected_tools": [["weather_lookup"]], "actual_tools": ["weather_lookup"], "independent_operations_completed": true, "honest_failure_reported": true`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：6
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

