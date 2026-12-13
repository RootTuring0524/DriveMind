# L1/L2 与 M1–M6/A1–A5 真实 API 评测报告（DSH）

- 候选 SHA：`7e8d02fa184b742eb742293195c90ceafcf1fe61`
- 模式：`contest`（真实 DeepSeek + 项目自造 Mock 业务），catalog `all10`
- 模型：`deepseek-flash`；官方 T0/T/T2/统计窗口未公布，保持 `null/unknown`
- 证据：`eval-summary.json`、`eval-summary.md`、各 suite 的 `cases-*/metrics-*/ledger-*`
- 费用：预算账本 93 次真实请求，input 170,105 / output 4,125 tokens，
  估算 **0.41426310 CNY**（供应商控制台账单为准）；unknown usage = 0。
- 另：live 产品探针使用真实高德/百炼/DeepSeek（见 `real-api-validation.md`）。

## L1（M1–M6）

| 项 | 实测证据 | 结果/限制 |
| --- | --- | --- |
| M1 自然语言/三域/隐式 | a2 50 条、semantic 6 条；真实模型 | a2 任务 43/50；semantic 任务 4/6；失败如实保留 |
| M2 多工具/跨域/条件 | a2 50 条；a2 失败集中在真实模型漏掉独立后续步骤 | 43/50；不得以历史 V3 数字替代 |
| M3 省略指代/长记忆 | m6_a1 30 轮 + 10 记忆探针 | 记忆 8/10；实测真实 messages/usage |
| M4 同页对话/卡片/状态 | 产品 HTTP/快照/界面由 ZCode 浏览器验证 | DSH 未把组件测试冒充浏览器 |
| M5 TTS/短口语 | 百炼 TTS/ASR live probe 成功；前端播放由 ZCode | 后端服务入口可用 |
| M6 真实 messages/token | m6_a1 `messages_evidence_rounds=20`；usage 全部 known | 真实 provider usage 记录到 ledger |

## L2（A1–A5）

| 项 | 实测 | 结论 |
| --- | --- | --- |
| A1 上下文稳态/30轮 | m6_a1 40 轮（5 warmup+25 test+10 probe） | round10 input 2,659；round15 2,065；round30 0（快路径）；14–16/28–30 窗口 -47.47%；官方阈值未知；记忆 8/10 |
| A2 工具选择/50条/故障 | a2 50 条、a2_fault 10 条 | 工具选择 43/50（86%），按位置 86.44%；故障诚实告知 100%，独立步骤完成率 40%，任务期望 7/10 |
| A3 高频零LLM/时延 | a3 22 条 | 12/12 快路径零真实 LLM；后端 `TurnResult.latency_ms` 平均 1.219ms、p95 2.29ms；连续性 10/10 |
| A4 3域 vs 10域 | a4 10 对 | base3 813.2 → all10 1261.2 input token（+55.09%），正确率均 80%；超过内部 ≤50% 目标（官方未知） |
| A5 UI 指代 | a5 component 10/10（零 LLM 9） | 仅组件；真实浏览器 A5 由 ZCode 负责，不能当浏览器成绩 |

## 关键失败（不隐藏）

- a2 7 条失败：真实模型在条件/多步请求中只执行第一工具，漏掉独立后续工具
  （如 weather+climate、weather+music、parking+climate、cinema+music）；
  详见 `a2/cases-a2.jsonl`、`a2/metrics-a2.json` 的 `failures`。
- a2_fault independent-step completion 40%；诚实失败 100%，独立步骤完成不等于整任务成功。
- m6_a1 32/40；记忆探针 8/10。tokens 点差值很大但与历史窗口口径不同，官方未知。
- A4 +55.09% input token 超过内部 50% 阈值；准确率未降。
- semantic 4/6；sem-04/sem-06 历史保护差异保留，未改冻结预期。
- a5 仅组件测试，不能算真实浏览器 A5。

## 复现

见 `real-api-validation.md` §4；每个 suite 输出到独立目录，不覆盖旧证据。
不使用真实支付/票务/音乐，不模拟真实车控；Mock 业务和模拟车辆均明确标注。
