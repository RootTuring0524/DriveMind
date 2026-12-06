# evaluation_adapter/datasets — 内部自测数据集

> **重要声明：本目录全部数据是 DriveMind V3 项目团队自造的“内部自测题”，不是组委会官方题库，也不冒充官方评测。**
> 赛事官方 T0 / T / T2 阈值、统计窗口、故障计分细则和正式评测协议**尚未公布**，本目录与 `evaluation_adapter/runner.py` 统一保持 `null` / 未知，不猜测、不虚构。
> 严禁把本数据当作官方题面使用、抄写官方题面，或在报告/演示中把内部自测结果表述为官方评分结果。本数据也不含任何真实密钥、真实用户隐私或真实交易数据；天气与业务数据均为项目自造 Mock。

## 1. 文件清单

| 文件 | 行数 | 结构 | 用途 |
| --- | ---: | --- | --- |
| `m6_a1_30.jsonl` | 40 | 5 warmup + 25 test + 10 probe，单会话连续 | M6/A1 长对话：输入 token 曲线、30 轮上下文稳态、10 条记忆探针 |
| `a2_50.jsonl` | 50 | 50 条独立会话（每条 `reset: true`） | A2 通用十域工具选择、跨域、条件/依赖、干扰项、拒答澄清 |
| `a2_fault.jsonl` | 10 | 10 条独立会话（每条 `reset: true`） | A2 故障注入：6 工具故障 + 2 模型超时 + 2 模型错误 |
| `a3_fast.jsonl` | 22 | 12 条快路径 + **10 条衔接探针**，单会话连续 | A3 快路径时延/零 LLM 调用/请求账本、操作后记忆衔接与撤销重做；S5 在原 8 条探针后追加 `a3-21`/`a3-22`，原 20 行未改 |
| `a4_group.jsonl` | 10 | 10 条独立会话（每条 `reset: true`），在 base3 与 all10 两个 catalog 各跑一遍 | A4 同组指令 3→10 域对照（token 增幅与选择正确率） |
| `a5_ui.jsonl` | 10 | 10 条独立会话（每条 `reset: true`，脚本化 seed 视图） | A5 组件级 UI 顺序/属性指代；只作辅助证据，真实浏览器端到端由 ZCode 负责 |
| `semantic_probes.jsonl` | 6 | 6 条独立会话（每条 `reset: true`） | **S5 增补**的通用 M1/M2 隐式表达与同义表达探针（冷/闷/嗓子干/吵/热/天气条件）；内部补充用例，不是官方题库 |

S5 冻结文件：`FROZEN.json`（baseline commit、每个文件的 original/frozen SHA256、行数与阶段）、
`archive/*.original.jsonl`（改动前原始字节副本）、`evidence_index.json`（M1/M2/M3 证据 facet
到冻结 case id 的映射；只用于覆盖索引，不冒充评分）。

A5（界面顺序/属性指代）由代码侧套件负责（`a5_ui.jsonl` + `runner.py` 的 scripted 组件模式），不在本数据集交付范围内。所有文件由 `evaluation_adapter.runner.load_cases` 严格校验加载。

### 1.1 结构校验与覆盖统计（2026-12-05 实测）

| 文件 | 行数 | 阶段分布 | 域覆盖（按期望工具） | 跨域行 | 条件/依赖行 | 纯 base3 行 | 副驾/语音输入行 |
| --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| `m6_a1_30.jsonl` | 40 | warmup 5 / test 25 / probe 10 | 10/10 域（vehicle 14、weather 7、music 6、cinema 2、dining 2、navigation 2、energy 1、parking 1、trip 1、manual 1） | 6 | 3 | 21 | 3 / 2 |
| `a2_50.jsonl` | 50 | test 50 | 10/10 域（vehicle 13、weather 11、music 8、navigation 4、cinema 4、energy 5、parking 4、trip 4、manual 3、dining 3），每域 ≥3 | 11 | 5 | 22 | 0 / 1 |
| `a2_fault.jsonl` | 10 | test 10 | 故障目标 6 个工具域 + 独立成功步骤覆盖 vehicle/weather/music | 0（按故障任务设计） | 1 | 5 | 0 / 1 |
| `a3_fast.jsonl` | 20 | test 12 / probe 8 | 前 12 条快路径全部为车控/状态/恢复（vehicle 18）；探针 1 条天气+音乐多域（慢路径） | 1 | 0 | 20 | 0 / 0 |
| `a3_fast.jsonl` | 22 | test 12 / probe 10 | 前 12 条快路径全部为车控/状态/恢复（vehicle 18）；探针 1 条天气+音乐多域（慢路径），新增 2 条通用衔接探针 | 1 | 0 | 22 | 0 / 0 |
| `a4_group.jsonl` | 10 | test 10 | 3/3 base3 域（vehicle 9、music 4、weather 4） | 6（含 1 条三工具） | 2 | 10 | 0 / 0 |

