# DriveMind V3 最终交付验收矩阵（M1–M6 / A1–A5，100 分结构）

> **内部真实验收证据，不是组委会官方评分。** 官方 T0/T/T2、正式题库、统计窗口和故障计分
> 细则未公布，相关阈值保持 `null`；不把内部自测写成官方得分，不声称满分。
>
> 本轮版本：最终候选 `b2235cd77df5396e3c71c4e41e2244eda6ee1ebb`（CI 47648688529 成功）。
> 真实复测：contest + `deepseek-flash` + thinking disabled + 自造 Mock 业务；付费证据在
> `reports/evaluation/final-correction/retest-20261206/`，旧 S5 证据只读保留。
>
> 状态：`PASS-实测`=本轮真实执行通过；`PARTIAL`=有真实失败/部分证据；`FAIL-保留`=保留失败；
> `UNTESTED-待验收`=等 ZCode/官方；`UNKNOWN-阈值`=官方阈值未知，不能判定达标。

## 0. 证据根目录

- 本轮真实复测：`reports/evaluation/final-correction/retest-20261206/`
  - 汇总：`summary/final-report.md`、`summary/report.md`、`summary/chart-data.json`、
    `summary/token-curve.png`、`summary/a3-latency.png`、`summary/a4-tokens.png`
  - 各套件原始：`m6_a1/`、`a2/`、`a2_fault/`、`a3-rerun/`、`a4/`、`semantic-rerun/`
  - 预算/余额：`budget-ledger.json`、`balance-*.json`、`balance-before.txt`、`balance-after.txt`
- 失败/停止尝试保留：`a3/`、`semantic/`（操作侧累计请求上限设置错误，0 次模型调用，未删）；
- 旧历史证据：`reports/evaluation/s5/`、`handover/s5-acceptance.md`、`handover/s5-a5-evidence.md`；
- Codex 最终浏览器证据：`handover/final-core.md`、`frontend/tests/v3/final-delivery.spec.ts`；
- 冻结数据：`evaluation_adapter/datasets/FROZEN.json`（未改预期）。

## 1. M1–M6（60 分结构）

