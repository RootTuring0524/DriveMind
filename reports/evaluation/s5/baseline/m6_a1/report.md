# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-06T02:28:08.552475+00:00
运行配置：mode=contest，planner=live_model，付费调用授权=True

统计说明：explicitly authorised paid calls with configured credentials and budget guard

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| m6_a1 · measured | measured | 40 | 38 | 0.95 | usage 已知轮次 30/30；messages 证据 21；记忆探针正确率 0.9 |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |

## 套件详情

### m6_a1 · measured

- 用例：40，已评估 40，通过 38
- 说明：explicitly authorised paid calls with configured credentials and budget guard
- 指标：`{"rounds": 30, "warmup_rounds": 5, "test_rounds": 25, "probes": 10, "probe_count_expected": 10, "probes_failed": ["m6-34"], "usage_known_rounds": 30, "provider_usage_known_rounds": 21, "unknown_usage_rounds": 0, "messages_evidence_rounds": 21, "probe_messages_evidence": 10, "llm_calls_total": 31, "external_outbound_attempts": 31, "rounds_detail": [{"round": 1, "id": "m6-01", "phase": "warmup", "speaker": "driver", "query": "把主驾的空调温度调到24度", "input_tokens": 0, "output_tokens": 0, "usage_known": true, "real_zero_call": true, "llm_calls": 0, "model_attempts": 0, "path": "fast", "status": "success", "error": null, "latency_ms": 2.048, "messages_evidence": false}, {"round": 2, "id": "m6-02", "phase": "warmup", "speaker": "driver", "query": "再高两度", "input_tokens": 0, "output_tokens": 0, "usage_known": true, "real_zero_call": true, "llm_calls": 0, "model_attempts": 0, "path": "fast", "status": "success", "error": null, "latency_ms": 1.436, "messages_evidence": false}, {"round": 3, "id": "m6-03", "phase": "warmup", "speaker": "driver", "query": "把音量调到40", "input_tokens": 0, "output_tokens": 0, "usage_known": true, "real_zero_call": true, "llm_calls": 0, "model_attempts": 0, "path": "fast", "status": "success", "error": null, "latency_ms": 0.736, "messages_evidence": false}, {"round": 4, "id": "m6-04", "phase": "warmup", "speaker": "passenger", "query": "打开通风模式", "input_tokens": 0, "output_tokens": 0, "usage_known": true, "real_zero_call": true, "llm_calls": 0, "model_attempts": 0, "path": "fast", "status": "success", "error": null, "latency_ms": 1.28, "messages_evidence": false}, {"round": 5, "id": "m6-05", "phase": "warmup", "speaker": "driver", "query": "播放音乐", "input_tokens": 936, "output_tokens": 24, "usage_known": true, "real_zero_call": false, "llm_calls": 1, "model_attempts": 1, "path": "slow", "status": "success", "error": null, "latency_ms": 5597.588, "messages_evidence": true}, {"round": 6, "id": "m6-06", "phase": "test", "speaker": "driver", "query": "查一下上海天气", "i`
- token 曲线（逐轮）见 `metrics-m6_a1.json` 与 `cases-m6_a1.jsonl`。

## 费用与证据

- LLM 发起尝试（external outbound）：31
- 账本记录的外部 LLM 调用计数：31
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

