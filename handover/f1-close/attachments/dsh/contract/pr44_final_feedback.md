# PR #44（Codex F1 核心候选）最终契约反馈

> 审查对象：`candidate/f1-core` @ `7cfe7ac2357792190dda9071c5baa73d1cb434a3`
> 父提交/F0：`b32fcb3931aca8c7895ef780a9e629a1f3172e6c`
> PR：https://github.com/RootTuring0524/DriveMind/pull/44 （base `integration/v4-final`，未合并）
> 审查方式：实际 fetch 候选到独立 detached worktree，读取源码/类型/测试；**未改候选、未调用任何真实服务、未合并**。
> 本反馈供 Codex/总控使用；不是正式冻结决定。

## 0. 独立零费用验证（实际执行）

| 验证 | 实际结果 | 证据 |
| --- | --- | --- |
| 候选 Python 全量测试（Windows 默认 locale，未设 PYTHONUTF8） | **651 passed / 3 failed**；3 个失败均为 `Path.read_text()` 使用 locale/GBK 读取 UTF-8 ledger/journal 的 `UnicodeDecodeError`，不是业务断言失败 | `evidence/pr44-pytest.txt` |
| 候选 Python 全量测试（`PYTHONUTF8=1`，等价 UTF-8 环境） | **654 passed, 1 warning, 62.94s**；与 Codex `handover/f1-core.md` 的 Linux 记录一致 | `evidence/pr44-pytest-utf8.txt` |
| 契约边界 probe（仅 import 候选 Pydantic；无 API） | 见下；发现 per-stop 截止时间与 charging unknown 未在 `JourneyPlan` 校验中闭合 | `evidence/pr44-contract-probe.json`、`contract/pr44_probe.py` |

**结论**：候选在 UTF-8 环境下 654 测试通过，核心治理方向与我们的 F1 边界基本一致；但 Windows 默认 locale
下 3 个测试失败暴露测试/读取编码未显式 UTF-8，正式 Windows 验收前必须修复（测试或读取路径；
产品 JSONL 写入本身；不是“候选整体崩溃”）。这是本轮发现的新问题，不属于 87 项原审计清单。

## 1. 12 项逐项对照

状态：`已满足` / `部分满足` / `缺失` / `存在冲突` / `后续业务实现`（F1 不要求全业务）。