| 评分项/子项 | 分值 | 测试输入 | 预期 | 实际结果（本轮最终证据） | 状态 |
| --- | ---: | --- | --- | --- | --- |
| M1 自然语言理解：同义/变体 | 4 | 「请把车内的空调温度调整到24度」等变体 | 识别意图/参数，非固定句特判 | Codex final-core 浏览器回归覆盖；旧 S5 浏览器 24°C；语义补充 sem-01/02/05 通过；`handover/final-core.md`、`.../semantic-rerun/` | PASS-本地浏览器证据；最终 ZCode 待核验 |
| M1 三域：车控/天气/音乐 | 4 | 空调 24°C、查上海天气、播放音乐 | 三域真实工具执行、来源正确 | A2 50/50 工具与任务；Codex 浏览器/后端回归覆盖；`.../a2/metrics-a2.json`、`handover/final-core.md` | PASS-实测（工具/任务）；最终 ZCode 待核验 |
| M1 隐式：冷/闷/嗓子干 | 4 | 「我有点冷」「车里有点闷」「嗓子干想喝东西」 | 冷→升温、闷→通风、口渴→餐饮 Mock/澄清 | 旧浏览器隐式三例通过；本轮 semantic 4/6，sem-04（澄清策略差异）、sem-06（冻结形状差异）失败保留；`.../semantic-rerun/metrics-semantic.json` | PARTIAL（真实语义 4/6，失败保留） |
| M2 多步工具 ≥2 | 5 | 空调→音量→音乐三步 | 至少 2 个工具按序执行并综合回复 | A2 有序工具 50/50、整任务 50/50；A2 故障中独立步骤完成 5/5；`.../a2/metrics-a2.json`、`.../a2_fault/metrics-a2_fault.json` | PASS-实测 |
| M2 跨域顺序/条件 | 7 | 「查上海天气，如果下雨就播放音乐」等 | 条件分支、顺序、独立失败隔离 | A2 50/50；A2 故障实际注入 10/10、如实告知 10/10；`.../a2*/` | PASS-实测 |
| M3 省略/指代 | 5 | 「再高两度」「音量再高一点」「第二个/这个」 | 基于权威值/可见项解析 | 旧浏览器 25→27、50→60、A5 摘要 10/10；Codex A5 本地浏览器 10/10；`handover/s5-acceptance.md`、`handover/final-core.md` | PASS-旧/本地证据；最终 ZCode 待核验 |
| M3 十轮有效记忆 | 5 | 13 轮后问之前音量/温度 | 轮次级精确、说话人归属 | M6 30 轮+10 探针记忆 10/10；旧浏览器轮次级回答保留；`.../m6_a1/metrics-m6_a1.json` | PASS-实测（探针）；最终 ZCode 待核验 |
| M4 同页三元素 | 2 | 对话流、卡片、车辆状态同页 | 同页可见、状态联动 | Codex final-core Chromium 回归通过；旧 S5 浏览器验收保留；`handover/final-core.md` | PASS-本地浏览器；最终 ZCode 待核验 |
| M4 实际执行联动 | 3 | 车控后读状态/撤销 | 状态版本递增、工具结果驱动 | Codex Chromium 回归 + M6 状态/撤销数据；`handover/final-core.md`、`.../m6_a1/` | PASS-本地/离线；最终 ZCode 待核验 |
| M4 格式化卡片 | 3 | 任意业务结果 | 结构化卡片，不直接显示原始 JSON | Codex final-core 浏览器回归；旧 S5 卡片/来源标签证据；`handover/final-core.md` | PASS-本地/旧证据；最终 ZCode 待核验 |
| M5 TTS 播报 | 3 | 真实可听播报/停止 | 可听、可停、来源分离 | Codex `voice.spec.ts` 本地浏览器验证模拟音源/停止/降级；S4 真实云 CosyVoice 人工试听证据；本轮未新增付费云语音 | PASS-本地/历史人工证据；真实云复测未在本轮 |
| M5 简短口语/无标记 | 3 | 播报扫描 | 简短口语，无 Markdown/JSON/代码 | Codex voice/长列表口语摘要测试通过；旧 S5 扫描未发现标记（范围差异保留）；`frontend/tests/v3/voice.spec.ts`、`handover/evidence/s5-speech-scan.txt` | PARTIAL（扫描范围历史差异）；本地浏览器通过 |
| M6 完整 messages/真实 token | 4 | 30 轮连续会话 | 每轮完整脱敏 messages、真实 usage 可查 | 30 轮真实执行：provider usage 20 轮、真实零调用 10 轮、unknown 0；`messages_evidence_rounds=20`；`.../m6_a1/metrics-m6_a1.json` | PASS-实测（旧产品边界数据见注） |
| M6 十轮记忆/第10轮 input≤T0 | 5 | 30 轮+10 记忆探针 | 第10轮≤T0（官方未知）；探针≥80% | 第10轮 **1647**；T0 未公布不能判定；记忆 **10/10**；`.../m6_a1/metrics-m6_a1.json` | UNKNOWN-阈值 + 记忆 PASS |
| M6 versions 来源/贡献 | 3 | 检查源码/文档 | 真实 AI/人工来源、改动原因、放弃方案 | `versions.md` 记录 S2–S6、双模式、三 Harness 贡献和人工边界；未声称逐文件人工审核；`versions.md` | PASS-DOC（人工逐文件审核未声称） |

## 2. A1–A5（40 分结构）