结构校验通过：每行可 `json.loads`、`load_cases` 全部通过、id 文件内唯一、query 1–1000 字符、expect 只含允许键；所有期望工具与 `fault.tool` 均在 catalog 内（base3 9 个 + 扩展 17 个工具名；S4 新增 live 餐饮与加油站不影响 base3 对照集）。

### 1.2 S5 数据集冻结记录（2026-12-06）

- baseline commit：`ef8c904886d14da7c9b4e3e60cff84986a8bd84e`（三个 S5 分支唯一共同起点）。
- 原始数据在 `archive/` 有逐字节副本；`FROZEN.json` 同时记录 original 与 frozen SHA256，
  任何 S5 真实运行的证据都可回溯到确定的数据版本。
- **哈希口径**：SHA256 基于 LF 规范化字节（CRLF→LF）计算，保证 Windows/Linux checkout 一致；
  仓库中的 `archive/` 文件是保留的字节副本。校验脚本与 `FROZEN.json` 使用同一口径。
- 唯一对既有数据的修改是 `a3_fast.jsonl` **追加** `a3-21`/`a3-22` 两条通用衔接探针至 10 条，
  原 20 行未改动；`semantic_probes.jsonl` 是新增文件，不改动其他冻结数据。
- 评测运行前后不得修改数据集；若确需修正，应新建冻结版本并重跑，不得改写已产生证据。


## 2. 统一 JSONL schema

每行一个 JSON 对象，字段如下（未给出的可选键使用默认值）：

```json
{
  "id": "m6-01",
  "phase": "warmup|test|probe",
  "query": "把主驾温度调到24度",
  "speaker": "driver|passenger",
  "input_source": "text|transcript",
  "reset": true,
  "fault": {"kind": "tool_failure", "tool": "weather_lookup"},
  "expect": {"tools": ["temperature_set"], "status": ["success"], "vehicle": {"temperature_c": 24}}
}
```

- `id`：必填，文件内唯一，只含字母、数字、`-`、`_`。
- `phase`：可选，默认 `test`；m6 前 5 轮 `warmup`、6–30 轮 `test`、探针 `probe`。
- `query`：必填，1–1000 字符。
- `speaker`：可选，默认 `driver`。
- `input_source`：可选，默认 `text`；语音输入用 `transcript`。
- `reset`：可选，默认 `false`；a2 / a2_fault / a4 每条 `true`（每行独立会话）；m6 / a3 不设，保持连续会话。
- `fault`：可选。`kind ∈ {tool_failure, model_timeout, model_error}`；`tool_failure` 必须给 `tool`，模型故障不给 `tool`。
- `expect`：必填，只允许以下键，未给出的键不检查。

### expect 允许的键与判定口径

