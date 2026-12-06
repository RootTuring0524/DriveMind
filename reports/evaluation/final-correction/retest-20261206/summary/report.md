# S5 真实量化评测报告（final-correction-retest）

> 内部自测证据，不是赛事官方评分；未知官方阈值保持 null，未返回 usage 不记 0。

## 元信息

- 标签：final-correction-retest
- 生成时间：2026-12-06T12:45:51.718070+00:00
- 产品 SHA：`b2235cd77df5396e3c71c4e41e2244eda6ee1ebb`
- 冻结基线：`ef8c904886d14da7c9b4e3e60cff84986a8bd84e`
- 运行目录：`reports\evaluation\final-correction\retest-20261206\summary-runs`
- 模式/模型：`contest` / `deepseek-flash` / thinking=False / timeout=8.0s

## 主指标（内部口径）

### m6_a1 · M6/A1 30 轮曲线与记忆探针

- status: `measured` / planner: `live_model` / mode: `contest`
- 30 轮：30（warmup 5 / test 25）
- 第 10/15/30 轮 input tokens（按原始轮号）：1647 / 1962 / 0
- 15→30 点差/比率：-1962 / -1.0000
- 14–16 窗口均值 / 28–30 窗口均值 / 比率：1803.0000 / 946.6700 / -0.4749
- 后 25 轮已知最大 input：2219
- 记忆探针准确率：1.0000 (失败 [])
- 真实零调用轮：10 / unknown usage 轮：[]
- 第 29 轮（完整会话内）：input=1289 / output=72 / llm_calls=1 / path=slow
  - attempt outbound=True status=succeeded messages_chars=3686 tools_count=2 tools_schema_chars=1021
- 失败 `m6-29`：["tools expected ['music_playback'] got ['music_search', 'music_playback']"] / status=success

### a2 · A2 通用 50 条工具选择

- status: `measured` / planner: `live_model` / mode: `contest`
- 有序工具选择正确率：1.0000 (50/50)
- 整任务完成率：1.0000 (50/50)
- 跳过：0；per-case 证据见 cases 文件

### a2_fault · A2 故障注入 10 条

- status: `measured` / planner: `live_model` / mode: `contest`
- 故障实际注入确认：10 / 10
- 独立操作完成率（有独立步骤的用例）：1.0000 (5/5)
- 独立步骤完成数/期望步骤：5 / 5
- 如实告知失败率：1.0000
- 数据集预期通过率（不等于完整任务成功）：1.0000

### a3 · A3 快路径时延/账本/衔接

- status: `measured` / planner: `live_model` / mode: `contest`
- 快路径：12 条；零真实 LLM 率：1.0000
- 时延 mean/p50/p95/max：0.3730 / 0.2800 / 0.8611 / 1.2500 ms
- 衔接探针：10/10；正确率：1.0000（失败 []）

### a4 · A4 3→10 域同组对照

- status: `measured` / planner: `live_model` / mode: `contest`
- 同初始状态：True；配对样本：10/10（unknown []）
- input tokens 均值（有模型调用的样本，各 6 条）：1162.0000 / 1162.0000
- 配对（含真实零调用）input 均值：697.2000 / 697.2000
- 配对 token 增幅（仅两边 usage 均已知的 case id）：0.0000
- 工具选择正确率 base3/all10：1.0000 / 1.0000
- 整任务完成率 base3/all10：1.0000 / 1.0000

### a5 · A5 界面顺序/属性指代

- status: `not_run` / planner: `None` / mode: `None`
- 组件 UI 指代准确率：null（仅辅助证据，非端到端）

### semantic · M1/M2 隐式表达与同义补充探针

- status: `measured` / planner: `live_model` / mode: `contest`
- 有序工具选择正确率：0.6667 (4/6)
- 整任务完成率：0.6667 (4/6)
- 跳过：0；per-case 证据见 cases 文件
- 失败 `sem-04`：["tools expected [['volume_set']] got []", "status clarify not in ['success']"] / status=clarify
- 失败 `sem-06`：["tools expected [['weather_lookup', 'temperature_set']] got ['weather_lookup', 'temperature_set']"] / status=success

## M1–M3 证据索引（内部映射）

| facet | passed | failed | not_run |
| --- | ---: | ---: | ---: |
| M1_semantic_understanding | 6 | 0 | 0 |
| M1_implicit_expression | 6 | 1 | 0 |
| M1_safety_boundary | 2 | 0 | 0 |
| M2_cross_domain_condition | 13 | 1 | 0 |
| M3_history_speaker_memory | 12 | 1 | 0 |
| M6_context_trimming | 4 | 0 | 0 |
| A2_tool_selection | 4 | 0 | 0 |
| A3_fast_path | 5 | 0 | 0 |
| A4_catalog_ablation | 3 | 0 | 0 |

