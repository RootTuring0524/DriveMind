# S5 真实量化评测报告（retest）

> 内部自测证据，不是赛事官方评分；未知官方阈值保持 null，未返回 usage 不记 0。

## 元信息

- 标签：retest
- 生成时间：2026-12-06T03:56:07.555982+00:00
- 产品 SHA：`9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`
- 冻结基线：`ef8c904886d14da7c9b4e3e60cff84986a8bd84e`
- 运行目录：`reports\evaluation\s5\retest-20261206`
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
- 第 29 轮（完整会话内）：input=1289 / output=39 / llm_calls=1 / path=slow
  - attempt outbound=True status=succeeded messages_chars=3686 tools_count=2 tools_schema_chars=1021

### a2 · A2 通用 50 条工具选择

- status: `measured` / planner: `live_model` / mode: `contest`
- 有序工具选择正确率：1.0000 (50/50)
- 整任务完成率：0.9800 (49/50)
- 跳过：0；per-case 证据见 cases 文件
- 失败 `a2-13`：['no structured items'] / status=success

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
- 时延 mean/p50/p95/max：0.3010 / 0.2200 / 0.6911 / 0.7830 ms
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

- status: `component` / planner: `scripted` / mode: `dev`
- 组件 UI 指代准确率：1.0000（仅辅助证据，非端到端）

### semantic · M1/M2 隐式表达与同义补充探针

- status: `measured` / planner: `live_model` / mode: `contest`
- 有序工具选择正确率：0.6667 (4/6)
- 整任务完成率：0.6667 (4/6)
- 跳过：0；per-case 证据见 cases 文件
- 失败 `sem-04`：["tools expected [['volume_set']] got []", "status clarify not in ['success']"] / status=clarify
- 失败 `sem-06`：["tools expected [['weather_lookup', 'temperature_set']] got ['weather_lookup', 'temperature_set']"] / status=success

## Baseline vs Retest 对比（同一冻结数据集）

- baseline 产品 SHA：`56f16e02966dcb0c6db378dacac72e409f508945`（baseline，2026-12-06T03:12:05.880344+00:00）
- retest 产品 SHA：`9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`
- 冻结数据集一致：True；模型调用 baseline/retest：106/100
- 说明：同一冻结数据集；产品 SHA 从 baseline 变为最终集成 SHA。数值为内部自测口径，官方 T0/T/T2 仍为 null；失败/策略差异保留在各自报告中。

### m6_a1
- cases passed（baseline → retest）：38 → 40；case pass rate：0.9500 → 1.0000
- checkpoint_10_input_tokens：1543 → 1647（Δ +104）
- checkpoint_15_input_tokens：1675 → 1962（Δ +287）
- checkpoint_29_input_tokens：4521 → 1289（Δ -3232）
- checkpoint_30_input_tokens：0 → 0（Δ +0）
- memory_probe_accuracy：0.9000 → 1.0000（Δ +0.1）
- post25_max_input_tokens：4521 → 2219（Δ -2302）
- probes_failed_count：1 → 0（Δ -1）
- total_calls：31 → 29（Δ -2）
- window_ratio_28_30_vs_14_16：0.2555 → -0.4749（Δ -0.7304）

### a2
- cases passed（baseline → retest）：46 → 49；case pass rate：0.9200 → 0.9800
- cases_skipped：0 → 0（Δ +0）
- task_completion_rate：0.9200 → 0.9800（Δ +0.06）
- tool_selection_accuracy：0.9400 → 1.0000（Δ +0.06）
- tool_selection_position_accuracy：0.9492 → 1.0000（Δ +0.0508）
- total_calls：45 → 45（Δ +0）

### a2_fault
- cases passed（baseline → retest）：9 → 10；case pass rate：0.9000 → 1.0000
- expectation_pass_rate：0.9000 → 1.0000（Δ +0.1）
- honest_failure_rate：0.9000 → 1.0000（Δ +0.1）
- independent_operation_case_completion_rate：1.0000 → 1.0000（Δ +0）
- injected_cases：9 → 10（Δ +1）
- injected_confirmation_rate：0.9000 → 1.0000（Δ +0.1）
- total_calls：6 → 6（Δ +0）

