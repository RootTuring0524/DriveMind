# DriveMind V3 最终整改真实量化复测报告（final-correction-retest）

- 分支：`test/v3-final-correction-retest`
- 最终候选 SHA：`b2235cd77df5396e3c71c4e41e2244eda6ee1ebb`
- CI：47648616642（前置集成）、47648688529（最终候选）均成功
- 模式/模型：`contest` / `deepseek-flash` / thinking disabled / timeout 8s / 十域 `all10`
- 业务数据：项目自造 Mock；车辆、音乐、票务为模拟；本轮没有真实高德/百炼调用
- 性质：**内部自测，不是组委会官方评分**；官方 T0/T/T2、题库和统计窗口未公布，保持 `null`

## 1. 预算与执行

- 开始余额（只读）：**21.72 CNY**；结束后余额：**21.38 CNY**（供应商余额接口，两位小数）
- DSH 预算硬上限：**0.34 CNY**；最终预算账本估算：**0.31224078 CNY**
- 请求/调用：**93 / 93**；unknown usage：**0**；input **124,525** tokens、output **4,031** tokens；
  cache hit/miss **98,301 / 26,224**
- 共享本轮新增费用上限 0.4 CNY，DSH 使用估算 0.31224078 CNY，剩余约 0.08776 CNY；
  余额仍远高于保留的 2 CNY；未充值。
- 付费调用均带 `--allow-paid-calls`、`--budget-cny 0.34`、同一 `--budget-ledger`、
  合理 `--max-requests`，逐套件串行执行；新目录 `retest-20261206/`，未覆盖旧证据。
- 实际账单以供应商控制台为准；`spent_cny` 是评测侧按请求预留与 usage 结算的保守估算，
  与余额两位小数变化 0.34 不完全相等（四舍五入/计费时点差异），不把它冒充发票。

## 2. 结果总表

| 套件 | 真实执行结果 | 关键实际值 | 状态 |
| --- | --- | --- | --- |
| m6_a1 | 40 cases, **39 passed** | 30 轮完整；第10/15/29/30轮 input=**1647/1962/1289/0**；后25轮最大=**2219**；provider usage 轮次 20；unknown=0；记忆探针 **10/10**；失败 **m6-29** | 部分通过，失败保留 |
| a2 | 50 cases, **50 passed** | 有序工具 **50/50=100%**；整任务 **50/50=100%**；跳过 0；LLM 45；**a2-13 通过** | 通过 |
| a2_fault | 10 cases, **10 passed** | 实际注入 **10/10**；如实告知 **10/10**；有独立步骤用例完成 **5/5**；数据集预期通过 **10/10** | 通过（分列口径） |
| a3 | 22 cases, **22 passed** | 12 条快路径 **12/12 零真实 LLM**；内部时延 mean/p50/p95/max = **0.373/0.280/0.861/1.250 ms**；衔接 **10/10** | 通过（内部时延） |
| a4 | 10 cases, **10 passed** | base3/all10 配对 10/10；配对均值 **697.2/697.2**；input 增幅 **0.00%**；工具/任务正确率 **100%/100%** | 通过（仅本组） |
| semantic | 6 cases, **4 passed** | 工具/任务正确率 **4/6=66.67%**；失败 sem-04、sem-06 | 失败保留，不删除 |
| a5 | not run in this paid retest | Codex final-core 已记录 10/10 本地真实浏览器 A5 用例；最终 ZCode 实机待核验 | 待 ZCode |

## 3. M6/A1 重点

### 3.1 Token 曲线与输入稳定

完整 30 轮（1–5 预热、6–30 测试）真实连续会话，未孤立重放第 29 轮。第 10/15/29/30 轮
实际 input 为 **1647 / 1962 / 1289 / 0**；后 25 轮已知最大 **2219**；10 个真实零调用轮；
provider usage 轮次 20，unknown usage 轮次 0；记忆探针 **10/10**。

- 15→30 点差：`0 - 1962 = -1962`（第30轮真实零调用，不把零调用当缺失）；
- 内部 14–16 / 28–30 窗口：`1803.00 / 946.67`，绝对差 **-856.33**，比例 **-47.49%**；
  这是内部窗口观察值，不是官方 15/30 阈值判定；**不称已达标**；
- 与旧 S5 复测（产品 9521a69）对照，checkpoint 数值一致（1647/1962/1289/0），
  说明本次最终版本的输入量在这些点上保持稳定；但仍不能外推官方 T0/T。

### 3.2 保留失败 m6-29

- 查询：记住我喜欢摇滚，然后播放音乐
- 预期：`music_playback`
- 实际：`music_search → music_playback`（多了一次检索）
- 结果：`ok=false`，`status=success`，其它工具执行正确；按原预期保留失败，未修改数据集或预期。

## 4. A2 / 故障 / A3 / A4

### 4.1 a2-13 修复复核（重点）

- 输入：`帮我找一下人民广场附近按距离排序的加油站`（实际 `energy_fuel_search`，`city=上海, near=人民广场, sort_by=distance`）
- 实际：`status=success`、`ok=true`、`view_items=3`；三处模拟加油站距离 **850 / 1600 / 3200m** 升序；
  reply 明确“模拟地标：人民广场（上海）”，不再 `no structured items`。