## 预算与费用

- final-correction-retest 硬上限：0.34 CNY；已结算估算：0.31224078；剩余：0.02775922
- final-correction-retest 请求数/上限：93/200；unknown usage 请求：0
- final-correction-retest 供应商 usage：input 124525 tokens，output 4031 tokens；cache hit/miss 98301/26224
- 各 suite 实际模型调用数（final-correction-retest）：{'m6_a1': 28, 'a2': 45, 'a2_fault': 6, 'a3': 1, 'a4': 12, 'semantic': 1}
- 余额核对（只读）：[{'currency': 'CNY', 'total_balance': '21.38', 'granted_balance': '0.00', 'topped_up_balance': '21.38'}] checked_at=2026-12-06T12:45:34.535820+00:00
- 说明：费用为评测侧按官方峰时 list price 的保守估算（每请求前预留、usage 返回后结算）；未返回 usage 的请求保留保守预留并标记 unknown，绝不当 0。真实账单以供应商控制台为准。

## 数据集散列（冻结）

| 文件 | rows | frozen sha256 | original sha256 |
| --- | ---: | --- | --- |
| m6_a1_30 | 40 | `B9478A43DE1E5B0F1E68BFF0417F864E35F3E13FD6A8B5AF78C1C6D9DC2233D2` | `B9478A43DE1E5B0F1E68BFF0417F864E35F3E13FD6A8B5AF78C1C6D9DC2233D2` |
| a2_50 | 50 | `169E256E71E25634A382BC41BD571BBF9F447BA9B5342A9F73E6DE52CE1DBAF1` | `169E256E71E25634A382BC41BD571BBF9F447BA9B5342A9F73E6DE52CE1DBAF1` |
| a2_fault | 10 | `CDA088353F30064C7D4A580628FED73C8767593BC3D3471021BF89C0E99FAB72` | `CDA088353F30064C7D4A580628FED73C8767593BC3D3471021BF89C0E99FAB72` |
| a3_fast | 22 | `A1F7E96B8F68B5ABB3D2E6A83D50403FEC0BE3A84EECE84025B6973763F591FC` | `6446305B043D43C972503EE1FDD89EB5B6669BECF093C2F89772D9A5692DBE3C` |
| a4_group | 10 | `CC671BADFC096B11DDBB76A6DBBA4CB26688E05E67DD12B6C7E1B9F644D02486` | `CC671BADFC096B11DDBB76A6DBBA4CB26688E05E67DD12B6C7E1B9F644D02486` |
| a5_ui | 10 | `413C859BA2377F7C2FD285406B76A911248AE96B70C3EA4819A6A60FBEDCF7D8` | `413C859BA2377F7C2FD285406B76A911248AE96B70C3EA4819A6A60FBEDCF7D8` |
| semantic_probes | 6 | `5FD1170AEECBB6EBA583948947D07CFBCD33374D67E217098712A8E374BB6BFB` | `None` |

## 未知与限制

- T0: None
- T: None
- T2: None
- official_protocol: None
- official_question_bank: None
- official_statistical_window: None
- 业务数据为赛事要求的 Mock/自造 fixture，真实地图/语音服务不在本量化评测中重复计费。
- A5 scripted 只作组件证据，真实浏览器端到端由 ZCode 负责。
- M6/A1 的官方 token 上界 T0/T 未公布；报告的是内部实际 usage 与透明公式。
- contest 执行上限独立配置（默认 8s）；真实模型超时按实际失败记录，不隐藏。

## 失败 / 待优化（真实失败保留，不删除）

- `m6_a1/m6-29`：["tools expected ['music_playback'] got ['music_search', 'music_playback']"]；status=success；reply=模拟音乐库（模拟）：为你找到2首模拟歌曲：《慢速生活》- 午后书房（爵士，4分33秒）；《街角咖啡馆》- 街角咖啡（爵士，4分9秒）。以上为自造模拟音乐数据。。模拟音乐（模拟）：已启动模拟播放。
- `semantic/sem-04`：["tools expected [['volume_set']] got []", "status clarify not in ['success']"]；status=clarify；reply=是车内播放的声音太吵，还是车外的噪声？
- `semantic/sem-06`：["tools expected [['weather_lookup', 'temperature_set']] got ['weather_lookup', 'temperature_set']"]；status=success；reply=模拟当前位置为上海。上海天气（模拟）：小雨，19°C。空调温度（模拟车辆）：主驾温度已设为 24°C。

