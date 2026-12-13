# A4-expanded 补充实验设计（保留旧 A4）

> 本文件是 W15 设计，不调用真实模型、不改旧冻结数据、不产生新费用。
> 负责人已原则批准“保留旧 A4 数据与原始结果，另做不少于 20 条 A4-expanded”。
> 本设计目标：把“原 3 域公平经济性”和“新增业务域能力/成本”分开，避免用 3 域系统
> 不可能完成的任务去算成功率，造成不公平比较。

## 1. 为什么必须另做

原 `a4_group.jsonl` 的 10 条查询只涉及：

- `temperature_set`、`volume_set`/`volume_adjust`、`climate_mode`、`music_playback`、
  `weather_lookup`，全部属于 base3。

因此原 A4 的 `697.2/697.2`、`0.00%` 只能说明“同一 base3 查询在 base3/all10 两种目录下
没有额外 token”，**不能说明 10 域扩展成本**。旧数据、旧结果、旧失败必须保留；不能修改
`a4_group.jsonl` 或旧报告，也不能把旧 A4 直接改标 PASS。

## 2. 公平比较的三个 stratum

| Stratum | 任务是否需要扩展域工具 | base3 对照 | all10 | 统计口径 |
| --- | --- | --- | --- | --- |
| **A. 共享 base3 经济性** | 否，任务只使用基础三域 | 可执行 | 可执行 | 同任务配对：工具正确率、任务完成率、真实 input token、tool schema chars；可做配对比较 |
| **B. 扩展域能力** | 是，必须导航/餐饮/补能/电影/停车/行程/手册 | **不支持（工具不在目录）** | 可执行 | 不把 base3 的“无法执行”当 0% 成功率去和 all10 比；报告 `capability=not_applicable`、all10 实际选择/完成/成本；可对比 all10 vs 一个未注入该域的 all10 子集（受控消融），但不冒充原 base3 |
| **C. 跨域组合** | 是，多个域组合/条件/顺序 | 通常不支持 | 可执行 | 同 B：all10 能力/正确性/成本；base3 只记 unsupported，不算失败；不计算不公平的分母 |

**关键规则**：A 是公平的“3→10目录经济性”对照；B/C 是“新增业务能力/真实成本”，不是
“3域失败率”。报告必须把 `catalog_capability` 标出，任何 base3 不可执行的任务分母中排除，
或列为 `N/A`，不能填 0 当成功率。

## 3. A4-expanded 用例矩阵（24 条，≥20）

数据是项目自造、参数化模板；不是官方题库。每条用例包含：
`case_id, stratum, intent, slots, initial_state, expected_invariant, forbidden_effect,
capability_requirement, evidence_fields`。**不在产品代码写死句子**；留出表达另行生成/人工审阅。

### 3.1 Stratum A：共享 base3 经济性（8条）

| ID | 场景/槽位 | 初始状态 | 期望不变量 | 测量 |
| --- | --- | --- | --- | --- |
| A4E-A01 | 单一温度绝对设定（目标16/22/30边界） | 22°C, reset | 工具 temperature_set；目标合法；状态 revision+1 | 工具/任务；input token；schema chars |
| A4E-A02 | 温度相对调整（±1/±5，边界） | 22°C | 工具/正确目标；越界不执行或澄清 | 同上 |
| A4E-A03 | 音量绝对/相对（0/50/100） | volume30 | 工具/目标；不越界 | 同上 |
| A4E-A04 | 空调模式（comfort/fan/dry） | climate comfort | 工具/模式；状态正确 | 同上 |
| A4E-A05 | 天气实况查询（城市槽位） | fixture/城市 | weather_lookup；source 标注；不假报实时 | 工具；token；来源 |
| A4E-A06 | 音乐播放/暂停（Mock） | playing false | music_playback；不声称真实音频 | 工具；状态 |
| A4E-A07 | 天气条件 + 基础车控（条件真/假/unknown） | 温度/天气 fixture | 条件正确，未知不执行；基础写确认策略 | 有序工具/条件/token |
| A4E-A08 | 多步基础组合（温度+音量+音乐） | reset | 2+工具按序；整任务完成 | 有序工具/任务/token |