| # | 要求 | 候选实际 | 状态 | 具体差距/证据 | 推荐 |
| ---: | --- | --- | --- | --- | --- |
| 1 | **Vehicle 与 VehicleTelemetry 的统一性** | `Vehicle` 仍是 V3 四字段（`revision/temperature_c/volume/climate/playing`）；新增 `VehicleTelemetry`（observed/source/soc/capacity/consumption/motion/speed/position），`ScenarioSnapshot` 同时返回 `vehicle` 和 `latest.telemetry` | **部分满足 / 潜在冲突** | `contracts_v4.py:24-40`、`state.py:12-35`；能量字段只存在于 telemetry，不在 canonical `Vehicle`；无“何时 telemetry 成为权威”的规则 | 保留 `Vehicle` 为唯一可写状态；明确 `VehicleTelemetry` 是**只读观测投影**而非第二可变状态；在 `ScenarioSnapshot` 明确定义 energy authority（建议：`Vehicle` 仍权威控制状态，telemetry 只提供带 `sequence/observed_at` 的观测；Journey 必须引用具体 telemetry 版本，不 fallback） |
| 2 | **主副驾温控及后续车辆状态扩展** | `ScenarioRule` 只允许 `set_temperature`/`adjust_temperature`，`ActionPolicy.fields` 只有旧 4 字段；`Vehicle` 无副驾/AC/风量/座椅/车窗/氛围灯 | **F1 缺失（后续业务实现）** | `contracts_v4.py:77-116`、`policy.py:7-22`；`ScenarioHub.register` 只接受 owner=driver | F1 可保持最小温度闭环；**F2/W04 必须**给 `Vehicle` 扩展字段（建议平铺兼容：`passenger_temperature_c`、`ac_on`、`fan_level`、`air_circulation`、`seat_heat_*`、`seat_vent_*`、`window_*_pct`、`ambient_*`、`battery_*`、`soc_pct`、`consumption_*`、`drive_state`、`speed_kph`、`location`），并同步 `ActionPolicy`/Recovery/Memory；不要让业务另建状态 |
| 3 | **SOC、电池容量、能耗及续航** | telemetry 有 `soc_pct`（0–100%）、`capacity_kwh`（kWh, >0）、`consumption_kwh_per_100km`（kWh/100km, >0）；**无 range_km、reserve_soc_pct、EnergyEstimate**；`JourneyPlan.reserve_pct` 有 | **部分满足** | `contracts_v4.py:24-40,203-228`；`JourneyCandidate.estimated_kwh/remaining_pct` 是聚合值；`Vehicle` 无 SOC | 增加派生 `EnergyEstimate`（不要写回 Vehicle）：`distance_km, energy_needed_kwh, arrival_soc_pct, range_km_before, margin_kwh, feasible, assumptions, warnings, model, error_band`；`range_km` 是派生值，不得作为第二套电池状态；明确模拟参数/地图/估算来源 |
| 4 | **JourneyPlan/JourneyCandidate/JourneyStop** | 有骨架：`JourneyStop(place_id, location: Position, dwell_s, charging, arrive_by)`；`JourneyCandidate(route: RouteItem, via, estimated_kwh, remaining_pct, violations, unknowns)`；`JourneyPlan(plan_id/session/vehicle_revision/telemetry_sequence/depart_at/arrive_by/reserve_pct/required_stops/candidates/selected_id)` | **部分满足** | `contracts_v4.py:182-228`；无 per-leg route/energy、无 station 功率/价格/绕行、无 explanation/status、无 optional/required stop 字段；`JourneyStop.charging` 只是三态枚举 | 增加 `JourneyLeg`（distance/duration/geometry/source/observed/valid）、`EnergyEstimate`、`ChargingCandidate`、`JourneyStop.required/optional/order`、`JourneyPlan.explanation/status/unknowns`；F1 可只冻结类型名/单位，F2 填充算法结果 |
| 5 | **能源模型安全余量** | `JourneyPlan.reserve_pct` 存在；`selected_id` 校验 `remaining_pct >= reserve_pct`（等号通过） | **部分满足** | `contracts_v4.py:215-228`；没有逐段/逐停靠安全余量、无浮点容差、无保守因子；`remaining_pct` 未定义由谁计算；`JourneyCandidate` 无 `arrival_soc` 每段 | 明确 `remaining_pct` 的定义/计算方/来源；逐段校验 `arrival_soc >= reserve + tolerance`；对浮点边界使用 `math.isclose`/epsilon，但**恰好等于 reserve 应允许**；保守规划用上界因子、展示用期望值；未知则不得 feasible |
| 6 | **多停靠点与顺序约束** | `JourneyStop` tuple 顺序；`required_stops` 存在；实际 `JourneyPlan` 校验通过 `iter` 检查 required_stops 是否为 via 顺序的子序列 | **部分满足** | `contracts_v4.py:203-228`；probe：`required A,B via A,B` 接受，`required A,B via B,A` 拒绝（顺序实际有效但隐式/难读）；无 `required/optional` 字段、无停靠唯一性/重复检测、无每站 must_arrive、无 `depart_by`；`via` max12，candidates max8 | 显式字段：`JourneyStop.required: bool`、`visit_index/order`、`must_arrive_by`、`must_depart_by`；每个 required 必须恰好出现一次且按声明顺序；可选停靠点 policy（保留/丢弃/后移）；不要用 `iter` 副作用校验；`required_stops` 与 `via` 的一致性验证要写测试 |
| 7 | **时间窗口和出发时间** | `depart_at`/`arrive_by` 必填且 AwareDatetime；每站 `arrive_by` 存在；`JourneyPlan` 检查总时长 | **部分满足** | `contracts_v4.py:182-228`；probe：`arrive_by` 设在 depart 之前（但总时长仍够）**被接受**，说明每站时间窗未被验证；只有总窗口，无 no-deadline/多日/每站 depart；无当地时区/跨日策略 | 校验每站 `arrive_by >= actual_arrival`，`arrive_by` 不得早于出发；支持 `depart_at` 可选时明确 unknown/反推政策；跨午夜保留日期；F1 可先禁用 no-deadline/多日，但不能默默接受非法每站窗口 |
| 8 | **数据来源、观测时间、有效期及未知字段** | `VehicleTelemetry` 有 `observed_at/source`；`Position` 有 source/observed/accuracy；`ScenarioEvent` 有 event/sequence/revision；**`RouteItem` 无 observed/valid_until；JourneyCandidate 只有 `unknowns: tuple[Identifier]`；无通用 Provenance/UnknownField** | **部分满足** | `contracts_v4.py:17-40,182-228`、`contracts.py:142-147`；`FRESH=60s` 是代码常量，不是字段；live route/POI 无 TTL；`charging` 未知未被自动列入 unknowns（probe） | 增加通用 `Provenance`（source/provider/observed_at/valid_until/degraded/reason/unknowns）或至少给 `RouteItem`/Journey 增加 `observed_at/valid_until`；`unknowns` 用结构化 `UnknownRef(code, field, source, reason)` 而非裸 Identifier；F1 冻结 `source/observed/valid` 语义 |
| 9 | **主动事件、任务生命周期及幂等执行** | `ScenarioEvent(kind="telemetry")`；`ScenarioRule` predicates soc/motion/time；`TaskRecord` draft→active/triggered/pending/running...；`ActionConfirmation` 绑定 event/sequence/vehicle_revision/expiry；`ScenarioHub.seen` 对 rule/event/request 幂等；journal 追加 | **F1 最小垂直满足；业务扩展部分缺失** | `contracts_v4.py:43-179`、`core/scenarios.py:24-309`；`ScenarioRule.action` 仅温度 set/adjust；`ScenarioEvent` 只 telemetry；`ScenarioHub` 仅 dev/in-memory，重启拒绝旧操作；无 route/charger/weather/delay/new-stop/goal-change 事件类型 | F1 可维持最小闭环；F2/F3 需将 event kind 扩展为 union（telemetry/low_soc/route_shortfall/station/weather/delay/new_stop/map_failure/goal_change）并扩展 predicate/action 白名单；每个新事件仍需统一确认/策略；保持“未知不触发/未确认不写”；跨进程持久化需单独决策（F1-R02） |
| 10 | **高德未知补能数据的候选处理** | `JourneyStop.charging: Literal["available","unavailable","unknown"]`；无 station id/power/price/detour/availability source；`JourneyCandidate` 无候选结构 | **缺失**（变量只有枚举） | `contracts_v4.py:182-228`；probe：`charging="unknown"` 且 `unknowns=()` 时 `JourneyPlan.selected_id` **被接受**，与“未知不得当作可用/不可宣称可充”冲突；候选没有“待确认”结构 | 增加 `ChargingCandidate`（id/name/station location/detour/drive/energy_to_station/energy_to_next/availability=available|unavailable|unknown/power/price/connector/source/observed/valid）并在 JourneyStop 引用；未知必须进入 `unknowns` 或 `requires_confirmation`，不能静默选中；无 provider 字段不得补造；F1 可只定义结构，算法 F2 |
| 11 | **权威状态快照及状态版本** | `ScenarioSnapshot` 含 `vehicle/latest/tasks/traces`；`vehicle.revision`、`TaskRecord.version`、`ScenarioEvent.sequence`、`JourneyPlan.vehicle_revision/telemetry_sequence`；`Session.commit` 事务 | **部分满足** | `contracts_v4.py:140-164,271-282`、`state.py:26-35`；没有统一的 `state_version`，vehicle/telemetry/task/plan 各自版本；无 canonical energy state；`ScenarioSnapshot` 只有 latest telemetry，没有有效能量快照；`JourneyPlan` 只绑定 revision/sequence | 保留各自版本，但明确关联规则（telemetry 必须属于 vehicle revision；JourneyPlan 必须绑定实际选择的 telemetry event/sequence；过期即拒绝）；`ScenarioSnapshot` 增加 `energy_estimate` 或明确 DSH 从 latest 计算并给出 `telemetry_sequence`；不得用两个独立 SOC 源 |
| 12 | **业务服务与可信执行边界** | `Session.draft/commit`、`Executor(grant)`、`policy_for`、`ToolContext.commit_to`、隔离 Session；`ScenarioHub` 同一把锁/Executor；journal/审计；只有 policy 字段可写；场景相对温度通过 `vehicle_status` 结构化读取 | **基本满足 F1 最小安全边界** | `executor.py`、`state.py:54-83`、`policy.py`、`scenarios.py:123-309`；`policy_for` 只认识旧 4 字段，新增业务工具默认 read/read，`ActionPolicy.scenario` 只 temperature_set；测试证明只读工具越权/模型写入被拒；无任意插件沙箱（其说明是可信代码，不是安全沙箱） | 保留 grant/隔离/commit 复检；**每增加业务写工具必须同时更新 `ActionPolicy`/字段白名单**；不要允许业务模块直接改 `Session`；未来 passenger/AC/energy 策略需能表达作用域/前置状态；F1 冻结该扩展机制，不能假称业务工具已可写 |

