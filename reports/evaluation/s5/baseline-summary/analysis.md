# S5 baseline 分析（内部证据，非官方评分）

> 数据来源：`reports/evaluation/s5/baseline/`（冻结数据集 + 真实 DeepSeek Flash，contest + Mock 业务）。
> 原始 `cases-*.jsonl`、`ledger-*.jsonl`、`budget-*.json`、预算账本均未改写；本文件与
> `baseline-summary/report.*` 是派生分析。官方 T0/T/T2、正式题库与统计窗口全部未知，保持 null。

## 1. 总览

| 项目 | 结果 |
| --- | --- |
| 产品 SHA / 冻结基线 | `ef8c904886d14da7c9b4e3e60cff84986a8bd84e` |
| 模式 / 模型 | contest / `deepseek-flash`，thinking disabled，contest 超时 8s |
| 业务数据 | Mock/自造 fixture（正式自测要求），无真实地图/语音付费调用 |
| 实际模型调用 / 估算费用 | baseline 104 次 + 预检 2 次 = 106 次；DSH 估算 ≈ 0.3393 元（预检 0.0027 + baseline 0.3366） |
| unknown usage 请求 | 0（所有请求均返回 usage；不存在把缺失 usage 当 0 的情况） |
| Token 合计 | baseline input 134,863 / output 4,189；预检 input 1,042 / output 46；合计 106 次 input 135,905 / output 4,235 |
| 缓存 | baseline cache hit/miss 32,000 / 102,863；预检 512 / 530；按供应商返回记录，未从 input 扣减 |
| 统计核查 | `statistical-audit.md` 离线核对 41/41 项通过（case ID、调用量、Token、余额观察） |

## 2. 主指标（内部口径）

- **M6/A1**：30 轮（5 warmup + 25 test）+ 10 记忆探针，按原始轮号记录。
  - 第 10/15/30 轮实际 input tokens：**1543 / 1675 / 0**。第 30 轮是真实快路径
    （`temperature_set`，"把主驾温度调到27度"），确实 0 模型调用，不是未知被记 0。
  - 第 15→30 点差 **-1675**、比率 -100%：这是真实零调用轮导致的数字，不能解读为上下文变短；
    必须结合窗口统计。
  - 14–16 轮窗口均值 **1586.33**，28–30 轮窗口均值 **1991.67**，内部窗口差异 **+25.55%**
    （公式见 metrics `internal_observations`）；分母为窗口内所有轮次（含真实零调用轮），
    已知轮分母分别为 3/3。
  - **异常点**：第 29 轮 input 4521 tokens，是后 25 轮最大值，也是 M6 的主要优化线索。
    账本证据：该轮 `recent_turns=3 / recalled_turns=0 / tools=26 / tools_schema_chars=15070`，
    即查询“记住我喜欢听爵士乐，然后播放音乐”触发了**全目录 schema**（26 个工具）而不是
    音乐域子集，形成 token 峰值。该轮同时模型多调用了一次 `music_search`（见 §4）。
  - 10 条记忆探针：9/10 通过；失败 `m6-34`（"再查一下那里的天气"，模型在两个历史城市间
    澄清，未直接答 26°C）。
  - 官方 T0/T/T2 未公布：不判断“达标/不达标”，只给真实数值与透明公式。
- **A2**：50 条有序工具选择 / 整任务完成**分开统计**：
  - 有序工具选择 **47/50 = 94.00%**（逐位匹配；位置级匹配率 94.92%）。
  - 整任务完成 **46/50 = 92.00%**（工具 + 状态 + 车辆状态 + 回复约束全部满足）。
  - 跳过 0；分母 50；失败 4 条见 §4。
- **A2 故障注入**：10 条。
  - 故障**实际注入确认** 9/10（`a2f-04` 因模型选了 `cinema_movies`，注入目标
    `cinema_showtimes` 未被调用）。
  - **独立操作完成率**：有独立步骤的 5 条用例中 5/5 = 100%（5/5 独立步骤完成）；
    如实告知失败 9/10；数据集预期通过 9/10。
  - 注意：这些是互相独立的指标；“如实告知”不等于“完整任务成功”，故障场景完整任务成功率
    未定义（原任务被注入故障破坏），报告不伪造为成功。
