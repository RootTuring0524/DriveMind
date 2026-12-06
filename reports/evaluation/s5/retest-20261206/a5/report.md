# DriveMind V3 · S3 内部自测报告

> **内部自测，不是组委会官方评分。** 官方 T0/T/T2、统计窗口与正式协议未公布，保持为 null；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为未知（null）而非 0；快路径确实零模型调用才记 0。

生成时间（UTC）：2026-12-06T03:53:59.396815+00:00
运行配置：mode=dev，planner=mock，付费调用授权=False

统计说明：mode is not live/contest; --allow-paid-calls not given; evaluation budget guard not configured (--budget-cny/--budget-ledger)

## 汇总

| 套件 | 状态 | 用例 | 通过 | 通过率 | 关键指标 |
| --- | --- | ---: | ---: | ---: | --- |
| a5 · component | component | 10 | 10 | 1 | UI 解析正确率 1（组件级） |

## 未知与边界


| 项目 | 值 | 说明 |
| --- | --- | --- |
| T0 | unknown | 官方未公布，缺失保持 null |
| T | unknown | 官方未公布，缺失保持 null |
| T2 | unknown | 官方未公布，缺失保持 null |
| official_protocol | unknown | 官方未公布，缺失保持 null |
| 真实模型 usage | unknown | 未授权付费调用或未配置凭证，未发起真实模型请求 |

## 套件详情

### a5 · component

- 用例：10，已评估 10，通过 10
- 说明：scripted component mode
- 指标：`{"cases": 10, "ui_resolution_accuracy": 1.0, "zero_llm_cases": 9, "component_mode": true, "evidence_role": "auxiliary_component_only", "internal_note": "组件级测量：脚本化 seed 结果视图后，仅测本地 UI 指代解析；不代表端到端模型指代，真实浏览器端到端由 ZCode 负责。"}`

## 费用与证据

- LLM 发起尝试（external outbound）：0
- 账本记录的外部 LLM 调用计数：0
- 未配置真实凭证或未获授权时不会发起付费调用，费用 0。真实调用费用以供应商账单为准；本报告只记录提交次数 evidence，不估算金额。

原始逐轮记录见 `cases-<suite>.jsonl`、`metrics-<suite>.json` 与 `ledger-<suite>-<catalog>.jsonl`。

