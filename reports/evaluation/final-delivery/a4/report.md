# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-13T14:24:23.198419+00:00
运行配置：mode=contest，planner=live_model，付费调用授权=True

统计说明：explicitly authorised paid calls with configured credentials and budget guard

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a4 · measured | measured | 10 | 8 | 0.8 | payload 估算增幅 0.6751；真实 token 增幅 unknown |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |

## 套件详情

### a4 · measured

- 用例：10，已评估 10，通过 8
- 说明：explicitly authorised paid calls with configured credentials and budget guard
- 指标：`{"measured": true, "base3": {"cases": 10, "cases_evaluated": 10, "cases_skipped": 0, "tool_selection_accuracy": 0.8, "tool_selection_correct": 8, "tool_selection_denominator": 10, "tool_selection_position_accuracy": 0.8824, "task_completion_rate": 0.8, "task_completion_correct": 8, "provider_input_tokens": {"samples": 6, "mean": 1355.333, "median": 1397.5, "min": 973, "max": 1570, "known_rounds": 10, "unknown_rounds": [], "zero_call_rounds": ["a4-01", "a4-02", "a4-03", "a4-04"]}, "payload_chars": {"mean": 2857.9}, "payload_token_estimate": 714.5, "llm_calls": 6}, "all10": {"cases": 10, "cases_evaluated": 10, "cases_skipped": 0, "tool_selection_accuracy": 0.8, "tool_selection_correct": 8, "tool_selection_denominator": 10, "tool_selection_position_accuracy": 0.8824, "task_completion_rate": 0.8, "task_completion_correct": 8, "provider_input_tokens": {"samples": 6, "mean": 2102.0, "median": 2293.5, "min": 973, "max": 2466, "known_rounds": 10, "unknown_rounds": [], "zero_call_rounds": ["a4-01", "a4-02", "a4-03", "a4-04"]}, "payload_chars": {"mean": 4787.4}, "payload_token_estimate": 1196.8, "llm_calls": 6}, "same_initial_state": true, "state_isolation_note": "每条用例 reset=true，两个目录各自新建 runtime/session；同一 case id 使用相同查询与初始车辆状态，只有 catalog（base3/all10）不同。", "payload_increase_ratio": 0.6751, "paired_comparison": {"paired_ids": ["a4-01", "a4-02", "a4-03", "a4-04", "a4-05", "a4-06", "a4-07", "a4-08", "a4-09", "a4-10"], "paired_cases": 10, "paired_usage_known": 10, "paired_usage_known_ids": ["a4-01", "a4-02", "a4-03", "a4-04", "a4-05", "a4-06", "a4-07", "a4-08", "a4-09", "a4-10"], "unknown_pairs": [], "zero_token_pairs": ["a4-01", "a4-02", "a4-03", "a4-04"], "formula": "paired comparison uses only case ids where both catalogs returned integer input_tokens", "base3_input_tokens_mean_paired": 813.2, "all10_input_tokens_mean_paired": 1261.2, "input_token_delta_mean_paired": 448.0, "input_token_increase_ratio_paired": 0.5509}, "accuracy_comparison": {"tool_selection_base3": 0.8, "too`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：0
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

