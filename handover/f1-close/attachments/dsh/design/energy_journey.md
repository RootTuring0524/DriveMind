# DriveJourney：能源感知综合出行算法设计

> F1 只做算法研究、离线原型和公共契约反馈。未授权正式业务代码修改；
> 本设计不是量产级续航预测，也没有真实车辆/CAN/ECU 数据。
> 外部产品调研仅作方向，不作为本项目实测结论。

## 1. 目标与边界

DriveJourney 要回答四类问题：

1. 当前车辆能否到达目的地（以及安全余量是多少）？
2. 如果不能直达，哪些补能候选真正可达、需要补多少、要多久、费用是否可信？
3. 如何把导航、天气、餐饮、补能、停车、电影等组合成有时序/时间窗/顺序约束的行程？
4. 行程中电量、路线、天气、延误、停靠点变化时，如何产生可解释的主动建议，
   并在用户确认后走**统一执行入口**（不直接改车辆状态、不无限调用 LLM）？

参考方向：Tesla Trip Planner 的“到达预计电量/充电停靠/到达 SOC”产品语义，
以及 EVRP 研究中“能耗并非仅由距离决定”的结论。DriveMind 只实现可解释的工程简化模型，
明确模拟参数和误差，不宣称与车厂量产算法等价。

参考：[Tesla 车主手册 Trip Planner / 预计电量](https://www.tesla.com/ownersmanual/2012_2020_models/zh_hk_us/Owners_Manual.pdf#30#52#30)、
[EVRP survey](https://www.tandfonline.com/doi/full/10.1080/21693277.2026.2728787)。

### 1.1 行业功能映射（公开产品/研究的方向性对比，非本项目实测）

| 业界能力方向 | 公开描述/研究要点 | DriveMind 决赛取舍 |
| --- | --- | --- |
| Tesla Trip Planner / 到达电量 | 导航预测到达剩余电量、必要时规划充电停靠、显示充电时间；支持设定到达电量（不同车型/版本细节可能不同） | 采用“到达 SOC/安全余量/补能候选/充电时间”语义；只做模拟车参数+公开路线，标估算 |
| 主机厂智能导航/主动补能 | 低电量提醒、沿途充电推荐、行程时间/费用/偏好综合、服务可用性 | 做低电/路线不足主动事件，但**默认仅建议+确认**，不自动导航/充电；未知状态不宣称可用 |
| EVRP/电动车辆路径研究 | 能耗受载重/速度/坡度/温度等非线性影响；有硬 SOC/时间窗/充电约束 | 采用线性距离+温度因子的可解释基线，显式误差/限制；保留未来非线性模型扩展位 |
| 充电数据生态（如 OCM/OCPI 方向） | 连接器/功率/可用状态需要可靠数据源，缺失应 unknown | 高德不返回时保持 unknown；不接未授权数据/不编造；mock 仅演示 |
| 车厂量产续航预测 | 依赖真实车辆/电池/路况/驾驶数据与标定 | **明确不做**：没有真实车辆/CAN/电池数据；不宣称量产级预测 |

因此本方案的核心不是“复刻 Tesla 算法”，而是把**可解释的能源约束、候选评分、
时间/顺序/未知处理、主动事件安全边界**做对；这是业务完整性与可信度优先的选择。

## 2. 数据来源分层（必须先分清）

| 数据 | 来源 | 真实性 | 用途 | 未知处理 |
| --- | --- | --- | --- | --- |
| 电池可用容量 `capacity_kwh` | 模拟车辆参数/fixture | 模拟 | 能量计算 | None=未知，不能算续航 |
| 当前 SOC `soc_pct` | 模拟车辆状态/模拟事件 | 模拟 | 可达性 | None=未知；不猜 0/100 |
| 百公里能耗 `consumption_kwh_per_100km` | 模拟基础参数（可含温度修正） | 模拟 | 能耗估算 | None=未知 |
| 安全余量 `reserve_soc_pct` | 用户/车辆策略 | 模拟策略 | 硬约束 | 未知则用明确默认并显示 |
| 路线距离/时间/geometry | 高德驾车（live）或模拟路线 | 真实/模拟分别标注 | 路程/时间基础 | 无路线=未知，不伪造 |
| 站点名称/地址/位置 | 高德 POI（live）或 fixture | 真实/模拟分别标注 | 候选 | 无坐标=不可用于路线 |
| 站点空闲/功率/价格/接口 | 高德可能不返回；fixture 仅 mock | **live 多数未知** | 充电时间/费用/可用性 | None=未知；不能补造 |
| 天气/温度 | 高德实况或 mock | 真实/mock | 能耗修正、安全提示 | 无观测时间=时效未知 |
| 预计能耗/到达 SOC/续航/补能时间/费用/评分 | 本算法计算 | **估算** | 决策辅助 | 输入缺失→unknown，不给假值 |

**能源参数（容量/能耗/SOC）是模拟车辆参数；路线来自地图服务；到达电量/续航是算法估算。**
三者不得混为一谈，UI/报告必须分别标注。

## 3. 能源模型

### 3.1 标记与公式

输入：
- `C`：usable capacity kWh（模拟）
- `soc0`：当前 SOC %
- `q`：基础能耗 kWh/100km（模拟）
- `r`：安全余量 SOC %
- `d`：路线距离 km（真实 AMap 或明确模拟）
- `f`：能耗修正因子（温度/驾驶/道路；算法估算，默认1，保守上界 `f_hi`）

```
usable_kwh      = C * soc0 / 100
reserve_kwh     = C * r / 100
energy_leg_kwh  = d * q / 100 * f
arrival_soc_pct = (usable_kwh - energy_leg_kwh) / C * 100
reachable       = arrival_soc_pct >= r
margin_kwh      = usable_kwh - energy_leg_kwh - reserve_kwh
range_km        = max(0, (usable_kwh - reserve_kwh) / q * 100)
```

- 到达 SOC 不 clamp 到 0；负值/低于 reserve 必须保留为不可达证据。
- 恰好 `arrival_soc == r` 时安全余量为 0，应判定“恰好可达/无余量”，不是“有余量”。
- 续航 `range_km` 是**到安全余量耗尽的距离**，不是表显 0% 的最大距离；UI 必须说明。
- 若任一必要输入未知：`status=unknown`, `feasible=None`, `reason`，禁止输出数值/假通过。
- 保守规划用 `f_hi`（例如 1.18）判断可达；展示期望值用 `f0`（1.0），二者分开。
- 温度修正（原型示例，需标定/可配置）：<0°C 1.20，<8°C 1.12，>32°C 1.10，否则1.0。
  这只是模拟假设，不来自真实车型标定。

### 3.2 误差边界与假设

- 本模型为**线性距离 + 温度经验因子**；不建模坡度、风阻、载重、轮胎、驾驶风格、
  道路拥堵/车速非线性、空调功率、电池温度/老化、再生制动。误差带设计为 **±18%**
  （原型常量 `MODEL_ERROR_BAND=0.18`），必须通过后续仿真标定/车队数据校准；不得当作量产精度。
- 高德 route 的 distance/duration 是当前路径结果，没有实时交通保证/到达时间承诺；
  路线缺失/超时→unknown，不用 mock 冒充。
- 能耗参数/SOC 是模拟；不能将 UI 数值表述为“真实车辆剩余电量”。
- 温度因子只用于能耗估算，不能推断电池健康/安全。

### 3.3 服务层输出

建议类型化输出（详见 `contract/feedback.md`）：

```
EnergyEstimate:
  status: estimated|unknown
  feasible: bool|null
  distance_km, energy_needed_kwh, arrival_soc_pct,
  range_km_before, margin_kwh, reserve_soc_pct,
  assumptions[], warnings[], source/trace, model/version, error_band
```

不允许：`input_tokens`/usage 之外的字段用 0 表未知；`feasible=false` 但 UI 显示“可达”。

## 4. 补能站筛选

### 4.1 候选字段与未知语义

```
ChargingStationCandidate:
  id, name, location, address
  detour_km, drive_minutes              # 由路线计算；缺失=unknown
  energy_to_station_kwh                 # 由当前状态/路线计算；缺失=unknown
  energy_station_to_next_kwh
  availability: available|unavailable|unknown   # 高德通常 unknown
  power_kw, price_cny_per_kwh           # 高德通常 unknown；不得补造
  connector: str|null
  source/provider/observed_at/valid_until
  remaining_drive_minutes
```

- **高德没有返回空闲/功率/价格/接口时，全部 `unknown`**；不能把“找到了充电站 POI”
  说成“可立即充电/有桩/免费/低价”。
- `mock` fixture 的完整字段只用于 contest/dev 演示，必须 `source=mock` 展示。

### 4.2 硬约束（先过滤）

1. 能到站且有安全余量：`E_usable - E_to_station >= E_reserve`；
2. 能完成下一段：`E_at_station + charge >= E_next + E_reserve`；
3. 绕行 ≤ 用户上限；
4. 接口兼容（若已知）；不允许接口时拒绝；
5. 到达/充电后满足后续时间窗；
6. 用户明确“必须可立即充电/必须知道价格”时，unknown 候选不能算满足；
7. 站点不可用（`availability=false`）直接拒绝。

### 4.3 补能需求/时间/费用

```
E_at_station = E_usable - E_to_station
E_required   = E_station_to_next + E_reserve
charge_need  = max(0, E_required - E_at_station)
charge_min   = charge_need / power_kw * 60        # power 已知才有值
cost         = charge_need * price_per_kwh         # price 已知才有值
target_soc   = E_required / C * 100
```

- power 未知：`charge_minutes=null`，计划可标 `unknown`，不能给出“10分钟充满”；
- price 未知：`cost=null`，不能按 0 元/最低价排序；
- 站点可用状态未知：`requires_confirmation=true`，不能承诺“到店即充”。

### 4.4 多候选归一化评分

先硬过滤，再对可行/允许 unknown 候选归一化：

```
norm(x) = (x - min_known) / (max_known - min_known)      # 越小越好用正向
score = w_time*norm(drive_min)
      + w_detour*norm(detour_km)
      + w_price*norm(price)          # 价格未知=最差/惩罚，不按0
      + w_energy*norm(charge_min)
      + w_risk*risk                  # 可用 unknown=高风险
      + w_pref*user_preference_penalty
```

- 默认权重示例（可配置）：时间0.30、绕行0.25、价格0.20、风险0.20、偏好0.05；
  **权重/归一化范围必须冻结并测试**，不能模型临时编。
- 同分用稳定 ID 排序，保证复现。
- 偏好模式：`fastest/cheapest/least_detour/safest/balanced`；用户冲突时展示 Pareto/解释，
  不偷偷改变权重。
- 输出每个候选的 score components/unknowns，支持审计；不只给一个黑盒排序。
- 若没有 known 可确认候选，但有 unknown 候选：可给“待确认候选”但必须
  `requires_confirmation=true`，并说明不能保证可用；不能宣称已规划成功充电。

### 4.5 无可行方案

明确原因类别（不是泛化失败）：
- `energy_insufficient_no_station`（无可达站）；
- `station_availability_unknown_strict`（严格模式缺可用状态）；
- `time_window_violation`（补能太久/绕行导致超时）；
- `no_route`（地图失败/缺路线）；
- `unknown_energy_parameters`（容量/能耗/SOC未知）。
返回候选失败证据、可选替代（直达/缩短停靠/换站/放宽条件），由用户确认。

## 5. 综合行程规划（Journey Planner）

### 5.1 输入

```
JourneyRequest:
  origin: resolved place / current position source
  destinations/stops: [{id,name,place,required,order,arrive_by,dwell_min,services}]
  depart_at: local time | null        # 不再固定 09:00
  arrive_by: local time | null
  fixed_order: bool
  optional_stop_policy: drop/insert/ask
  max_detour_km, max_total_min
  preferences: fastest|cheapest|least_detour|safest|balanced
  energy: EnergyState (from Vehicle)
  reserve_soc_pct
  require_known_station_availability: bool
```

时间使用带时区的本地时刻；跨午夜/多日保留日期，不把 `09:00` 作为默认。

### 5.2 算法（有界、可解释）

1. **校验**：origin/destination 已解析；路线距离/时间可得；SOC/容量/能耗已知；出发/到达
   时间一致（depart≤arrive；跨日处理）。缺失→clarify/unknown，不猜。
2. **顺序生成**：
   - fixed_order：按用户顺序；
   - optional：只在最多5个停靠点的规模内做有界排列/插入（不搞无界 TSP）；
   - required 停靠点的相对顺序不可变；可选点可丢/后移，需报告。
3. **逐段评估**：
   - 对每段调用路线（真实 AMap 或明确的模拟 route 层）得到 distance/duration/geometry；
   - 计算到达时间、停留、能耗/arrival SOC；
   - 能源不足：对该段候选站硬过滤+评分，插入补能停靠；重新计算后续时间/能量；
   - 时间窗：到达/离开超过 `arrive_by` 或营业时间（若可信）则拒绝；
   - 任何未知输入→unknown，不伪造。
4. **方案评分**：总时间、绕行、可信费用、最低安全余量、用户偏好、未知惩罚；
   保留可行候选/替代，选择最优；没有可行方案时返回**所有约束**和替代建议。
5. **动态重规划**：事件（SOC下降/路线不足/站点不可用/天气/延误/新增停靠/地图失败/
   用户目标变更）产生新请求，从当前时间/位置/SOC重算；旧任务版本作废/取消，
   幂等键防止重复执行；确认后的补能/车控走统一执行入口。
6. **多日**：按日期拆分，停留/充电跨日；不把 `days` 只用于 mock 而 live 忽略。

### 5.3 时间/顺序约束

- 用户指定出发：使用；未指定但有到达截止：可反推所需最晚出发（需路线/停留已知），
  否则明确无法确定；
- 未指定出发且无截止：可规划相对时长，但到站钟点保持 unknown；不得默认09:00；
- 停留时间：用户给出优先；无给出时用**明确估算来源**（POI 类型/显式默认），并在结果标注估算；
- 固定顺序/可选顺序；不可变访问顺序用 hard constraint；
- 时间冲突：列出哪一段/哪个停靠超时，建议缩短停留/换站/改时/放弃可选点，由用户确认。

### 5.4 失败与降级

| 情况 | 行为 |
| --- | --- |
| 路线缺失/地图失败 | `unknown/partial`；不生成假距离/假时间；可重试/建议稍后再试 |
| 能耗参数未知 | 不判定可达；要求补充/切换模拟参数 |
| 站点可用状态未知 | 可展示候选但需确认，不承诺可充 |
| 无可行补能 | 解释硬约束，给替代（直达若可、缩短停留、放宽绕行/余量） |
| 天气/营业时间未知 | 不用于硬否决；提示未知，避免误判 |
| 用户偏好冲突 | 展示权衡（快 vs 省），不偷偷选一个 |
| 服务超时 | 单步失败隔离；保留已完成步骤/已确认动作；不无限重试/LLM 循环 |

## 6. 主动场景协同（与 `proactive_scenarios.md` 配合）

事件 → 本地规则判断 → 计算候选/影响 → **proposal（需确认/授权）** →
统一 Policy/确认 → 统一 executor 工具 → 状态/账本/UI。
禁止业务模块直接写 SOC/车辆状态；禁止事件引擎每事件调 LLM；相同 dedupe_key/cooldown 抑制。

## 7. 离线算法验证（实际结果）

实现：`algorithm/energy_journey.py`；测试：`algorithm/test_energy_journey.py`。
运行：`pytest -q`，**30 passed in 0.49s**（零 API/零费用）。

关键实际输出（`evidence/offline-algorithm-summary.json`；边界示意图 `evidence/energy-boundary.png`）：

| 场景 | 结果 |
| --- | --- |
| 80kWh/SOC80%/15kWh每100km，200km | energy=30kWh, arrival=42.5%, margin=22kWh, range_before=346.667km, feasible=true |
| 恰好安全余量（346.666…km） | arrival=15.0%, margin=0kWh, feasible=true（边界） |
| 350km（低于余量） | arrival<15%, margin<0, feasible=false（未 clamp） |
| 容量/路线/能耗未知 | status=unknown, feasible=null（不是0/假值） |
| 已知站点候选 | charge_need=8kWh, charge=9.6min, cost=9.6 CNY（50kW/1.2元） |
| 不可用/不可达/绕行超限 | 分别硬拒绝并给出 reason |
| 低SOC 200km + 候选 | 插入补能：charge_need=40kWh, 48min, 48 CNY；计划可行并带 warning |
| 低SOC 无候选 | infeasible，解释“无确认补能候选” |
| 时间冲突 | infeasible，明确预计10:00 > 截止09:00 |
| 截止时间恰好等于到达 | feasible，arrive_minute=600（等号边界） |
| 出发时间缺失 | unknown，不默认09:00 |
| 多段累计（100+200km） | energy=45kWh, arrival=23.75%, margin=7kWh（累计，不是平均） |
| 临界浮点（余量±1e-7km） | 恰好在安全余量可接受；低于1e-7km 判不可行（1e-9 kWh 绝对容差） |
| 补能前恰好到站 | 到站 SOC=15%，恰好达到安全余量，feasible；再多1e-6kWh 拒绝 |
| 补能后下一段 | charge_need=18kWh, target=90%, 21.6min（50kW）；满足下一段+余量 |
| 未知功率/价格/空位 | 功率未知→charge_minutes=null；价格未知→cost=null；可用未知→unknown/需确认；不按0/免费 |
| 候选去重 | 同一 station id+leg 保留首次，不合并未知为已知；重复事件不重复提案 |
| 可选停靠点 | 有界/确定性顺序，重复运行同结果 |
| 事件 | low_soc/shortfall/map_failure 产生3个需确认 proposal；去重/冷却生效；无车辆写入 |

**误差说明**：`MODEL_ERROR_BAND=0.18`（±18%）是**未经过真实车辆校准的设计假设**，不是统计置信区间，
也不是真实车队误差；本轮的测试只验证公式/边界/未知语义，不是实际续航精度。温度因子/线性模型同属假设。

**限制**：上述数据是自造合成 route/candidate；线性模型未经过真实车队/地图交通验证；
测试验证的是边界/语义/可复现性，不是实际车型续航精度。正式实现需要 AMap mock transport
的字段级测试（不调用付费），再另批获授权做真实验收。

## 8. 实现/测试阶段（等待授权）

- F2：契约冻结后实现 `EnergyState/EnergyEstimate` 纯函数 + 单元/属性测试（不调用真实 API）；
- F2/F3：地图 route adapter mock；候选评分；行程约束；事件 proposal（不直接执行）；
- F3：trip.py 接入 typed RouteLeg/JourneyPlan，替换固定09:00，保留 V3 输出兼容；
- 联调：前端任务中心/地图/车辆能源面板；A2/A4 回归；无真实交易/无真实车控。
- 验收（另授权）：真实 AMap 路线字段、真实 DeepSeek 场景、ZCode Windows A5；官方阈值未知。