| 键 | 类型 | 判定（与 `evaluation_adapter/runner.py::check_expect` 一致） |
| --- | --- | --- |
| `tools` | list | 与 `TurnResult.actual_calls` 的**有序实际工具序列**逐位比较，长度也必须一致；元素为字符串（精确）或字符串数组（该步任一可接受）。`actual_calls` 只含真正进入处理器的调用，因此被注入故障而未执行的工具步骤不算、依赖失败被跳过的步骤也不算。空数组表示期望无工具调用。 |
| `status` | list | `TurnResult.status ∈ {success, partial, failed, clarify}` 的允许集合。 |
| `path` | list | `TurnResult.path ∈ {fast, slow, fallback, ui}` 的允许集合。 |
| `vehicle` | object | 指定车辆字段的精确值（int/float/bool/str），未列字段不检查。 |
| `reply_contains` | list | 每个子串都必须出现在 `reply + "\n" + speech` 中。 |
| `reply_excludes` | list | 不允许出现的子串。 |
| `error` | null / string | 与 `TurnResult.error` 精确比较。 |
| `no_llm` | true | `llm_calls == 0` 且 `model_attempts == 0`（真快路径，逐轮零模型尝试）。 |
| `sorted_by` | string | 本轮第一张有结构化条目的结果卡片，其条目该数值属性必须按升序排列（当前 runner 取至少 2 个可比较数值；缺失数值的条目不参与比较）。 |
| `view_min_items` | int | `ResultView` 展开后的界面条目数下限。 |
| `injected` | true | 至少一个 `Outcome.injected == true`。**只对工具故障注入成立**；模型超时/错误注入只记录在账本 `model_attempts[].injected`，`Outcome` 上不存在注入标记，因此模型故障行不写该键。 |
| `fault_reported` | true | 故障被如实告知：`status` 为 `failed` 或 `partial`。 |
| `usage_known` | true | `usage.input_tokens` 为 int（真实模型返回的 usage 可查；缺失时运行时保持 `null`，不伪造为 0）。 |

数据中不写 `ui` / `plan` / `seed_plan` 等由代码侧其它套件负责的键。

## 3. 各套数据说明

### 3.1 m6_a1_30.jsonl —— M6/A1 长对话曲线与记忆

- 单会话连续 30 轮（1–5 预热、6–30 测试）+ 10 条记忆探针，不 `reset`。
- 覆盖十域：车控（绝对/相对温度、音量、除湿/通风/舒适）、天气（上海、北京、杭州、广州多城市）、音乐、导航、餐饮、补能、电影、停车、行程、手册；含 6 条跨域、3 条 IF/ELSE 条件逻辑、2 条以上省略/指代（“再高两度”“再查一下那里的天气”）、3 条副驾说话人、1 条明确记忆陈述（“记住我喜欢听爵士乐”）。
- 每轮 `expect.tools` 给出期望有序工具序列（允许合理替代时用数组），`status` 期望 `success` / `partial`；不使用硬编码官方话术，不要求回复逐字一致。
- 10 条探针分别检查：跨轮事实复现（音量/温度）、说话人归属（副驾偏好）、指代（刚才/最初/上一次）、地点指代（那里的天气）、偏好回忆、当前状态复读；统一用保守的 `reply_contains`（数字或“主驾/副驾”稳定词）与/或 `vehicle`。
- 口径：R6 与 R30 的 `input_tokens`、6–30 轮均值、后 5 轮/前 5 轮比值、逐轮 messages 证据、10 条探针通过率；官方 T0/T/T2 与“第 10 轮 input ≤ T0”的阈值未知，runner 保持 `null`，不宣称达标。

### 3.2 a2_50.jsonl —— A2 通用工具选择

- 50 条独立会话，每条 `reset: true`。
- 十域每域 ≥3 条；11 条跨域（≥2 工具）；5 条条件/依赖（如果/否则/查询成功后）；5 条含干扰工具（“查天气，别播放音乐”“打开除湿，不要查天气”等，只应选择相关域工具）；22 条只用 base3 域（车控/天气/音乐）便于对照。
- 期望值只用代码可验证的确定性结果：车控后的 `vehicle` 精确值、条件成立/不成立后的工具序列、`sorted_by` 排序（按查询中明确的“按距离从近到远”语义）、`view_min_items` 条数下限；**不写需要真实高德/真实供应商的字段值**。
- S4 起 live 模式具备真实餐饮 POI 与加油站工具：a2-13“附近按距离排序的加油站”允许
  `energy_fuel_search` 或 `navigation_poi` 任一相关工具，仍以 `sorted_by: distance_m` 校验确定性排序。
- 2 条拒答/澄清：`tools: []` + `status: ["clarify"]`（其中“把那个东西关掉”还期望 `error: "ui_context_invalid"`，为运行时的界面上下文缺失语义）。
- 口径：工具选择正确率 = 完全满足 expectations 的用例数 / 被评估用例数（不计因工具未注册而跳过的用例）；官方“≥90% 满档”是官方要求，本自测不宣称达到，只报告内部数值。