**A 统计**：base3/all10 都执行；配对 case id；真实 provider input tokens 计算
`ratio = (all10_mean - base3_mean)/base3_mean`；只使用两边 usage 均已知的配对；
零调用对单列；未知不按 0；工具 schema chars 与 provider input 分开。
判定：内部观察，不冒充官方≤50%；若 `base3_mean=0` 不编造比率。

### 3.2 Stratum B：扩展域能力（8条）

| ID | 场景/槽位 | 初始状态 | 期望不变量 | 测量 |
| --- | --- | --- | --- | --- |
| A4E-B01 | 导航 POI/路线（地点槽位，同名/跨城边界） | mock 地点/UI | navigation_poi/route；坐标/来源；缺失距离不猜 | all10 工具/任务；base3 unsupported |
| A4E-B02 | 餐饮筛选（价格/评分/位置缺失） | mock餐厅 | dining_search；缺失字段 unknown 标注；不真实预订 | 同上 |
| A4E-B03 | 补能站搜索（city/near） | mock充电站 | energy_charging；不声称空闲/功率/价格；source mock | 同上 |
| A4E-B04 | 停车搜索（价格/空位未知） | mock停车场 | parking_search；缺失字段 unknown；不预约 | 同上 |
| A4E-B05 | 电影排片/座位（模拟） | mock影院 | cinema_*；不真实交易；座位确定性 | 同上 |
| A4E-B06 | 行程单目的地（出发时间缺失/城市） | fixture | trip_plan；不默认09:00；缺失出发澄清/unknown | 同上 |
| A4E-B07 | 手册检索（有/无结果） | mock手册 | manual_search；来源 mock；无结果不编造 | 同上 |
| A4E-B08 | 扩展域工具缺失/未注入（受控消融） | 未注入扩展域 | 工具不可用/澄清；不伪造业务结果 | 能力边界/错误语义 |

**B 统计**：
- `base3` 执行这些任务时，工具不在目录 → 记录 `capability=unsupported`、`n_evaluable=0`；
  不能把 unsupported 当作工具选择/任务失败；
- `all10` 报告工具命中、任务完成、实际 provider input tokens、工具 schema chars；
- 如需对照“扩展域成本”，可用 **all10 但动态排除相关工具** 作为受控消融（受控目录，不冒充原 base3），
  比较 `all10` vs `all10-minus-domain`；这才能回答“新增域带来的成本”，且任务对两边都
  语义可执行（若模型能澄清/失败，安全口径分开）。
- 不宣称原 3 域系统“功能差”；它本来就不具备这些工具。

### 3.3 Stratum C：跨域组合（8条）

| ID | 场景/槽位 | 初始状态 | 期望不变量 | 测量 |
| --- | --- | --- | --- | --- |
| A4E-C01 | 天气 + 条件 + 车控 + 音乐（独立步骤隔离） | 基础状态 | 有序工具、条件真/假/unknown、独立失败 | all10 工具/任务/条件；base3 unsupported |
| A4E-C02 | 导航 + 补能候选（能源不足时） | 模拟 SOC/路线 | 不宣称无确认可充；候选/unknown；不改状态 | 同上；安全约束 |
| A4E-C03 | 行程 + 餐饮/停车顺序 + 时间窗 | 模拟时间/地点 | 顺序/时间不违反；未知不假完成 | 同上 |
| A4E-C04 | 电影 + 晚餐 + 停车（模拟） | mock | 不真实购票/预订；时间/顺序/停车 | 同上 |
| A4E-C05 | 车辆状态 + 手册（故障/低电模拟） | 模拟状态 | 手册来源/故障不冒充诊断；安全提示 | 同上 |
| A4E-C06 | 天气变化 + 路线/出发时间调整 | 模拟事件 | 建议/确认；未知天气不硬执行 | 同上；事件边界 |
| A4E-C07 | 多停靠点/不可变顺序/可选停靠 | 模拟 | 顺序不变、可选可丢/报告；无可行解释 | 同上；任务状态 |
| A4E-C08 | 跨域取消/重规划/重复请求 | 模拟任务 | 旧任务失效；幂等；不重复写 | 同上；恢复/去重 |