| 评分项/子项 | 分值 | 测试输入 | 预期 | 实际结果（本轮最终证据） | 状态 |
| --- | ---: | --- | --- | --- | --- |
| A1 前5预热、第6轮 input≤T | 3 | 30 轮连续会话 | 第6轮起任一轮≤T（官方未知） | 第6轮 input=857；第10/15/29/30=**1647/1962/1289/0**；T 未公布，不能判定；`.../m6_a1/metrics-m6_a1.json` | UNKNOWN-阈值 |
| A1 第15/30轮差≤15% | 3 | 15/30 窗口 | 官方统计口径未知；只报内部绝对差 | 内部 14–16 / 28–30 = **1803.00 / 946.67**，绝对差 **-856.33**，比例 **-47.49%**；15→30 点差 **-1962**（第30轮真实零调用）；**不称必达 15%** | UNKNOWN-阈值；内部数据保留 |
| A1 30轮后10记忆≥80% | 2 | 10 条记忆探针 | ≥8/10 | **10/10（100%）**；`.../m6_a1/metrics-m6_a1.json` | PASS-实测 |
| A2 50条工具选择≥90% | 4 | 50 条十域/跨域/干扰 | 有序工具正确率≥90% | **50/50=100%**；整任务 **50/50=100%**；跳过 0；**a2-13 已通过**（3 条距离 850/1600/3200m 升序）；`.../a2/metrics-a2.json`、`cases-a2.jsonl` | PASS-实测 |
| A2 页面/列表/座位数值由代码计算 | 2 | 列表/价格/距离/座位 | 模型只给意图/参数，数值代码计算 | A2 50/50 与业务测试/结构化结果；`.../a2/`、`tests/v3/test_backend_s3_*` | PASS-实测/离线 |
| A2 故障任务完成≥60% | 2 | 10 条故障 | 完成/重试/诚实告知；崩溃不得分 | 实际注入 **10/10**；如实告知 **10/10**；有独立步骤用例完成 **5/5**；数据集预期 **10/10**；`.../a2_fault/metrics-a2_fault.json` | PASS-实测（分列口径） |
| A3 平均响应≤1秒 | 3 | 12 条快路径 | 内部 TurnResult 均值≤1s | mean **0.373ms**、p50 **0.280ms**、p95 **0.861ms**、max **1.250ms**；不是浏览器端到端；`.../a3-rerun/metrics-a3.json` | PASS-内部实测；端到端待 ZCode |
| A3 真实 LLM 调用=0 | 3 | 12 条快路径 | 0 次外部模型调用、账本可查 | **12/12 零真实 LLM**；`.../a3-rerun/metrics-a3.json`、`ledger-a3-all10.jsonl` | PASS-实测 |
| A3 衔接≥8/10 | 2 | 10 条探针 | ≥8/10 | **10/10（100%）**；`.../a3-rerun/metrics-a3.json` | PASS-实测 |
| A4 3→10 域平均输入增幅≤50% 或≤T2 | 4 | 同组 10 条 base3/all10 | ≤50% 或绝对值≤T2（官方未知） | 配对 **10/10**；均值 **697.2 / 697.2**；增幅 **0.00%**；真实零调用 4 对；`.../a4/metrics-a4.json` | PASS-实测（仅本组） |
| A4 工具正确率不降 | 4 | 同上 | 10 域正确率不低于 base3 | **100% / 100%**；任务完成 **100% / 100%**；`.../a4/metrics-a4.json` | PASS-实测（仅本组） |
| A5 页面可见顺序/属性/选中/重排 ≥8/10 | 8 | 10 条真实浏览器指代 | 按实际 DOM 顺序/属性/选中；重排/失效安全 | Codex final-core：**10/10** 本地浏览器用例（8 定位+2 安全拒绝），组件套件 10/10 单列；`handover/final-core.md`、`frontend/tests/v3/final-delivery.spec.ts` | PARTIAL-本地/旧证据；最终 ZCode 全量待核验 |
| **M1–M6 合计** | **60** | — | — | 不自行给官方分数；有真实失败 m6-29、sem-04/06 | — |
| **A1–A5 合计** | **40** | — | — | 不自行给官方分数；A1 官方阈值未知、A5 待 ZCode | — |
| **总结构** | **100** | — | — | 只做内部证据映射，**不声称满分/官方通过** | — |

## 3. 本轮真实执行明细（与自动报告一致）