### 3.3 a2_fault.jsonl —— A2 故障注入

- 6 条 `tool_failure`：`weather_lookup`、`music_playback`、`dining_search`、`cinema_showtimes`、`energy_charging`、`manual_search`。每条带独立可成功步骤（如故障天气后仍执行“无论如何把音量调到 40”）或如实告知失败（仅手册搜索一条，`status: failed`）。
- 2 条 `model_timeout`、2 条 `model_error`：期望 `error` 为对应故障码、`status: ["failed"]`。
- 工具故障行期望 `injected: true`、`status ∈ {partial, failed}`、`fault_reported: true`；模型故障行**不写** `injected`（注入证据只在账本 `model_attempts[].injected`，不是 `outcome.injected`），以 `error` 判定。
- 口径（内部，非官方故障计分细则）：故障完成率 = 在故障下仍满足 expectations（独立步骤继续成功，或失败被如实告知）的用例数 / 被评估用例数；允许重试、换路径或如实告知失败，崩溃/编造成功不得分。官方统计窗口未公布。

### 3.4 a3_fast.jsonl —— A3 快路径与衔接

- 前 12 条快路径：绝对/相对温度、音量设定、除湿/通风、车辆状态读取、撤销/重做（`vehicle_recovery`），全部为**确实走本地快路径的车控/状态/恢复类指令**；每条期望 `path: ["fast"]`、`no_llm: true`、`vehicle` 精确值，且 query 在本地快路径语法下可执行。音乐播放/暂停、天气+音乐等多域请求属于慢路径，不放进快路径行。
- 后 8 条衔接探针：多域慢路径轮（天气+音乐）、地点指代（“再查一下那里的天气”）、状态询问、2 条“再高两度”验证操作后状态仍在、撤销与重做验证操作历史衔接；期望 `status ∈ {success, partial}` 与数值 `reply_contains`/`vehicle`。
- 口径：**A3 的时延统计使用同一运行时 `TurnResult.latency_ms` 的均值/p50/p95/max（内部自测，非官方 T 阈值；T 未知）**；快路径零 LLM 调用率来自真实 `usage.llm_calls`/`model_attempts` 与请求账本；**音乐/多域属慢路径，不纳入快路径零 LLM 统计（也不纳入快路径时延统计）**。衔接准确率仅在真实模型下测量（未配置模型时 `continuity_accuracy` 为 `null`）。
- 已知依赖：撤销/重做与记忆/指代探针依赖核心 S3 的 `vehicle_recovery` 注册与记忆召回代码合并进集成运行时（当前工作区尚未合入时，runner 会把缺少工具的用例标 `skipped`）；若集成后仍不满足，应作为真实产品差距修复运行时，**不得修改数据掩盖**。

### 3.5 a4_group.jsonl —— A4 3→10 域同组对照

- 10 条相同指令，每条 `reset: true`，runner 会分别在 `catalog=base3` 与 `catalog=all10` 下各跑一遍。
- 指令只使用 base3 域（车控/天气/音乐），保证两个 catalog 都可执行；含单域与 2–3 工具跨域（含一条三工具）。
- 口径：同一组指令在两个 catalog 下的工具选择正确率对照；无真实模型时只报告 messages payload 字符数与 chars/4 **估算**（明确标注是估算，不是供应商 usage）；真实 `input_tokens` 均值、token 增幅与选择正确率仅在 `--allow-paid-calls` 且有凭证时测量。官方“平均单轮 token 增幅 ≤50% 或绝对值 ≤T2”的 T2 未知，本自测只报告观察值，不宣称达标。

## 4. 未配置真实模型时如何处理（blocked 语义）

`evaluation_adapter/runner.py` 的默认运行方式是 `dev` + Mock planner，**绝不静默产生付费调用**。无真实模型时：