- 结论：此前 a2-13 的结构化结果失败在本合成版本的真实 A2 中已修复；仍为 Mock 业务数据，
  不冒充真实高德站点。

### 4.2 A2 故障

10/10 实际注入确认、10/10 如实告知失败、有独立步骤的用例 5/5 完成；数据集预期通过 10/10。
报告把“实际注入 / 如实告知 / 独立步骤完成 / 数据集预期”分列，**不把如实告知等同完整任务成功**。

### 4.3 A3

12 条快路径全部真实零 LLM，内部 `TurnResult.latency_ms` mean/p50/p95/max =
**0.373 / 0.280 / 0.861 / 1.250 ms**；10 条衔接探针 **10/10**。这是内部时延，不是浏览器端到端响应；
A3 第一次尝试因 **操作侧累计请求上限参数设置错误**（`--max-requests 60` 小于账本累计 79）触发
`request_limit_reached`，未产生模型调用；原目录 `a3/` 保留，正式结果为 `a3-rerun/`。不删除失败目录。

### 4.4 A4

同组 10 条、相同初始状态；base3/all10 各 10 条；配对 10/10；真实 input 均值 697.2/697.2；
配对增幅 0.00%；工具/任务正确率 100%/100%。仅代表这 10 条，不外推全量；T2 未知。

## 5. M1–M5 与 A5

- **M1/M2**：本次真实 semantic 6 条为 4/6，sem-04（按 D-014 安全策略澄清，旧预期要求音量）、
  sem-06（实际工具顺序正确，冻结期望编码差异）失败保留；A2 50/50 说明工具选择/整任务稳定，
  但不等同 M1 全部语义项通过。旧浏览器 M1/M2 实测证据保留。
- **M3**：A3 衔接 10/10；M6 记忆探针 10/10；旧浏览器轮次级召回证据保留。
- **M4/M5**：Codex final-core 的 Chromium 回归通过（含浏览器+真实 FastAPI+contest Mock 的
  A5 10/10 与 voice/卡片/状态测试）；本轮没有新增真实云语音调用；最终 ZCode 实机待核验；
  M5 真实云 TTS 历史 S4 人工试听证据保留，不重复收费。
- **A5**：Codex 证据 `handover/final-core.md`、`frontend/tests/v3/final-delivery.spec.ts`：
  10/10 本地真实浏览器用例（8 项定位+2 项安全拒绝），组件套件 10/10 单列；
  最终 ZCode 实机仍是待测项，不把本地浏览器用例冒充最终全量浏览器验收。

## 6. 通过 / 失败 / 未测（如实）

**通过（内部实测）**：A2 50/50、A2 故障 10/10（分列）、A3 12/12+10/10、A4 10/10、
M6/A1 记忆 10/10、a2-13 修复、M3 内部衔接、M4/M5 Codex 本地浏览器回归。

**保留失败**：m6-29（多一次 music_search）；sem-04（旧策略差异）；sem-06（冻结期望形状差异）。

**未测/不能判定**：官方 T0/T/T2/题库/统计窗口；A1 官方 15/30 阈值；A3 浏览器端到端时延；
A5 最终 ZCode 全量实机；真实高德/百炼联调（本轮无付费调用）；Windows 最终实机与视频/ ZIP
由 ZCode/负责人完成。

## 7. 证据路径

- 汇总：`reports/evaluation/final-correction/retest-20261206/summary/`（`report.md`、`report.json`、
  `chart-data.json`、`token-curve.png`、`a3-latency.png`、`a4-tokens.png`）
- 各套件原始：`retest-20261206/{m6_a1,a2,a2_fault,a3-rerun,a4,semantic-rerun}/`
  （`cases-*.jsonl`、`metrics-*.json`、`run-*.json`、`ledger-*.jsonl`、`report.*`）
- 预算/余额：`retest-20261206/budget-ledger.json`、`balance-20261206T123012Z.json`、
  `balance-20261206T124534Z.json`、`balance-before/after.txt`
- 失败/停止尝试保留：`retest-20261206/a3/`、`semantic/`（操作侧 request-limit 停止，无模型调用；
  成功结果在对应 rerun 目录）
- 矩阵：`evaluation_adapter/ACCEPTANCE_MATRIX.md`

## 8. 结论

最终候选 `b2235cd` 在真实 contest + deepseek-flash 下完成 M6/A1、A2、A2 故障、A3、A4
（以及 M1/M2 semantic 补充）的付费复测；a2-13 已修复为 3 条按距离排序的 Mock 站点；
A2/A2f/A3/A4 的内部量化通过，M6/A1 保留 1 条真实失败。DSH 使用估算 **0.31224078 CNY**
（上限 0.34），余额 21.38 CNY，未充值；未改产品/main/合并/PDF。官方阈值未知，**不声称满分**。

> 总控归档勘误：仅更正轮次标注，不改变原始数据。后续 Windows 与 CI 证据及费用差异见 `handover/v3-final-evidence-review.md`；本报告保留 DSH 测试时点的未测状态。