### a3
- cases passed（baseline → retest）：21 → 22；case pass rate：0.9545 → 1.0000
- continuity_accuracy：0.9000 → 1.0000（Δ +0.1）
- continuity_probes：10 → 10（Δ +0）
- fast_cases：12 → 12（Δ +0）
- fast_zero_llm_rate：1.0000 → 1.0000（Δ +0）
- latency_max_ms：2.0400 → 0.7830（Δ -1.257）
- latency_mean_ms：0.6200 → 0.3010（Δ -0.319）
- latency_p95_ms：1.6968 → 0.6911（Δ -1.00565）
- probes_failed_count：1 → 0（Δ -1）

### a4
- cases passed（baseline → retest）：10 → 10；case pass rate：1.0000 → 1.0000
- all10_input_tokens_mean：1063.6670 → 1162.0000（Δ +98.333）
- base3_input_tokens_mean：1063.6670 → 1162.0000（Δ +98.333）
- paired_input_token_increase_ratio：0.0000 → 0.0000（Δ +0）
- paired_usage_known：10 → 10（Δ +0）
- task_completion_all10：1.0000 → 1.0000（Δ +0）
- task_completion_base3：1.0000 → 1.0000（Δ +0）
- tool_selection_all10：1.0000 → 1.0000（Δ +0）
- tool_selection_base3：1.0000 → 1.0000（Δ +0）

### a5
- cases passed（baseline → retest）：10 → 10；case pass rate：1.0000 → 1.0000
- ui_resolution_accuracy：1.0000 → 1.0000（Δ +0）

### semantic
- cases passed（baseline → retest）：3 → 4；case pass rate：0.5000 → 0.6667
- task_completion_rate：0.5000 → 0.6667（Δ +0.1667）
- tool_selection_accuracy：0.6667 → 0.6667（Δ +0）
- total_calls：6 → 4（Δ -2）

## M1–M3 证据索引（内部映射）

| facet | passed | failed | not_run |
| --- | ---: | ---: | ---: |
| M1_semantic_understanding | 6 | 0 | 0 |
| M1_implicit_expression | 6 | 1 | 0 |
| M1_safety_boundary | 2 | 0 | 0 |
| M2_cross_domain_condition | 13 | 1 | 0 |
| M3_history_speaker_memory | 13 | 0 | 0 |
| M6_context_trimming | 4 | 0 | 0 |
| A2_tool_selection | 3 | 1 | 0 |
| A3_fast_path | 5 | 0 | 0 |
| A4_catalog_ablation | 3 | 0 | 0 |

## 预算与费用

- retest 硬上限：2.0 CNY；已结算估算：0.32635998；剩余：1.67364002
- retest 请求数/上限：100/200；unknown usage 请求：0
- retest 供应商 usage：input 130657 tokens，output 4088 tokens；cache hit/miss 30976/99681
- 各 suite 实际模型调用数（retest）：{'a2': 47, 'm6_a1': 29, 'a2_fault': 6, 'a3': 2, 'a4': 12, 'semantic': 4}
- 余额核对（只读，最近一次）：CNY 7.44 checked_at=2026-12-06T11:54:22+08:00
- 余额观察：DSH retest used 100 model calls (including 2 preflight calls) and estimated 0.32636 CNY under a 2 CNY hard cap; unknown usage calls 0. The observed balance decrease includes other shared-slice activity/timing and is not a bill; the provider console remains authoritative. Owner confirmed no concurrent paid requests before the retest began.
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

- `a2/a2-13`：['no structured items']；status=success；reply=模拟当前位置为上海。加油站（模拟）：未找到符合条件的模拟加油站。。
- `semantic/sem-04`：["tools expected [['volume_set']] got []", "status clarify not in ['success']"]；status=clarify；reply=是车内播放的声音太吵，还是车外的噪声？
- `semantic/sem-06`：["tools expected [['weather_lookup', 'temperature_set']] got ['weather_lookup', 'temperature_set']"]；status=success；reply=模拟当前位置为上海。上海天气（模拟）：小雨，19°C。空调温度（模拟车辆）：主驾温度已设为 24°C。

