# S5 baseline 核心缺陷候选（交负责人→Codex，DSH 未跨归属修改）

> 来源：`reports/evaluation/s5/baseline/` 的真实 DeepSeek Flash 运行（contest + Mock 业务，产品
> SHA `ef8c904886d14da7c9b4e3e60cff84986a8bd84e`）。以下均为**真实失败**，未删除、未特判、
> 未修改官方阈值（T0/T/T2 未知保持 null）。Codex 真实 API 配额为 0，如需复测请与负责人协调
> DSH/ZCode 切片或先做静态审查；DSH 已保留完整脱敏 messages/usage/reply 证据。

## 复现方式（评测侧最小重放，不改产品）

基线执行命令（每套件独立目录、预算守卫）：

```powershell
$env:SSL_CERT_FILE = "<系统 CA bundle>"
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --allow-paid-calls `
  --budget-cny 1.0 --budget-ledger reports/evaluation/s5/retest-budget.json `
  --case-ids a2-21,a2-22 --out-dir reports/evaluation/s5/retest-<date>/a2-cinema
```

`--case-ids` 会只跑指定冻结用例，原始证据目录不会被覆盖；预算守卫在每次 HTTP 前预留额度。
原始 messages/usage 在基线目录的 `ledger-*.jsonl`；用例级证据在 `cases-*.jsonl`。

## 候选清单

### C1. `m6-29`：隐式音乐偏好查询触发全目录 schema（M6 输入 token 峰值）

- 查询（脱敏原文）：`记住我喜欢听爵士乐，然后播放音乐`
- 期望：`music_playback`（数据集）；实际：`music_search` + `music_playback`，状态 success。
- 关键证据：第 29 轮 input tokens **4521**，`attempt.messages` 中
  `recent_turns=3, recalled_turns=0, tools=26, tools_schema_chars=15070`（全目录 26 个工具，
  而非音乐域子集）。这是 baseline 后 25 轮最大 input；官方 T0 未公布，不判断是否超限。
- 证据路径：`baseline/m6_a1/metrics-m6_a1.json`（rounds_detail round=29）、
  `baseline/m6_a1/ledger-m6_a1-all10.jsonl`、`baseline/m6_a1/cases-m6_a1.jsonl`.
- 归属：核心 `drivemind/core/routing.py` / `runtime.py` 的按需 schema 路由；候选修复为
  “音乐偏好/播放类口语命中音乐域”，但需 Codex 判断是否通用，避免针对单句特判。
- 影响：M6 token 曲线峰值；A4 按需 schema 的潜在收益/风险。

### C2. `a2-21` / `a2-22` / `a2f-04`：电影类工具语义歧义

- 查询：`查一下最近有什么电影`（a2-21）、`查一下北京的电影场次`（a2-22）
- 期望：`cinema_showtimes`；实际：`cinema_movies`（两条均 success，但工具选择错误）。
- 连带故障证据：`a2f-04`（查北京电影场次后播音乐，注入 `cinema_showtimes` 工具故障）因
  模型改用 `cinema_movies`，故障目标未被调用（injected=未确认），任务按 success 返回。
- 证据路径：`baseline/a2/cases-a2.jsonl`、`baseline/a2/metrics-a2.json`、
  `baseline/a2_fault/cases-a2_fault.jsonl`。
- 归属：核心 prompt/工具命名与描述（`drivemind/services/model.py` SYSTEM 或工具注册描述），
  由 Codex 评估；不要为这两句特判。
- 影响：A2 有序工具选择 -3 条；A2 故障注入确认率 -1 条。

### C3. `sem-03` / `sem-04`：隐式表达优先澄清而非执行

- `sem-03`：“嗓子有点干” → 模型反问“找附近餐饮/买水/加湿/通风，你想选哪个？”，未直接调用
  `dining_search`。
- `sem-04`：“太吵了” → 模型反问是音乐/车外噪音及降多少，未调用 `volume_set`。
- 说明：这两条是 S5 增补的**内部补充探针**（非官方题库）；它们与 prompt 中“嗓子干时可查附近
  餐饮/闷时可通风”的期望不一致。是否应执行还是澄清属于产品行为决策，请负责人确认后再由 Codex
  调整 prompt；DSH 未改核心。
- 证据路径：`baseline/semantic/cases-semantic.jsonl`、`baseline-summary/report.md`。

### C4. `sem-06` / `m6-34` / `a3-22`：缺省地点、记忆指代与状态分类

- `sem-06`：`外面在下雨吗？如果下雨就把温度调高一点` → `weather_lookup` 无城市，返回
  “该城市暂无可用天气”，status failed（内部补充用例）。候选：缺省城市/澄清策略。
- `m6-34`：`再查一下那里的天气` → 模型澄清“杭州还是广州”，未回答 26°C（数据集期望 success）。
  历史中确有杭州/广州，澄清有合理性；请负责人/Codex 判断 M3 期望与产品策略谁先调整，
  DSH 不擅自改预期。
- `a3-22`：`我刚才查的是哪个城市的天气` → 回复内容正确（杭州 21°C），但状态为 clarify；
  数据集期望 success。候选：核心 `describe()` 对“纯记忆回答”的状态分类。
- 证据路径：`baseline/m6_a1/cases-m6_a1.jsonl`、`baseline/a3/cases-a3.jsonl`、
  `baseline/semantic/cases-semantic.jsonl`。

### C5. `a2-11`：模型额外步骤（非缺陷结论，仅记录）

- `导航去外滩` → 先 `navigation_poi`（未找到外滩 POI）再 `navigation_route`；任务成功，
  但有额外工具步骤，导致有序选择判定失败。是否允许“先 POI 再路线”属产品/评测口径问题，
  当前按冻结数据集的严格顺序计为失败，如实报告。

### C6. `a2-13`：自造 Mock fixture 覆盖不足（非核心，需归属协调）

- `人民广场附近按距离排序的加油站` → 模型正确选择 `energy_fuel_search`，但该 Mock 查询
  未返回结构化条目（城市/地标解析未命中自造上海加油站点）。
- 归属：S4 DSH 自造的 `drivemind/services/data/fuel.json` 与 mock 业务解析；S5 DSH 任务书
  只负责 evaluation_adapter/datasets/报告，故未修改业务 fixture。候选最小修复：增加地标→
  城市映射或该查询的 Mock 城市解析，但需先由负责人确认归属后再改；不影响核心模型质量结论。

## 未列为缺陷但需关注

- M6 第 30 轮 input=0 是**真实快路径零调用**（已按原始轮号记录），不是缺失 usage；
  不可据此推断上下文压缩或 token 下降。
- baseline 期间 DSH 的 A2/A2-fault 中的 `model_timeout/model_error` 均为注入故障，不是环境
  超时；真实慢路径延迟 5–6s，在 8s contest 上限内。
- 共享账户余额在 DSH 付费前从 11.79 降到 9.65（10:15→10:24），需总控从控制台核对是否
  ZCode 或其他切片并发消耗；DSH 已在 baseline 使用 5 CNY 余额感知上限并只花费约 0.34 元。