## 2. 契约冲突/风险（需要 Codex 明确）

### C-01 VehicleTelemetry 不是 canonical energy state
- 现状：canonical `Vehicle` 无 SOC/容量/能耗；`VehicleTelemetry` 是观测，`ScenarioSnapshot.latest` 只有一个最新事件。
- 风险：DriveJourney 若直接读 `latest.telemetry`，没有“哪个版本是权威/是否过期/是否用于规划”的规则；
  未来两个消费方可能各自缓存 SOC，形成第二状态。
- 推荐：在 F1 冻结以下二选一，并写进 handover/生成类型：
  - A（推荐，兼容）：`Vehicle` 仍唯一可写控制状态；`VehicleTelemetry` 只读观测；`ScenarioSnapshot` 增加
    `energy: EnergyState | None`（由最新 telemetry + 40–60s 有效期计算，带 `source/observed_at/sequence/unknowns`），
    Journey 使用该快照；禁止业务模块自行保存 SOC。
  - B：扩展 `Vehicle` 加入 SOC/容量/能耗/position，telemetry 仅外部观测；这会影响 V3 `Vehicle`、undo/记忆和 A4，需明确迁移。
- **本轮建议 A**，因为 F1 尚未授权改旧 Vehicle；但必须把 A 写成契约，而不是口头约定。

