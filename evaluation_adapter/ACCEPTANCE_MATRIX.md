# DriveMind V3 最终交付验收矩阵（M1–M6 / A1–A5，100 分结构）

> 本矩阵是**内部证据映射**，不是组委会官方评分。官方 T0/T/T2、正式题库、统计窗口和故障计分
> 细则未公布，相关阈值保持 `null`；不把内部自测写成官方得分，也不声称满分。
>
> 数据版本：S5 真实量化产品 `9521a69`（证据 `02e644`）的旧量化结果保留；HD 候选 `5fa224b`
> 与最终集成交付 `5ba0d6e` 未重新付费量化。B 组本轮只做离线修复/测试与评测适配审计，
> 真实复测必须等总控集成通过后按预算另行执行（见 `FINAL_CORRECTION_TASKS.md`）。
>
> 状态：`PASS-旧证据`=旧冻结证据支持；`FIXED-离线`=本轮离线修复已通过；`PARTIAL`=部分证据；
> `UNTESTED-待集成`=需最终版本真实模型/浏览器复测；`UNKNOWN-官方`=官方阈值未知，不能判定达标。

## 0. 证据根目录

- S5 baseline：`reports/evaluation/s5/baseline/`、`reports/evaluation/s5/baseline-summary/`
- S5 retest：`reports/evaluation/s5/retest-20261206/`
- S4 真实语音探测：`reports/evaluation/s4-backend/`、`handover/s4-backend.md`
- 浏览器/M1–M5 旧证据：`handover/s5-acceptance.md`、`handover/s5-a5-evidence.md`、
  `handover/evidence/s5-speech-scan.txt`
- 本轮离线测试：`reports/evaluation/final-correction/offline/pytest-full.log`、
  `reports/evaluation/final-correction/offline/adapter-run.log`、`adapter-answers.jsonl`、
  `adapter-summary.json`、`adapter-audit.json`、`adapter-audit.txt`
- 冻结用例/散列：`evaluation_adapter/datasets/FROZEN.json`（未改冻结预期）
- 本轮新增代码测试：`tests/v3/test_backend_final_correction.py`

## 1. M1–M6（60 分）

