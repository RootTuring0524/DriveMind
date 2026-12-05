# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-05T14:41:28.465213+00:00
运行配置：mode=dev，planner=mock，付费调用授权=False

统计说明：mode is not live/contest; --allow-paid-calls not given; DeepSeek credentials/model not configured

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a2 · blocked | blocked | 50 | 13 | — | 指标 unknown；LLM 调用 0 |
| a2_fault · blocked | blocked | 10 | 6 | — | 指标 unknown；LLM 调用 0 |
| a3 · partial | partial | 20 | 15 | 0.9375 | p50 0.2255 ms，p95 0.5655 ms；零调用率 1；衔接正确率 unknown |
| a4 · blocked | blocked | 10 | 10 | — | payload 估算增幅 2.8128；真实 token 增幅 unknown |
| a5 · component | component | 10 | 10 | 1 | UI 解析正确率 1（组件级） |
| m6_a1 · blocked | blocked | 40 | 15 | — | usage 已知轮次 11/30；messages 证据 29；记忆探针正确率 unknown |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |
| 真实模型 usage | unknown | 未授权付费调用或未配置凭证，未发起真实模型请求 |

## 套件详情

### a2 · blocked

- 用例：50，已评估 50，通过 13
- 通过率：不报告（套件状态不是 measured/component/partial，调试模式 mock planner 通过率为 0.26，不构成指标）
- 说明：mode is not live/contest; --allow-paid-calls not given; DeepSeek credentials/model not configured
- 指标：`{"cases": 50, "cases_skipped": 0, "tool_selection_accuracy": null, "cases_correct": 13, "llm_calls_total": 0, "measured": false, "internal_note": "内部自测口径；组委会统计窗口未公布。"}`

### a2_fault · blocked

- 用例：10，已评估 10，通过 6
- 通过率：不报告（套件状态不是 measured/component/partial，调试模式 mock planner 通过率为 0.6，不构成指标）
- 说明：mode is not live/contest; --allow-paid-calls not given; DeepSeek credentials/model not configured
- 指标：`{"cases": 10, "cases_skipped": 0, "fault_completion_rate": null, "injected_cases": 2, "llm_calls_total": 0, "measured": false, "internal_note": "内部口径：允许重试/换路径/如实告知失败 且 独立步骤继续视为完成；非官方故障计分细则。"}`

### a3 · partial

- 用例：20，已评估 16，通过 15
- 说明：mode is not live/contest; --allow-paid-calls not given; DeepSeek credentials/model not configured
- 指标：`{"fast_cases": 10, "fast_expectation_pass_rate": 1.0, "fast_zero_llm_cases": 10, "fast_zero_llm_rate": 1.0, "latency_ms": {"samples": 10, "mean": 0.288, "p50": 0.2255, "p95": 0.5654999999999997, "max": 0.723}, "ledger_messages_evidence": 1, "continuity_probes": 8, "continuity_accuracy": null, "measured": true, "continuity_measured": false, "internal_note": "时延取自同一运行时 TurnResult.latency_ms；official T 阈值未公布；本机数值非官方。"}`

### a4 · blocked

- 用例：10，已评估 10，通过 10
- 通过率：不报告（套件状态不是 measured/component/partial，调试模式 mock planner 通过率为 1，不构成指标）
- 说明：mode is not live/contest; --allow-paid-calls not given; DeepSeek credentials/model not configured
- 指标：`{"measured": false, "base3": {"cases": 10, "tool_selection_accuracy": null, "provider_input_tokens": {"samples": 0, "mean": null}, "payload_chars": {"mean": 2447.3}, "payload_token_estimate": 611.8, "llm_calls": 0}, "all10": {"cases": 10, "tool_selection_accuracy": null, "provider_input_tokens": {"samples": 0, "mean": null}, "payload_chars": {"mean": 9331.1}, "payload_token_estimate": 2332.8, "llm_calls": 0}, "payload_increase_ratio": 2.8128, "internal_note": "无真实模型时只报告 messages payload 字符数及 chars/4 估算（明确标注为估算，不是供应商 usage）；真实 token 增幅与选择正确率需 --allow-paid-calls。"}`

### a5 · component

- 用例：10，已评估 10，通过 10
- 说明：scripted component mode
- 指标：`{"cases": 10, "ui_resolution_accuracy": 1.0, "zero_llm_cases": 9, "component_mode": true, "internal_note": "组件级测量：脚本化 seed 结果视图后，仅测本地 UI 指代解析；不代表端到端模型指代。"}`

### m6_a1 · blocked

- 用例：40，已评估 40，通过 15
- 通过率：不报告（套件状态不是 measured/component/partial，调试模式 mock planner 通过率为 0.375，不构成指标）
- 说明：mode is not live/contest; --allow-paid-calls not given; DeepSeek credentials/model not configured
- 指标：`{"rounds": 30, "probes": 10, "usage_known_rounds": 11, "provider_usage_known_rounds": 0, "messages_evidence_rounds": 29, "llm_calls_total": 0, "external_outbound_attempts": 0, "internal_observations": {"note": "没有足够的真实供应商 usage 轮次（需真实模型），token 曲线仅作证据链展示", "provider_usage_rounds": 0}, "memory_probe_accuracy": null, "official_thresholds": {"T0": null, "T": null, "T2": null, "note": "官方未公布，缺失保持 null，不猜测"}, "measured": false}`
- token 曲线（逐轮）见 `metrics-m6_a1.json` 与 `cases-m6_a1.jsonl`。

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：0
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

