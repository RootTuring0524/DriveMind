# S5 真实量化评测报告（baseline）

> 内部自测证据，不是赛事官方评分；未知官方阈值保持 null，未返回 usage 不记 0。

## 元信息

- 标签：baseline
- 生成时间：2026-12-06T03:12:05.880344+00:00
- 产品 SHA：`56f16e02966dcb0c6db378dacac72e409f508945`
- 冻结基线：`ef8c904886d14da7c9b4e3e60cff84986a8bd84e`
- 运行目录：`reports\evaluation\s5\baseline`
- 模式/模型：`contest` / `deepseek-flash` / thinking=False / timeout=8.0s

## 主指标（内部口径）

### m6_a1 · M6/A1 30 轮曲线与记忆探针

- status: `measured` / planner: `live_model` / mode: `contest`
- 30 轮：30（warmup 5 / test 25）
- 第 10/15/30 轮 input tokens（按原始轮号）：1543 / 1675 / 0
- 15→30 点差/比率：-1675 / -1.0000
- 14–16 窗口均值 / 28–30 窗口均值 / 比率：1586.3300 / 1991.6700 / 0.2555
- 后 25 轮已知最大 input：4521
- 记忆探针准确率：0.9000 (失败 ['m6-34'])
- 真实零调用轮：9 / unknown usage 轮：[]
- 失败 `m6-29`：["tools expected ['music_playback'] got ['music_search', 'music_playback']"] / status=success
- 失败 `m6-34`：["tools expected ['weather_lookup'] got []", "status clarify not in ['success']", "reply missing '26'"] / status=clarify

### a2 · A2 通用 50 条工具选择

- status: `measured` / planner: `live_model` / mode: `contest`
- 有序工具选择正确率：0.9400 (47/50)
- 整任务完成率：0.9200 (46/50)
- 跳过：0；per-case 证据见 cases 文件
- 失败 `a2-11`：["tools expected ['navigation_route'] got ['navigation_poi', 'navigation_route']"] / status=success
- 失败 `a2-13`：['no structured items'] / status=success
- 失败 `a2-21`：["step 1: expected one of ['cinema_showtimes'] got cinema_movies"] / status=success
- 失败 `a2-22`：["step 1: expected one of ['cinema_showtimes'] got cinema_movies"] / status=success

### a2_fault · A2 故障注入 10 条

- status: `measured` / planner: `live_model` / mode: `contest`
- 故障实际注入确认：9 / 10
- 独立操作完成率（有独立步骤的用例）：1.0000 (5/5)
- 独立步骤完成数/期望步骤：5 / 5
- 如实告知失败率：0.9000
- 数据集预期通过率（不等于完整任务成功）：0.9000
- 失败 `a2f-04`：["tools expected ['music_playback'] got ['cinema_movies', 'music_playback']", "status success not in ['partial']", 'injected expected True got False', 'fault not reported honestly (status success)'] / status=success

### a3 · A3 快路径时延/账本/衔接

- status: `measured` / planner: `live_model` / mode: `contest`
- 快路径：12 条；零真实 LLM 率：1.0000
- 时延 mean/p50/p95/max：0.6200 / 0.3660 / 1.6968 / 2.0400 ms
- 衔接探针：10/10；正确率：0.9000（失败 ['a3-22']）
- 失败 `a3-22`：["status clarify not in ['success']"] / status=clarify

### a4 · A4 3→10 域同组对照

- status: `measured` / planner: `live_model` / mode: `contest`
- 同初始状态：True；配对样本：10/10（unknown []）
- input tokens 均值（有模型调用的样本，各 6 条）：1063.6670 / 1063.6670
- 配对（含真实零调用）input 均值：638.2000 / 638.2000
- 配对 token 增幅（仅两边 usage 均已知的 case id）：0.0000
- 工具选择正确率 base3/all10：1.0000 / 1.0000
- 整任务完成率 base3/all10：1.0000 / 1.0000

### a5 · A5 界面顺序/属性指代

- status: `component` / planner: `scripted` / mode: `dev`
- 组件 UI 指代准确率：1.0000（仅辅助证据，非端到端）

### semantic · M1/M2 隐式表达与同义补充探针

- status: `measured` / planner: `live_model` / mode: `contest`
- 有序工具选择正确率：0.6667 (4/6)
- 整任务完成率：0.5000 (3/6)
- 跳过：0；per-case 证据见 cases 文件
- 失败 `sem-03`：["tools expected [['dining_search']] got []", "status clarify not in ['success']"] / status=clarify
- 失败 `sem-04`：["tools expected [['volume_set']] got []", "status clarify not in ['success']"] / status=clarify
- 失败 `sem-06`：["status failed not in ['success']"] / status=failed

