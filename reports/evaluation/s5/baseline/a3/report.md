# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-06T02:33:34.037552+00:00
运行配置：mode=contest，planner=live_model，付费调用授权=True

统计说明：explicitly authorised paid calls with configured credentials and budget guard

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a3 · measured | measured | 22 | 21 | 0.9545 | p50 0.366 ms，p95 1.6968 ms；零调用率 1；衔接正确率 0.9 |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |

## 套件详情

### a3 · measured

- 用例：22，已评估 22，通过 21
- 说明：explicitly authorised paid calls with configured credentials and budget guard
- 指标：`{"fast_cases": 12, "fast_case_details": [{"id": "a3-01", "latency_ms": 1.416, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-02", "latency_ms": 0.85, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-03", "latency_ms": 0.353, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-04", "latency_ms": 0.621, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-05", "latency_ms": 2.04, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-06", "latency_ms": 0.253, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-07", "latency_ms": 0.581, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-08", "latency_ms": 0.255, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-09", "latency_ms": 0.372, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-10", "latency_ms": 0.36, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-11", "latency_ms": 0.166, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}, {"id": "a3-12", "latency_ms": 0.167, "ok": true, "path": "fast", "llm_calls": 0, "failures": []}], "fast_expectation_pass_rate": 1.0, "fast_cases_failed": [], "fast_zero_llm_cases": 12, "fast_zero_llm_rate": 1.0, "fast_latency_samples": 12, "latency_ms": {"samples": 12, "mean": 0.62, "p50": 0.366, "p95": 1.6967999999999996, "max": 2.04, "note": "失败用例不排除；数值取自同一运行时 TurnResult.latency_ms。"}, "ledger_messages_evidence": 4, "continuity_probes": 10, "probe_count_expected": 10, "continuity_accuracy": 0.9, "continuity_denominator": 10, "probes_failed": ["a3-22"], "probe_details": [{"id": "a3-13", "ok": true, "status": "success", "failures": [], "reply": "杭州天气（模拟）：多云，21°C。模拟音乐（模拟）：已启动模拟播放。", "expected": {"tools": ["weather_lookup", "music_playback"], "status": ["success"], "vehicle": {"playing": true}, "reply_contains": ["21"]}, "llm_calls": 1, "latency_ms": 5178.404}, {"id": "a3-`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：0
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