- **A3**：12 条快路径 + 10 条衔接探针。
  - 快路径零真实 LLM 率 **100%**；时延 mean/p50/p95/max = **0.62 / 0.37 / 1.70 / 2.04 ms**。
  - 衔接探针 **9/10 = 90%**；失败 `a3-22`（"我刚才查的是哪个城市的天气"：回复内容正确
    含杭州 21°C，但状态被判定为 clarify，不是 success）。失败未排除，计入分母。
- **A4**：同 10 条指令、各自 reset 的相同初始状态，base3 vs all10 各 10 条。
  - 配对 10/10，usage 全部已知，unknown 0；4 条快路径零调用在两边一致。
  - 配对 input tokens 均值 base3 = all10 = **638.2**，**真实 Token 增幅 0.00%**；
    单看有模型调用的 6 条：均值均 1063.67。
  - 工具选择正确率 base3/all10 均 **100%**；整任务完成率均 **100%**；增幅 0。
  - 解释：这组指令在两条目录下被动态路由到相同的域/schema 子集，故 token 相同；
    这是内部 A4 对照结论，不代表任意指令下 all10 都不增 token（第 29 轮反例触发了全目录）。
- **A5**：scripted 组件 10/10，仅辅助证据；真实浏览器端到端归 ZCode。
- **M1/M2 补充探针（semantic，6 条）**：整任务通过 3/6（50%），工具选择 4/6（66.67%）。
  这是内部补充用例，不是官方题库；失败点为隐式表达与缺省地点，见 §4。

## 3. M1–M3 证据索引

按 `evaluation_adapter/datasets/evidence_index.json` 把冻结用例映射到 M1/M2/M3 facet，
实际通过情况（`baseline-summary/report.md` 有逐条 evidence）：

| facet | passed | failed | not_run |
| --- | ---: | ---: | ---: |
| M1_semantic_understanding | 5 | 1 | 0 |
| M1_implicit_expression | 5 | 2 | 0 |
| M1_safety_boundary | 2 | 0 | 0 |
| M2_cross_domain_condition | 13 | 1 | 0 |
| M3_history_speaker_memory | 11 | 2 | 0 |
| M6_context_trimming | 4 | 0 | 0 |
| A2_tool_selection | 3 | 1 | 0 |
| A3_fast_path | 4 | 1 | 0 |
| A4_catalog_ablation | 3 | 0 | 0 |

索引只是覆盖映射；通过/失败以真实运行为准，未运行项标 not_run，不使用索引冒充成绩。

## 4. 真实失败与待优化（全部保留，未删除、未特判）

| case | 现象（脱敏） | 归类 |
| --- | --- | --- |
| `m6-29` | "记住我喜欢听爵士乐，然后播放音乐"：多出 `music_search`；input 4521 tokens，全目录 26 tools schema 15070 chars | 核心路由/按需 schema 候选（M6 峰值） |
| `m6-34` | "再查一下那里的天气"：clarity 澄清杭州/广州，未答 26°C | 核心记忆/指代策略候选（M3） |
| `a2-11` | "导航去外滩"：先 `navigation_poi` 再 `navigation_route` | 模型额外步骤（有序选择失败，任务本身成功） |
| `a2-13` | "人民广场附近按距离排序的加油站"：工具选对，Mock 无结构化结果（baseline 真实失败，保留） | D-013 已离线修复通用地标→城市解析；待集成后复测 |
| `a2-21` / `a2-22` | "最近有什么电影" / "北京的电影场次"：选 `cinema_movies` 而非 `cinema_showtimes` | 核心工具语义/描述歧义候选 |
| `a2f-04` | 同一歧义导致 `cinema_showtimes` 故障未实际注入 | 同上（故障证据） |
| `a3-22` | "我刚才查的是哪个城市的天气"：回复正确（杭州 21°C）但状态 clarify | 核心回复状态/澄清分类候选 |
| `sem-03` | "嗓子有点干"：反问选餐饮/水/加湿，未直接找附近餐饮 | 核心隐式表达 prompt 候选（M1） |
| `sem-04` | "太吵了"：反问来源/音量，未调低音量 | 核心隐式表达 prompt 候选（M1） |
| `sem-06` | "外面在下雨吗？如果下雨就把温度调高一点"：天气无城市导致前置失败 | 核心缺省地点/澄清候选（M1/M2） |