### C-02 JourneyStop/JourneyCandidate 不足以承载真实 DriveJourney
- 缺失：per-leg route/energy、charging station data、per-stop deadline validation、optional stops、explanation/unknown details。
- 推荐最小补字段（F1 类型骨架即可，F2 算法填充）：
  ```python
  class JourneyLeg(Wire):
      origin: Position; destination: Position
      route: RouteItem | None
      distance_m: int | None; duration_s: int | None
      energy_estimate: EnergyEstimate | None
      observed_at: AwareDatetime | None; valid_until: AwareDatetime | None
  class JourneyStop(Wire):
      place_id: Identifier
      location: Position
      required: bool = True
      visit_index: int | None = None
      dwell_s: Revision
      arrive_by: AwareDatetime | None
      depart_by: AwareDatetime | None
      charging: ChargingStationRef | None
  class JourneyCandidate(Wire):
      route: RouteItem
      legs: tuple[JourneyLeg, ...] = ()
      energy: EnergyEstimate | None
      remaining_pct: Percent | None
      violations: tuple[Violation, ...] = ()
      unknowns: tuple[UnknownRef, ...] = ()
      explanation: str | None = None
  ```
  `JourneyPlan` 增加 `status/feasible/explanation/unknowns/selected_id` 的明确语义；保留 V3 `RouteItem`。

### C-03 未知充电状态的硬约束
- probe 证明：`charging="unknown"` 且 `unknowns=()` 时 selected 仍被接受。
- 推荐：`JourneyPlan` 校验时，若任何 via 的 `charging` 为 `unknown` 或候选有未知字段，必须：
  (a) `violations`/`unknowns` 非空，且 selected 不得通过；或
  (b) 明确 `requires_confirmation=True`（F1 无该字段，建议加）。
  仅仅有枚举 `unknown` 不等于安全；必须让“未知”影响可行/选中。

### C-04 每站时间窗未校验
- probe 证明：`arrive_by` 早于出发仍被 selected。
- 推荐：`JourneyPlan` 校验每个 via 的 `arrive_by >= 到达时间`、`depart_by >= 离开时间`，
  并检查出发/到达与总窗口；仅有总时长不够。F1 无真实算法时可要求 DSH 填 `arrival`，或暂时禁止
  `selected_id` 非空并只返回 draft；不能静默接受非法窗口。

### C-05 `required_stops` 校验隐式且只覆盖顺序子序列
- 现状代码用 `stops = iter(...); any(place not in stops for place in required_stops)`，依赖迭代器副作用；
  可工作但难读、难测、未验证重复/可选/数量。
- 推荐：显式 `via_order = [s.place_id...]`；校验：
  - 每个 required 恰好出现一次；
  - required 的出现顺序严格按 `required_stops`；
  - 重复 place_id 拒绝；
  - optional 不允许出现在 required_stops；提供 `optional_policy`。
  这些 F1 可先加测试/文档，F2 再实现 optional 算法。

### C-06 Windows UTF-8 测试可移植性
- 独立 Windows 默认 locale：3 个测试失败，全部 `Path.read_text()` 无 `encoding`，文件实际 UTF-8 被 GBK 解码；
  `PYTHONUTF8=1` 后 654 通过。
- 影响：候选 handover 的“654 passed”是 Linux/UTF-8；最终 Windows 干净目录验收可能失败；
  产品运行写 JSONL 的编码策略也需明确（建议所有证据/账本读写显式 `encoding="utf-8"`）。
- 建议 Codex 在测试和读取路径显式 UTF-8，不要依赖 locale；在 Windows CI/本地验收复跑。
- 这不是“业务功能失败”，但不满足最终 Windows 可复现证据。