| 评分项/子项 | 分值 | 测试输入 | 预期 | 实际结果与证据 | 状态 |
| --- | ---: | --- | --- | --- | --- |
| M1 自然语言理解：同义/变体 | 4 | 「请把车内的空调温度调整到24度」 | 识别温度与 24，走真实工具而非固定句 | 旧浏览器证据：24°C；S5 semantic 通过；`handover/s5-acceptance.md`、`reports/evaluation/s5/retest-20261206/summary/report.md` | PASS-旧证据；最终版本待集成 |
| M1 三域：车控/天气/音乐 | 4 | 空调 24°C、查上海天气、播放音乐 | 三域工具真实执行并返回来源 | 旧浏览器验收覆盖三域；语义补充 4/6，sem-04/06 失败保留；`handover/s5-acceptance.md`、`.../summary/analysis.md` | PARTIAL（旧证据，失败保留） |
| M1 隐式：冷/闷/嗓子干 | 4 | 「我有点冷」「车里有点闷」「嗓子干想喝东西」 | 冷→升温 24；闷→通风；口渴→餐饮 Mock/澄清 | 旧浏览器均通过（口渴先澄清城市并如实空结果）；隐式 facet 6/1（sem-04 新策略差异）；`handover/s5-acceptance.md`、`.../summary/analysis.md` | PASS-旧证据（已知策略差异） |
| M2 多步工具 ≥2 | 5 | 空调→音量→音乐三步 | 按序真实调用并综合回复 | 旧浏览器三步通过；S5 A2 整任务 49/50（工具 50/50）；`handover/s5-acceptance.md`、`.../a2/metrics-a2.json` | PASS-旧证据；最终版本待集成 |
| M2 跨域顺序/条件 | 7 | 「查上海天气，如果下雨就播放音乐」等 | 条件分支正确、独立步骤失败隔离 | 旧浏览器条件/三步通过；A2 故障 10/10 实际注入、10/10 诚实告知、独立 5/5；`handover/s5-acceptance.md`、`.../a2_fault/metrics-a2_fault.json` | PASS-旧证据；最终版本待集成 |
| M3 省略/指代 | 5 | 「再高两度」「音量再高一点」「第二个/这个」 | 基于权威值/可见项解析，不猜固定值 | 旧浏览器 25→27、50→60、A5 指代摘要 10/10；`handover/s5-acceptance.md`、`handover/s5-a5-evidence.md` | PASS-旧证据；最终版本浏览器待测 |
| M3 十轮有效记忆 | 5 | 13 轮后问「之前调到的音量/温度」 | 轮次级精确、说话人归属 | 旧浏览器答「第9轮50→60」「第8轮25→27」；`handover/s5-acceptance.md` | PASS-旧证据；最终版本待集成 |
| M4 同页三元素 | 2 | 对话流、卡片、车辆状态同页 | 同页可见、状态联动 | 旧浏览器验收通过；`handover/s5-acceptance.md` | PASS-旧证据 |
| M4 实际执行联动 | 3 | 车控后读状态/撤销 | 状态版本递增、真实工具结果驱动 | 旧浏览器与核心单测通过；`handover/s5-acceptance.md`、`tests/v3/test_backend_s3_*` | PASS-旧证据；最终版本待集成 |
| M4 格式化卡片 | 3 | 任意业务结果 | 卡片由结构化字段生成，不直接显示原始 JSON | 旧浏览器卡片/来源标签通过；`handover/s5-acceptance.md` | PASS-旧证据 |
| M5 TTS 播报 | 3 | 真实可听播报/停止 | 可听、可停；真实云语音与模拟业务分离 | S4 负责人亲耳试听云 CosyVoice；S5 浏览器 TTS 试听；`handover/s4-windows.md`、`handover/s5-acceptance.md` | PASS-人工旧证据；本轮不重复收费 |
| M5 简短口语/无标记 | 3 | 播报全量扫描 | 简短口语，无 Markdown/JSON/代码符号 | 扫描未发现 Markdown/JSON/代码符号；扫描范围/数量在报告中存在差异，未把 32 当作完整总数；`handover/evidence/s5-speech-scan.txt` | PARTIAL（扫描范围差异，不称全量） |
| M6 完整 messages/真实 token | 4 | 30 轮连续会话 | 每轮完整脱敏 messages、真实 usage 可查 | 30 轮证据：`provider_usage_rounds=20`、真实零调用 10、unknown=0；第10/15/29/30=1647/1962/1289/0；`.../m6_a1/metrics-m6_a1.json` | PASS-旧证据（旧产品） |
| M6 十轮记忆前提 / 第10轮 input≤T0 | 5 | 30 轮 + 10 记忆探针 | 第10轮≤T0（官方未知）；10 探针≥80% | 第10轮 input=1647；T0 未公布，不能判定；记忆探针 10/10；`.../m6_a1/metrics-m6_a1.json` | UNKNOWN-官方阈值 + 记忆内部通过 |
| M6 versions 来源/贡献 | 3 | 检查源码/文档 | 记录真实 AI/人工来源、改动原因、放弃方案 | `versions.md` 已记录 S2–S6 三 Harness 来源、双模式来源和人工边界；未声称逐文件人工审核；`versions.md` | PASS-DOC（人工逐文件审核未声称） |

## 2. A1–A5（40 分）