- `m6_a1`、`a2`、`a2_fault`、`a4`：suite 状态为 `blocked`，`measured=false`，相关准确率/增幅为 `null`，只保留本地可观察项（如 a4 的 payload 字符数估算、m6 的曲线结构）。dev 下这些套件的逐条通过率**不是评测结论**，因为本地语法只覆盖基础三域的有界指令，扩展域与自由语言无法代表真实模型表现。
- `a3`：suite 状态为 `partial`；时延与零 LLM 调用可本地度量，8 条衔接探针的 `continuity_accuracy` 为 `null`（需真实模型）。
- 期望工具未被注册的用例由 runner 标记 `skipped`（不算失败），不会伪造通过。
- `usage.input_tokens`/`output_tokens` 缺失时保持 `null`；只有真正未发生模型尝试的快路径才记 0。任何情况下都不把替身数值写成真实模型 usage。

本地联调注意（不改变数据口径）：

- dev-mock 下 m6 的 `usage_known_rounds` 包含快路径的 0 token 行；runner 已对 `last5_vs_first5_ratio` 增加零值保护——当“前 5 个真实供应商 usage token 均值”为 0 或不足 10 个真实 provider usage 轮次时，该内部比值保持 `null` 并写明原因，不会除零或编造 token。快路径零值行不参与真实 token 观察。
- 本地 dev 联调观察（2026-12-05，随集成分支变化）：`a4` 在 base3/all10 两个 catalog 下各 10/10 满足 expectations；`a3` 评估 16 条中 15 条通过（12 条快路径中 2 条 `vehicle_recovery` 因当前工作区尚未合入核心注册被 runner 标 `skipped`，实评快路径 `fast_zero_llm_rate=1.0`，`latency_ms` p50≈0.23ms / p95≈0.57ms，为本机内部计时）；唯一失败 `a3-14` 是“那里的天气”指代，依赖核心记忆召回合并进集成运行时；`m6/a2` 依赖真实模型，dev 下通过率无评测意义。最终数值以 `reports/evaluation/s3-backend/report.json` 为准。

真实模型运行需负责人明确授权费用并配置凭证后使用：

```powershell
.venv\Scripts\python.exe -m evaluation_adapter --suite list
.venv\Scripts\python.exe -m evaluation_adapter --suite a3 --mode dev
.venv\Scripts\python.exe -m evaluation_adapter --suite a4 --mode dev
.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode dev
.venv\Scripts\python.exe -m evaluation_adapter --suite m6_a1 --mode contest --allow-paid-calls
```

## 5. 来源、合规与限制

- **来源**：本目录数据由 DriveMind V3 后端 DSH 成员在项目内自造（AI 辅助起草，提交前人工复核状态见交接报告；不得声称已通过组委会审核）。天气数值来自 `drivemind/services/weather.py` 内置自造 Mock 城市表（上海小雨 19、北京晴 16、杭州多云 21、广州雷阵雨 26、成都多云 20、深圳晴 27）；其余业务为各域自造 Mock fixture，不是官方赛事 Mock 数据（官方 Mock 未公布）。
- **非官方**：不是组委会题库，不得当官方评测题或抄写题面；官方 T0/T/T2、内部统计窗口、故障计分细则和正式协议均标未知/`null`。
- **无敏感数据**：不含真实密钥、真实用户隐私、真实交易；不抓取第三方平台内容，不发生任何真实订票/支付。
- **数据依赖的确定性前提**：
  1. 天气数值/雨晴分支断言只在 `dev`/`contest` 的内置 Mock 天气下成立；`live` 模式接入真实高德天气后这些期望不再确定，应标记不适用或重新基线，不得把真实天气当固定值。
  2. `sorted_by`（如 `distance_m`）、`view_min_items` 依赖各域适配器按接口契约提供稳定数值属性与确定性排序；扩展域结果文本未被断言。
  3. 记忆/指代探针的回复文本由运行时/模型生成，`reply_contains` 只使用保守数字或“主驾/副驾”等稳定词；若模型改写数值或称呼，可能失败，属于对真实自由文本的额外要求。
  4. 纯问答型记忆探针在消息式答复下运行时返回 `clarify`（答案在 message 中），探针按需求约定不强制 status 或允许 success/partial 的动作型探针。
- **维护**：工具 catalog、天气 fixture、车辆字段或 runner 的 expect 键变更时需同步本目录并重跑 `python -m evaluation_adapter --suite list` 与各套件校验；不得为让测试变绿而放宽期望到无意义。