### C-07 `ToolResult.temperature_c` 的兼容性
- 候选在 V3 `ToolResult` 增加可选 `temperature_c`，用于相对温度确认读取；旧客户端可忽略，V3 schema 仍 mostly additive。
- 风险：未来不要为其他业务继续往 `ToolResult` 加业务专用标量；应使用 typed result/provenance/energy；
  否则 `ToolResult` 漂移、TS/评测口径膨胀。
- 推荐：保留这次必要字段，但在 V4 契约中新增通用 `data/provenance`，后续业务不要逐字段扩展。

### C-08 事件/动作范围
- 当前 `ScenarioEvent.kind` 仅 telemetry，`ScenarioRule.action` 仅温度；F1 最小垂直闭环成立，
  不能声称“主动场景业务已全部支持”。主动补能/路线不足/天气/延误/新增停靠等都需要扩展。
- 推荐在 `handover/f1-core.md`/契约中把“F1 支持：telemetry+温度”与“后续：其他事件/动作”明确分开，
  避免总控/ZCode 误以为 API 已具备业务动作。

### C-09 权威/持久化
- `ScenarioHub` 任务/去重/令牌均在内存，重启丢弃并拒绝旧操作；journal 不能作为权威跨进程恢复。
  与 F1-R02 一致；若决赛要求刷新/重启连续任务，需要单独授权持久化设计（原子/身份/保留期）。
- 推荐现在不擅自加 SQLite；F2/F3 若需要，先提方案。

## 3. 对 F1 冻结的建议

**建议 F1 冻结（即使 F2 才实现）**：
1. `VehicleTelemetry` 的 read-only 定位 + canonical `Vehicle` 关系/energy authority（C-01）；
2. `Provenance`/观测时间/有效期/`UnknownRef` 最小字段（C-03/C-04/C-08）；
3. `JourneyStop` 的 required/optional/arrive_by/depart_by/charging ref；`JourneyLeg`/`EnergyEstimate`/`ChargingCandidate` 名称与单位；
4. `JourneyPlan.selected_id` 的硬约束（每站时间窗、未知不可选、required 唯一/顺序）；
5. `ActionPolicy` 扩展机制：新业务写工具必须声明 fields/scope/preconditions；新工具默认拒绝；
6. UTF-8 读写/Windows 验收口径；
7. 事件类型/动作扩展的 union 命名（即使 F1 先只实现 telemetry）。

**可留 F2/F3**：完整 Vehicle 舒适/车窗/氛围灯字段、真实 AMap 路线/充电数据接入、
实际能耗算法/多候选评分、跨进程持久化、完整 UI 任务中心。

## 4. 需 Codex 直接回复的 5 个问题

1. `Vehicle` 是否最终扩展 SOC/能耗/位置，还是 `VehicleTelemetry` 作为唯一能量观测？若是后者，
   `JourneyPlan`/业务算法从哪里取得**带版本的 canonical energy**，如何禁止各域缓存？
2. `JourneyStop.arrive_by` 是否将在 F1 校验？当前 probe 允许过去时间被 selected；若 F1 暂不算法，
   是否禁止 `selected_id` 非空，只返回 draft/candidate？
3. `charging="unknown"` 是否强制进入 `unknowns`/禁止 selected？请给出预期行为与测试。
4. `required_stops` 的重复/顺序/可选停靠语义由谁负责校验？当前隐式 iterator 是否可改为显式字段？
5. Windows 测试/账本读取是否会统一 UTF-8 并在 Windows 复跑？是否接受把此作为 F1 冻结前置条件？

## 5. 相关证据

- 候选源码：`<本机目录>\Desktop\drivemind\v4-candidate-audit`（detached，未改）
- `evidence/pr44-pytest.txt`（Windows default locale）
- `evidence/pr44-pytest-utf8.txt`（UTF-8 mode 654 passed）
- `evidence/pr44-contract-probe.json`
- `contract/pr44_probe.py`
- 原 F1 字段反馈：`contract/feedback.md`
- 87项映射：`audit/issue_backlog_mapping.md`
- 原审计/算法：`audit/ten_domains.md`、`design/energy_journey.md`、`algorithm/`

> 结论：PR #44 是**可用的 F1 最小核心骨架**，安全边界方向正确；但不能把 `JourneyPlan` 骨架当成
> DriveJourney 完成，也不能把 `VehicleTelemetry` 当成 canonical Vehicle 扩展。F1 冻结前至少修正
> Journey 时间/未知校验、明确 Vehicle/Telemetry 权威关系、统一 UTF-8；其余业务能力按 F2/F3 授权实施。