| 评分项/子项 | 分值 | 测试输入 | 预期 | 实际结果与证据 | 状态 |
| --- | ---: | --- | --- | --- | --- |
| A1 前5预热、第6轮 input≤T | 3 | 30 轮连续会话 | 第6轮起任一轮≤T（官方未知） | 第6轮 input=857，第10/15/29/30=1647/1962/1289/0；T 未公布，不能判定；`.../m6_a1/metrics-m6_a1.json` | UNKNOWN-官方阈值 |
| A1 第15/30轮平均差≤15% | 3 | 15/30 窗口 | 官方统计口径未知；只报内部绝对差 | 内部 14–16 vs 28–30：1803.00→946.67，绝对差 **-856.33**，比例 -47.49%；15/30 点值 1962→0（真实零调用）；不称必达 15%；`.../m6_a1/metrics-m6_a1.json` | UNKNOWN-官方；内部数据保留 |
| A1 30轮后10记忆≥80% | 2 | 10 条记忆探针 | ≥8/10 | **10/10（100%）**；旧产品 9521a69；`.../m6_a1/metrics-m6_a1.json` | PASS-旧证据；最终版本待集成 |
| A2 50条工具选择≥90% | 4 | 50 条十域/跨域/干扰 | 有序工具正确率≥90% | **50/50=100%**；整任务 49/50=98%；跳过 0；`.../a2/metrics-a2.json` | PASS-旧证据；最终版本待集成 |
| A2 页面/列表/座位数值由代码计算 | 2 | 列表/价格/距离/座位 | 模型只给意图/参数，数值代码计算 | 旧 S3/S4 业务测试与 runtime 结构化结果；`tests/v3/test_backend_s3_nav_energy_parking.py`、`.../s4_domains.py` | PASS-旧证据/离线 |
| A2 故障任务完成≥60% | 2 | 10 条故障 | 完成/重试/诚实告知；崩溃不得分 | 实际注入 **10/10**、如实告知 **10/10**、独立步骤 **5/5**；`.../a2_fault/metrics-a2_fault.json` | PASS-旧证据；最终版本待集成 |
| A3 平均响应≤1秒 | 3 | 12 条快路径 | 内部 TurnResult 均值≤1s | **mean=0.301ms**、p95=0.691ms、max=0.783ms；`.../a3/metrics-a3.json` | PASS-内部口径；端到端待浏览器测 |
| A3 真实 LLM 调用=0 | 3 | 12 条快路径 | 0 次外部模型调用、账本可查 | **12/12 零真实 LLM**；账本 `.../a3/`；`.../metrics-a3.json` | PASS-旧证据 |
| A3 后续记忆衔接≥8/10 | 2 | 10 条衔接探针 | ≥8/10 | **10/10**；`.../a3/metrics-a3.json` | PASS-旧证据；最终版本待集成 |
| A4 3→10 域平均输入增幅≤50% 或≤T2 | 4 | 同组 10 条 base3/all10 | ≤50% 或绝对值≤T2（官方未知） | 同一组配对均值 **697.2 vs 697.2**，增幅 **0.00%**；`.../a4/metrics-a4.json` | PASS-旧证据；仅本组 10 条 |
| A4 工具正确率不降 | 4 | 同上 | 10 域正确率不低于 base3 | **100% vs 100%**；`.../a4/metrics-a4.json` | PASS-旧证据；仅本组 |
| A5 页面可见顺序/属性/选中/重排 ≥8/10 | 8 | 10 条真实浏览器指代 | 按实际 DOM 顺序/属性/选中解析；重排/失效引用安全 | 旧 ZCode 浏览器 **10/10**（含按前置条件重跑，摘要）；同视图重排/旧 revision 仅组件级；scripted 组件 10/10 仅辅助；`handover/s5-a5-evidence.md`、`.../a5/metrics-a5.json` | PARTIAL-旧浏览器摘要；最终完整 E2E 待 ZCode |
| **A1–A5 合计** | **40** | — | — | 不自行给官方分数；真实复测待总控集成后另起目录 | — |
| **M1–M6 合计** | **60** | — | — | 不自行给官方分数；量化仍是旧产品证据 | — |
| **总结构** | **100** | — | — | 本矩阵只做证据映射，**不声称满分/官方通过** | — |

## 3. B 组本轮修复/审计的离线证据（不计分，供集成后复测）

