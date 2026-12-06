# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-06T11:00:48.863493+00:00
运行配置：mode=dev，planner=mock，付费调用授权=False

统计说明：mode is not live/contest; --allow-paid-calls not given; evaluation budget guard not configured (--budget-cny/--budget-ledger)

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a2_fault · blocked | blocked | 10 | 6 | — | 指标 unknown；LLM 调用 0 |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |
| 真实模型 usage | unknown | 未授权付费调用或未配置凭证，未发起真实模型请求 |

## 套件详情

### a2_fault · blocked

- 用例：10，已评估 10，通过 6
- 通过率：不报告（套件状态不是 measured/component/partial，调试模式 mock planner 通过率为 0.6，不构成指标）
- 说明：mode is not live/contest; --allow-paid-calls not given; evaluation budget guard not configured (--budget-cny/--budget-ledger)
- 指标：`{"cases": 10, "cases_evaluated": 10, "cases_skipped": 0, "injected_cases": 6, "injected_confirmation_rate": null, "injection_not_confirmed_ids": ["a2f-03", "a2f-04", "a2f-05", "a2f-06"], "honest_failure_reported": 6, "honest_failure_rate": null, "independent_operation_expected_cases": 5, "independent_operation_expected_steps": 5, "independent_operation_completed_cases": 2, "independent_operation_completed_steps": 2, "independent_operation_case_completion_rate": null, "independent_operation_completion_rate": null, "fault_completion_rate": null, "task_expectation_pass_count": 6, "task_expectation_denominator": 10, "llm_calls_total": 0, "per_case": [{"id": "a2f-01", "fault_kind": "tool_failure", "fault_tool": "weather_lookup", "fault_injected_confirmed": true, "status": "partial", "error": null, "reply": "工具故障。天气条件无法核实。座舱音量（模拟车辆）：音量已设为 40%。", "expected_tools": [["volume_set"]], "independent_expected_tools": [["volume_set"]], "actual_tools": ["volume_set"], "independent_operations_completed": true, "honest_failure_reported": true, "expectation_task_ok": true, "failures": [], "llm_calls": 0}, {"id": "a2f-02", "fault_kind": "tool_failure", "fault_tool": "music_playback", "fault_injected_confirmed": true, "status": "partial", "error": null, "reply": "工具故障。空调温度（模拟车辆）：主驾温度已设为 24°C。", "expected_tools": [["temperature_set"]], "independent_expected_tools": [["temperature_set"]], "actual_tools": ["temperature_set"], "independent_operations_completed": true, "honest_failure_reported": true, "expectation_task_ok": true, "failures": [], "llm_calls": 0}, {"id": "a2f-03", "fault_kind": "tool_failure", "fault_tool": "dining_search", "fault_injected_confirmed": false, "status": "clarify", "error": null, "reply": "请明确要操作的功能、城市或参数。", "expected_tools": [["weather_lookup"]], "independent_expected_tools": [["weather_lookup"]], "actual_tools": [], "independent_operations_completed": false, "honest_failure_reported": false, "expectation_task_ok": false, "failures": ["tools expected ['weather_`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：0
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