候选核心问题的失败 case ID、脱敏请求/回复与最小复现整理在
`reports/evaluation/s5/core-issue-candidates.md`，交负责人转 Codex；本分支**未修改核心**。

## 5. 环境/执行观察

- 真实模型请求延迟：A2 慢路径约 5–6s（8s contest 上限内），未观察到 `model_timeout`；
  a2_fault 的 `model_timeout/model_error` 是**注入故障**，不是真实环境超时（报告已从真实
  环境候选中排除注入故障）。
- 共享账户余额：10:15 观测 11.79 → 10:24 9.65（DSH 此前未付费，共享切片其他活动；需总控核对）
  → 10:25 预检后 9.63 → 10:35 baseline 后 9.31 → 10:52（DSH 已停止付费）8.75（其他授权切片活动）。
  DSH 采用余额感知的 5 CNY 硬上限；合计估算 **0.3393 元**（预检 0.0027 + baseline 0.3366）。
  **余额比较说明**：baseline 前后余额观察差为 0.32 元，低于 DSH 估算 0.3366 元；余额变化包含
  共享账户其他切片与计费时点差异，不能作为账单核验，真实账单以供应商控制台为准。
- 未发生自动充值、未换模型；balance 核对只读、不计模型 token。
- A4 两个 token 口径：有模型调用的 6 条样本均值 1063.67（两目录相同）；配对（含 4 条真实零调用）
  均值 638.2，配对增幅 0.00%——两者不可混写。

## 6. 复测约定

- baseline 目录 `reports/evaluation/s5/baseline/` 只读保留；后续复测写入独立目录
  `reports/evaluation/s5/retest-<date>/`，用同一冻结数据集、独立预算账本，并记录产品 SHA 差异，
  禁止覆盖 baseline 失败证据。本轮 DSH **未重跑真实评测**（遵循“不在旧分支发起新的真实付费复测”），
  待总控完成三方集成、给定最终合成 SHA 后再启动。
- 最终复测方案（M6 完整 30 轮+10 探针，不孤立重放第 29 轮；A2 受修复影响的工具选择/故障注入；
  A3 完整快路径+衔接；A4 同组配对；semantic 保留旧失败用例）见 `handover/s5-evaluation.md`
  的“最终集成后量化复测方案”。

## 7. S5 后端专项补充修复（D-013 ~ D-015，离线，未产生真实调用）

本轮仅在 DSH 授权的 Mock 业务范围内做最小修复；baseline 原始证据保持不变，新增离线测试
`tests/v3/test_backend_s5_mock_business.py`（16 项）并全量测试通过。

- **D-013 通用地标/城市解析**：`drivemind/services/fixtures.py` 新增单一解析器
  `resolve_query_city()` + `data/landmarks.json`（58 个通用地标，覆盖 14 城）；燃油/餐饮/
  充电 Mock 分支在地标 `near`/`keywords` 缺失城市时解析到城市并返回结构化结果，未知显式城市
  不静默兜底，未知地标不猜城市。实现为通用规则，无评测句特判（有反硬编码测试）。
- **D-014 contest 模拟当前位置与业务数据覆盖**：Mock 当前位置单一来源
  `fixtures.CURRENT_CITY / mock_current_city()`（与 Codex 共享策略的接口约定）；`附近/当前/
  本地/current` 等通用表达在 **仅 Mock/contest 分支**解析为模拟当前位置并在结果文本显式标注
  “模拟当前位置/模拟地标”，live 真实路径不调用该解析器（有 live 参数不变的回归测试）。
  自造数据扩到 14 个 `cities.json` 城市：`dining.json`（33 行）、`fuel.json`（28 行）、
  新增 `weather.json`（14 城）；原有 6 城数值保持不变。
- **D-015 电影工具描述归属**：只改 `drivemind/services/cinema.py` 中的
  `cinema_movies`/`cinema_showtimes` 描述（同一文件），明确“影片目录 vs 影院场次/排片”；
  `drivemind/services/model.py` 的系统 prompt 仍由 Codex 单文件拥有，本轮未改。建议 Codex 在
  集成评审确认该单文件归属；若 Codex 更倾向在 prompt 层修正，DSH 可回退描述改动、不产生冲突。
- 期间未调用真实 API、未改 main、未合并 PR、未进入 S6；预算消耗仍为 baseline 的估算 0.3393 元。