## M1–M3 证据索引（内部映射）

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

## 预算与费用

- baseline 硬上限：5.0 CNY；已结算估算：0.33659418；剩余：4.66340582
- baseline 请求数/上限：104/400；unknown usage 请求：0
- baseline 供应商 usage：input 134863 tokens，output 4189 tokens；cache hit/miss 32000/102863
- 各 suite 实际模型调用数（baseline）：{'m6_a1': 31, 'a2': 45, 'a2_fault': 6, 'a3': 4, 'a4': 12, 'semantic': 6}
- 预检账本：cap 7.0 CNY；已结算估算 0.00272172；请求 2 次；input 1042 / output 46 tokens
- **累计（预检 + baseline）**：请求 106 次 / 模型调用 106 次；input 135905 tokens，output 4235 tokens；cache hit/miss 32512/103393；unknown usage 0
- Token 合计口径：`requests` 为预算守卫预留请求数（含结算），`calls` 为实际返回 usage 的模型调用数；preflight 与 baseline 使用独立 cap，累计 cap 不可相加为单一上限。
- 余额核对（只读，最近一次）：CNY 8.75 checked_at=2026-12-06T10:52:06+08:00
- 余额观察：DSH S5 budget is balance-aware: internal authorisation is 16 CNY but the observed shared account balance is much lower, so the DSH baseline run used a 5 CNY hard cap and left >4 CNY for ZCode's authorised 4 CNY slice and buffer. Total DSH estimated spend = 0.0027 (preflight) + 0.3366 (baseline) = 0.3393 CNY, far below both the 16 CNY slice and the observed balance. Real invoices remain provider-console authority.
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
- `m6_a1/m6-34`：["tools expected ['weather_lookup'] got []", "status clarify not in ['success']", "reply missing '26'"]；status=clarify；reply=你想查哪里的天气？刚才提到的地点有杭州和广州，请确认一下。
- `a2/a2-11`：["tools expected ['navigation_route'] got ['navigation_poi', 'navigation_route']"]；status=success；reply=周边地点（模拟）：未找到与“外滩”相关的模拟地点。。导航路线（模拟）：模拟路线（模拟起点、模拟目的地）：从上海市区到外滩，全程1米，预计1分钟。。
- `a2/a2-13`：['no structured items']；status=success；reply=加油站（模拟）：未找到符合条件的模拟加油站。。
- `a2/a2-21`：["step 1: expected one of ['cinema_showtimes'] got cinema_movies"]；status=success；reply=模拟影片（模拟）：共2部模拟影片：《胡同里的风》（喜剧，98分钟，评分8.4）；《雪线之上》（冒险，126分钟，评分8.2）。以上为自造模拟数据，不代表真实排片。。
- `a2/a2-22`：["step 1: expected one of ['cinema_showtimes'] got cinema_movies"]；status=success；reply=模拟影片（模拟）：共7部模拟影片：《夏日回声》（剧情，105分钟，评分8.9）；《山城夜话》（悬疑，122分钟，评分8.7）；《星际邮差》（科幻，118分钟，评分8.6）；《慢火》（治愈，102分钟，评分8.5）；《胡同里的风》（喜剧，98分钟，评分8.4）；《雪线之上》（冒险，126分钟，评分8.2）；《柳岸晓风》（爱情，111分钟，评分8.0）。以上为自造模拟数据，不代表真实排片。。
- `a2_fault/a2f-04`：["tools expected ['music_playback'] got ['cinema_movies', 'music_playback']", "status success not in ['partial']", 'injected expected True got False', 'fault not reported honestly (status success)']；status=success；reply=模拟影片（模拟）：共2部模拟影片：《胡同里的风》（喜剧，98分钟，评分8.4）；《雪线之上》（冒险，126分钟，评分8.2）。以上为自造模拟数据，不代表真实排片。。模拟音乐（模拟）：已启动模拟播放。
- `a3/a3-22`：["status clarify not in ['success']"]；status=clarify；reply=你刚才查的是杭州的天气，当时显示多云、21°C。
- `semantic/sem-03`：["tools expected [['dining_search']] got []", "status clarify not in ['success']"]；status=clarify；reply=嗓子干想怎么缓解？我可以帮你找附近的餐饮或便利店买点水，也可以调一下车内环境（比如通风或加湿）。你想选哪个？
- `semantic/sem-04`：["tools expected [['volume_set']] got []", "status clarify not in ['success']"]；status=clarify；reply=您说的“太吵了”是指车内音乐/音量太吵，还是车外环境噪音？目前音乐未播放、音量30。如果是想调低音量，请告诉我大概降到多少或降低多少。
- `semantic/sem-06`：["status failed not in ['success']"]；status=failed；reply=该城市暂无可用天气。前置步骤未完成。