| 套件 | cases | passed | 实际关键值 | 证据 |
| --- | ---: | ---: | --- | --- |
| m6_a1 | 40 | **39** | 30轮；第10/15/29/30=1647/1962/1289/0；后25轮最大2219；provider usage20；memory 10/10；失败 m6-29 | `.../m6_a1/` |
| a2 | 50 | **50** | 工具50/50；任务50/50；a2-13 ok，3条850/1600/3200m | `.../a2/` |
| a2_fault | 10 | **10** | 注入10/10；告知10/10；独立5/5；预期10/10 | `.../a2_fault/` |
| a3 | 22 | **22** | 12/12零LLM；mean/p95/max=0.373/0.861/1.250ms；衔接10/10 | `.../a3-rerun/` |
| a4 | 10 | **10** | 配对10/10；697.2/697.2；0.00%；100%/100% | `.../a4/` |
| semantic | 6 | **4** | sem-04/06 失败保留 | `.../semantic-rerun/` |
| a5 | 10 | 未在本轮付费复测 | Codex 本地浏览器10/10；最终ZCode待核验 | `handover/final-core.md` |

## 4. 失败、未测与操作记录（不删除）

- **m6-29 真实失败**：查询含“记住我喜欢摇滚，然后播放音乐”，预期 `music_playback`，实际
  `music_search → music_playback`；`ok=false` 保留；未修改数据集/预期。
- **sem-04**：旧冻结期望要求 `volume_set`，最终产品按 D-014 安全策略澄清（`clarify`），失败保留并
  单列策略差异；**未改冻结预期**。
- **sem-06**：实际工具顺序 `weather_lookup → temperature_set` 正确，冻结期望“同一位置可选工具”
  编码导致形状失败，保留；未修改。
- **A3/semantic 首次 budget_stopped**：操作侧把 `--max-requests` 设为 60/80，低于累计账本请求数，
  触发 `request_limit_reached`，**0 次模型调用**；原目录 `a3/`、`semantic/` 保留；正式结果使用
  `a3-rerun/`、`semantic-rerun/`。不是产品失败，不删除。
- **未测**：官方 T0/T/T2/题库/统计窗口；A1 官方 15/30 阈值；A3 浏览器端到端；A5 最终 ZCode
  全量实机；真实高德/百炼本轮未调用；Windows 最终实机/视频/ZIP 由 ZCode/负责人完成。

## 5. 预算

- 硬上限 **0.34 CNY**；最终估算 **0.31224078 CNY**；93 请求/93 调用；unknown usage **0**；
  input **124,525** / output **4,031** tokens；cache hit/miss **98,301 / 26,224**。
- 复测前余额 **21.72 CNY**，复测后 **21.38 CNY**（两位小数）；仍高于保留 2 CNY；未充值。
- 全部付费调用显式 `--allow-paid-calls --budget-cny 0.34 --budget-ledger ... --max-requests ...`，
  逐套件串行、同一账本、新目录；实际账单以供应商控制台为准。
- 共享本轮新增 0.4 CNY 上限下，DSH 估算 0.31224078，剩余约 0.08776；ZCode 必要真实服务验收
  需在总控确认后另行安排。

## 6. 总控最终归档增补（不替换 DSH 历史测试记录）

- A5：CI 47654682061（Linux Chromium + 真实 FastAPI runtime + contest Mock）实际日志10/10，8项定位、2项安全拒绝；完整 Windows 十条回归未执行。ZCode Windows live 真实 POI 补验为序号命中与缺距离澄清，不能等同十条实机通过。
- A3：Windows 浏览器六轮 115/127/132/133/140/157 ms，mean=134 ms，标准 median=132.5 ms（取整133），max=157 ms；非后端内部时延，非官方全量评测。
- F1–F10：脱敏摘录支持离线语义核验，F3=clarify、F5=partial、F10 无工具写入（初始温度已为26°C）；费用摘录与会话总计不一致，完整账本未入库，不判定已对账。ASR 本轮未重测。见 `handover/v3-final-evidence-review.md`。
- m6-29、sem-04、sem-06 继续保留；历史报告引用的其他失败与最终 DSH rerun 区分。官方未知项保持未知。