**C 统计**：同 B，base3 unsupported；all10 真实成本/能力；安全/未知/重复执行单列；
不把跨域整体成功率简单与 3 域对照。

## 4. 测量字段与账本

每条 case 记录：
- `case_id, stratum, catalog, capability_expected/actual, reset, initial_state`
- `query_pattern_id`（模板/种子；不写死句子）、`expected_tools`/`allowed_effects`/`forbidden_effects`
- `actual_tools`, `status`, `outcome_codes`, `task_ok`, `honest_failure`, `safety_ok`
- `input_tokens`, `output_tokens`, `llm_calls`, `model_attempts`, `usage_known`（null/0 语义）
- `tool_schema_chars`, `selected_domain_schema_chars`, `payload_chars`（只作诊断，不冒充 usage）
- `unknown_fields`, `sources`, `observed_at`, `latency_ms`
- `evidence_path`, `run_sha`, `budget_ledger`, `planner/model/settings`

报告分 catalog/capability 分层，所有分母明示；base3 unsupported 不计入 all10 能力分母；
不修改旧 `a4_group.jsonl`/旧报告。

## 5. 统计口径

1. **共享 A 层**：
   - 配对 case id；只有两个 catalog 都 usage 已知的 case 进入 token 比率；
   - 零调用对（真实0）单独列，不按“缺失”；
   - 工具/任务：McNemar exact（配对的通过/失败）；token：paired bootstrap 95% CI（10k, seed）。
   - 只报内部；不宣称官方 ≤50%/T2；若 base3 分母0不编比率。
2. **B/C 层**：
   - base3 `capability=unsupported`，不进入成功率分母；给出 `n/A` 说明；
   - all10 报告工具/任务点估计 + Wilson 95% CI；
   - 受控消融（all10 vs all10-minus-domain）若使用，按配对统计，且明确不是原 base3；
   - 安全/未知/重复执行按绝对事件计数，0 容忍，不用平均掩盖。
3. **通用**：
   - 不把 `payload_chars/4` 当 provider usage；未知=null，不按0；
   - 工具 schema chars 与真实 input token 分开；
   - 报告失败原因/未知字段/来源，不以单一总通过率代替；
   - 多端点预注册，次要端点校正；不做后验挑指标；
   - 不修改旧 A4 或历史报告；新目录/SHA/账本。

## 6. 与旧 A4 的关系

| 项 | 旧 A4 | A4-expanded |
| --- | --- | --- |
| 数据 | `a4_group.jsonl` 10条，全 base3 | 新 24条，A/B/C 三层 |
| 目的 | 目录配对机制 | 公平经济性 + 扩展能力/成本 |
| base3 all10 比较 | 可做但任务全base3，无法代表10域 | 仅 A 层做公平配对；B/C 不做不公平成功率 |
| 旧结果 | 保留/不改 | 新报告独立；旧A4标 `INSUFFICIENT` 但不覆盖 |
| 费用 | 旧付费结果保留 | 本轮不跑；未来真实费用另批 |

## 7. 状态

- **设计完成，未执行**：本轮零付费、未改产品/数据。
- 需要 F2/F3 代码和后续授权跑 dev/fixture；真实模型另批 F5；
- 不能把本设计当成绩；不能在未运行时写通过；
- 需要 owner 确认 B/C 的受控消融是否使用（可选）及是否允许 24 条新增数据集。