| 项目 | 输入/验证 | 实际结果 | 证据路径 | 状态 |
| --- | --- | --- | --- | --- |
| a2-13 修复：显式城市+地标 | `energy_fuel_search(city=上海,near=人民广场,sort_by=distance)` | 返回 `fuel-sh-01/02/03`，距离 850/1600/3200 递增，result.source=mock，含“模拟地标”；不再 `no structured items` | `tests/v3/test_backend_final_correction.py::test_a2_13_fuel_query_returns_sorted_shanghai_items_offline` | FIXED-离线；待集成后真实 A2 复测 |
| 城市/地标冲突 | `city=北京,near=人民广场` | 返回空 items，明确“冲突，请确认城市或地标”，不返回北京不相关地点 | 同上 `test_city_landmark_conflict_returns_no_irrelevant_fuel_rows`；`test_explicit_city_plus_conflicting_landmark_is_clarified_not_widened` | FIXED-离线 |
| 充电/餐饮同源解析 | 充电 city=上海 near=人民广场；餐饮 city=上海 keywords=人民广场 | 均返回对应 Mock 结构条目，不泄漏网络 | `...::test_charging_and_dining_use_same_general_city_landmark_resolution` | FIXED-离线 |
| 真实行程规划 | live 输入上海站→（南京路）→外滩 | 使用真实 AMap POI/真实驾车路线；到达/停留为代码估算；缺失停留点显式列出；无起点/无终点/服务不可用均明确失败 | `tests/v3/test_backend_final_correction.py::test_live_trip_*` | FIXED-离线（MockTransport）；真实 live 未调用 |
| 真实位置边界 | live 导航无 origin | 不再用城市中心冒充当前位置；返回 `origin_required`/明确要求提供出发地 | `test_live_route_without_origin_asks_for_origin_without_fake_position`、`test_live_trip_requires_explicit_origin_and_does_not_invent_position` | FIXED-离线 |
| 车辆手册模拟标识 | `manual_read` | 文本注明“自造模拟车辆手册资料，非厂商官方手册” | `drivemind/services/manual.py`、现有手册测试 | FIXED-离线 |
| 真实高德天气/POI/路线失败 | live 失败/无 key | 已有实现返回 labelled mock/degraded 或诚实空结果；条件执行器把 degraded 视为 `condition_unknown`，不以 Mock 天气触发条件 | `drivemind/services/amap.py::with_amap`、`drivemind/core/executor.py:40`、`tests/v3/test_backend_s3_nav_energy_parking.py`、`.../s4_domains.py` | AUDITED-离线；真实服务待集成后少量探针 |
| 百炼 ASR/TTS | 协议/降级/错误/权限测试 | 现有 32 项语音测试通过；S4 有真实云语音人工试听证据；本轮**未新增真实调用** | `tests/v3/test_backend_s4_speech.py`、`handover/s4-backend.md`、`reports/evaluation/s4-backend/` | AUDITED；真实复测待集成/授权 |
| 评测适配层 query→reply/有序调用/Token/LLM/三类故障 | `drivemind.evaluate` dev JSONL 7 行（3 个故障） | 6 轮实际执行：`success=3, failed=3, fast=2, slow=4`；`llm_calls=0`（dev 本地规划）；`input_tokens=null`（无供应商 usage）；`injected_fault_rows=3, injected_turns=3`；answers 含 reply/actual_calls/usage/outcomes | `reports/evaluation/final-correction/offline/adapter-answers.jsonl`、`adapter-summary.json`、`adapter-audit.json`、`adapter-run.log`；`tests/v3/test_backend_s3_evaluate.py` | PASS-离线 |
| 内部套件 CLI 离线状态语义 | `evaluation_adapter --suite a2_fault --mode dev` | `[blocked]`：cases=10、passed=6、rate=None、planner=mock；如实标 blocked，不把替身当真实量化 | `reports/evaluation/final-correction/offline/a2-fault-dev.log`、`a2-fault-dev/report.md` | BLOCKED-符合预期 |
| 评测 README 最短命令/预算 | 文档复核 | 已补 JSONL query→reply、Python、套件命令；付费命令必须 `--allow-paid-calls + --budget-cny + --budget-ledger`，删除无预算示例；真实调用逐套件 | `evaluation_adapter/README.md` | DONE |
| 冻结用例/失败记录 | 只读审计 | `FROZEN.json` 未改；sem-04/06、a2-13 旧失败记录保留；本轮只新增非冻结离线测试 | `evaluation_adapter/datasets/FROZEN.json`、`reports/evaluation/s5/` | PASS-只读 |

## 4. 未测项与限制（如实列出）

1. **真实量化复测未执行**：本轮按任务书先离线修复、提交 PR；等待总控集成 CI 通过后才可按预算做完整/部分真实复测。现有 A1–A4 数值来自 S5 产品 `9521a69`，不是最终版本重测。
2. **真实高德/百炼本轮未新增调用**：真实服务成功/失败边界由现有 S4 证据和离线 MockTransport 验证；集成后只按负责人预算做必要真实探针。
3. **A5 最终浏览器端到端未测**：旧 ZCode 浏览器 10/10 仅摘要；scripted 组件不冒充浏览器 E2E；最终版本须 ZCode 在真实页面重测。
4. **官方 T0/T/T2、题库、统计窗口未知**：矩阵中所有阈值判定为 `UNKNOWN-官方`，不推断达标或满分。
5. **M1–M5 的旧浏览器证据来自优化前产品/历史版本**：最终双模式/一实例产品仍需 ZCode/负责人实机复核。
6. **B 组真实行程**：只在离线 MockTransport 验证真实 AMap 协议和失败边界；未执行付费真实行程；代码已把到达/停留标注为估算，不伪造实时交通。
