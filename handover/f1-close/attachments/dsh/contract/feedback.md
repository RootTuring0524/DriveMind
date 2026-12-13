# 公共契约反馈（给 Codex / F1 审查）

> 这是 DSH 的业务侧字段/语义建议，**没有修改** `drivemind/contracts.py` 或生成的 TS。
> 当前契约状态为 `draft`；以下全部待 Codex/总控审查，F1 冻结前不得实施。
> 目标：保持 V3 `/api/v3/turn`、CLI/Python 评测入口、旧请求/响应兼容；新增字段可选，
> 不手写 TS 漂移；最小可测，不在 F1 完成全业务。

## 0. 契约分层建议

### A. F1 必须冻结的最小字段（否则后续服务/UI 并行会返工）

1. **来源与有效期元数据**（所有领域共用）；
2. **Vehicle 扩展的命名/单位/范围/兼容策略**（至少 P0 字段）；
3. **EnergyEstimate / RouteLeg / ChargingCandidate** 的最小结构（允许 `unknown`）；
4. **JourneyRequest 的最小时间/停靠/顺序/能源约束表达**；
5. **ScenarioEvent / TaskRecord / ActionPolicy / ActionConfirmation** 的最小状态/错误语义；
6. **结构化错误/未知原因**（不是只靠字符串 code）；
7. **生成 TypeScript 的版本/兼容规则**。

### B. 可延后到 F2/F3 的字段

预测/天气预警细分、完整设施/影厅/停车场属性、长期偏好、通知优先级细节、
复杂 provider capability、完整任务恢复持久化细节；但类型骨架应保留扩展位。

## 1. 通用来源/时效/未知（建议新增）

现有 `Source = simulator|mock|real|cache` 保留；新增：

```python
class Provenance(Wire):
    source: Source
    provider: str | None = None
    observed_at: str | None = None      # ISO8601 + offset；未知为 None
    valid_until: str | None = None      # 仅 provider/缓存能给出时
    degraded: bool = False
    degraded_reason: str | None = None
    confidence: float | None = None     # 0..1；没有可靠依据就 None
    unknown_fields: tuple[str, ...] = ()
```

- `ToolResult` 增加可选 `provenance: Provenance | None` 和 `unknowns: tuple[str, ...]`：
  旧客户端忽略；新 UI 显示“未知/降级”。
- 不建议把 `observed_at` 塞进 `attributes`（无法类型化/过期判断）。
- `source` 与 `provider` 区分：`source=real, provider=amap`；mock 不可混为 real。
- 时效规则：`observed_at`/`valid_until` 缺失时不能做安全硬决策；UI 标“未知时效”。
- 关键安全动作（充电可用/路线/价格）未知时，不能只凭 `degraded=False` 当成实时。

## 2. Vehicle 扩展（详见 design/vehicle_state.md）

### 推荐字段/类型（P0 最小）

```python
class Vehicle(Wire):
    revision: int = 0
    # V3 兼容：temperature_c 仍是主驾温度
    temperature_c: int = Field(22, ge=16, le=30, strict=True)
    passenger_temperature_c: int | None = Field(None, ge=16, le=30, strict=True)
    ac_on: bool = True
    fan_level: int = Field(3, ge=0, le=7, strict=True)      # 档位最终由 owner 冻结 0-7/0-5
    fan_auto: bool = False
    air_circulation: Literal["fresh", "recirc", "auto"] = "auto"
    seat_heat_driver: int = Field(0, ge=0, le=3, strict=True)
    seat_heat_passenger: int = Field(0, ge=0, le=3, strict=True)
    seat_vent_driver: int = Field(0, ge=0, le=3, strict=True)
    seat_vent_passenger: int = Field(0, ge=0, le=3, strict=True)
    window_fl_pct: int = Field(0, ge=0, le=100, strict=True)
    window_fr_pct: int = Field(0, ge=0, le=100, strict=True)
    window_rl_pct: int = Field(0, ge=0, le=100, strict=True)
    window_rr_pct: int = Field(0, ge=0, le=100, strict=True)
    sunroof_pct: int | None = Field(None, ge=0, le=100, strict=True)
    ambient_light_on: bool = False
    ambient_color: Literal["warm", "neutral", "cool"] = "neutral"
    ambient_brightness: int = Field(50, ge=0, le=100, strict=True)
    battery_capacity_kwh: float | None = Field(None, ge=40, le=150)
    soc_pct: float | None = Field(None, ge=0, le=100)
    consumption_kwh_per_100km: float | None = Field(None, ge=5, le=50)
    reserve_soc_pct: float = Field(15, ge=0, le=50)
    drive_state: Literal["parked", "driving", "charging", "fault"] = "parked"
    speed_kph: int = Field(0, ge=0, le=220, strict=True)
    location: Location | None = None
    vehicle_faults: tuple[VehicleFault, ...] = ()
```

- 需要 owner 冻结：`fan_level` 0–7 还是 0–5；`ac_on` 默认；`passenger_temperature_c`
  默认 None（未设置）还是 22；`sunroof_pct` 是否 P2；`ambient_color` 色板。
- `estimated_range_km` **不建议写入 Vehicle**；由 `GET /vehicle`/TurnResult 派生，
  或单独 `EnergyState` 快照，避免第二套电池状态。
- `VehicleFault`: `code, severity, source, observed_at`；只模拟，不能宣称真实诊断。
- 兼容：新增字段默认值/可选；旧 V3 JSON 仍能校验（`extra=forbid` 只影响未知*输入*，
  V3 客户端不会发送新字段；生成 TS 更新）。
- 旧 `Operation.before/after` 自动含新字段；历史/撤销仍用同一 Operation。

### `VehicleTelemetry` 的建议

- **不要**把可变车辆状态放进独立 `VehicleTelemetry` 对象（会成为第二套状态）。
- 如果 Codex 需要单独 DTO，建议 `VehicleTelemetry` 是只读快照：
  `vehicle: Vehicle` + `provenance` + `calculated_range`；不提供写接口，不独立持久化。
- 或直接 `GET /api/v3/vehicle` 返回 `VehicleSnapshot`：
  `session_id, vehicle, provenance, calculated_at`；写入仍只走 `/turn` 工具。

### 启动读取

建议 `GET /api/v3/vehicle?session_id=...`（只读；无会话可创建默认模拟车）或
`POST /api/v3/session`。若 Codex 不改 API 路由，至少 `TurnResult` 首轮前无法提供初始状态，
CAR-15 会阻塞；需要 F1 决策。

## 3. 能源/路线/补能

### 3.1 输入

```python
class EnergyInput(Wire):           # 从 Vehicle 取，不建立第二状态
    capacity_kwh: float | None
    soc_pct: float | None
    consumption_kwh_per_100km: float | None
    reserve_soc_pct: float = 15
    temperature_c: float | None = None
    source: Source = "simulator"
    observed_at: str | None = None
```

### 3.2 输出

```python
class EnergyEstimate(Wire):
    status: Literal["estimated", "unknown"]
    feasible: bool | None
    distance_km: float | None
    energy_needed_kwh: float | None
    arrival_soc_pct: float | None
    range_km_before: float | None
    margin_kwh: float | None
    reserve_soc_pct: float
    model: str
    assumptions: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    error_band_pct: float | None = None
    reason: str | None = None
```

### 3.3 路线

```python
class RouteLeg(Wire):
    origin: Location
    destination: Location
    distance_m: int | None
    duration_s: int | None
    geometry: RouteGeometry | None
    source: Source
    provider: str | None
    observed_at: str | None
    valid_until: str | None
    traffic_known: bool = False
```

`RouteLeg` 不强制每个字段有值：地图失败/路线未知时 `distance_m=None`，不得填 0。
需要 `RouteAlternative`（策略/收费/时间）时使用列表，不把第一方案当唯一真实。

### 3.4 补能候选

```python
class ChargingStationCandidate(Wire):
    id: Identifier
    name: str
    location: Location | None
    address: str | None
    detour_km: float | None
    drive_minutes: float | None
    energy_to_station_kwh: float | None
    energy_station_to_next_kwh: float | None
    availability: Literal["available", "unavailable", "unknown"] = "unknown"
    power_kw: float | None
    price_cny_per_kwh: float | None
    connector: str | None
    source: Source
    provider: str | None
    observed_at: str | None
    valid_until: str | None
    remaining_drive_minutes: float | None
```

- 高德通常给不了 availability/power/price；API 必须允许 None，UI 显示未知。
- 不能把 fixture 的 availability/price 当 live；mock 候选必须 source=mock。
- 评分/筛选结果可另定义 `ChargingPlan`（candidate + charge_need/time/cost/status/
  requires_confirmation），不要把“候选”与“已确认可充”混为一谈。

### 3.5 Journey

建议最小结构：

```python
class JourneyStop(Wire):
    id: str
    name: str
    place: Location | None
    required: bool = True
    dwell_minutes: int | None = None
    arrive_by: str | None = None       # local ISO8601
    services: tuple[Literal["dining","charging","parking","cinema","manual"], ...] = ()

class JourneyConstraints(Wire):
    depart_at: str | None = None       # 不默认09:00
    arrive_by: str | None = None
    fixed_order: bool = True
    max_detour_km: float | None = None
    max_total_minutes: int | None = None
    reserve_soc_pct: float = 15
    preference: Literal["fastest","cheapest","least_detour","safest","balanced"] = "balanced"
    require_known_station_availability: bool = False
```

`JourneyPlan` 至少包含：`feasible/status`、按序 `stops`（arrive/depart/energy/charge）、
`total_distance/time/cost`（cost 未知则 None）、`warnings/unknowns`、`explanation`、
`candidate_scores`、`route_legs`。**不要用 Plan.steps 的模型工具步骤承载整个行程**；
行程是程序数据，不是模型可任意编的 plan。

## 4. 事件/任务/策略/确认

F1 最小：

```python
class ScenarioEvent(Wire):
    id: str
    type: Literal["low_soc","route_energy_shortfall","station_unavailable","weather_change",
                  "trip_delay","new_stop","map_failure","user_goal_change"]
    session_id: UUID
    source: Source
    observed_at: str
    revision: int
    payload: dict[str, object]
    dedupe_key: str
    priority: int = 0

class ScenarioRule(Wire):
    id: str
    owner: str
    enabled: bool = True
    trigger: dict[str, object]      # typed condition 的稳定序列化
    action: str                     # 白名单 action id
    requires_confirmation: bool = True
    cooldown_s: int = 600
    valid_from: str | None = None
    valid_to: str | None = None
    max_runs: int | None = None

class TaskRecord(Wire):
    id: str
    type: str
    state: Literal["draft","pending","active","triggered","running","completed",
                   "failed","paused","cancelled","expired"]
    session_id: UUID
    owner: str
    version: int
    dedupe_key: str | None = None
    created_at: str
    updated_at: str
    proposal: dict | None = None
    confirmation_id: str | None = None
    last_error: str | None = None
```

- `ActionPolicy`：`risk, permission, allowed_states, preconditions, requires_confirmation,
  max_attempts, reversible`；任何主动写必须校验。
- `ActionConfirmation`：绑定 `session_id + action_hash + parameters_hash + state_revision +
  speaker + expires_at + used`；执行前重新读状态/版本，旧确认不可用。
- 事件与用户请求共享唯一执行入口；业务模块不能直接写车辆。
- 任务持久化：内存 vs 轻量本地文件需决策；若本地文件，要求原子追加、启动恢复、
  幂等键、崩溃后不重复执行；不得引入第二状态数据库。

## 5. 错误语义

V3 `ToolFailure` 是安全字符串 code；新接口建议增加结构化：

```python
class ErrorInfo(Wire):
    code: str                     # 稳定机器码
    category: Literal["invalid_input","unknown_data","provider_unavailable",
                      "timeout","permission_denied","unsafe","no_solution","internal"]
    message: str                  # 已有中文用户文案，不含密钥
    retriable: bool = False
    affected_step_ids: tuple[str, ...] = ()
    unknown_fields: tuple[str, ...] = ()
```

保持旧 `Outcome.code` 字符串兼容；新 `Outcome.error_info` 可选。规划/工具/未知原因分别可审计；
不能把“没有数据”当“成功 0”或“不可达”。

## 6. 兼容/生成 TS 规则

- 新字段全部可选/默认；旧 `/turn` 请求/响应不变；新路由/字段由前端按需使用。
- Pydantic `extra=forbid` 对请求保持严格；响应新增字段不应破坏旧前端。
- 生成 TS：`scripts/generate-v3-contract.py --check` 必须由 Codex 更新；不手写
  `frontend/src/v3/contracts.ts`；F1 契约与生成结果同 SHA/CI。
- 单位/枚举/字段名冻结后，新增只能加 optional/default；破坏性修改需 v4 API/显式迁移。
- `Condition` 扩展要兼容旧 `is_weather/negate`；建议新 `TypedCondition` 或 `Condition` 增加
  `kind` 可选（`weather/time/energy/task`），旧字段默认 weather。
- `ToolResult` 的 `weather` 枚举扩展（fog/thunder/sleet）是 breaking enum；建议先保留旧值 +
  `condition_detail`/`provenance`，或升版本；需 Codex 决定。
- `Vehicle` 加字段后 `TurnResult.vehicle` 变大；前端/JSONL 兼容性需测试；A4 Token 不能因
  schema 增大而悄悄恶化，需重新对照测量。

## 7. 冲突/选项与推荐

| # | 冲突 | 选项 | 优点/缺点 | 推荐 |
| --- | --- | --- | --- | --- |
| C1 | Vehicle 平铺 vs 嵌套 | 平铺可选字段 / nested climate+battery | 平铺兼容/简单但字段多；嵌套清晰但破坏性大 | 平铺，V3 兼容；F4 前不再改 |
| C2 | VehicleTelemetry 是否独立 | 独立可变实体 / 只读快照 / 复用 Vehicle | 独立易变第二状态；快照不重复但需定义 | 只读快照；权威仍是 Session.Vehicle |
| C3 | `ToolResult` 加元数据 | 加 optional provenance/unknowns / 新 Envelope | 加字段兼容但对象变大；Envelope 破坏旧消费 | 加 optional，生成 TS 同步 |
| C4 | Condition 扩展 | 改旧枚举 / 新 TypedCondition 并存 | 改旧破坏冻结；并存复杂但兼容 | 新可选 kind，旧默认 weather |
| C5 | Journey 用 Plan.steps 还是 typed 结构 | 复用 Plan / 新 JourneyPlan | Plan steps 会被模型任意编、难以约束；typed 可计算/测试 | 新 typed JourneyPlan，工具只负责执行动作 |
| C6 | Task 持久化 | 内存 / 轻量文件 / SQLite | 内存丢失；文件需原子恢复；SQLite 改变存储决策 | 先内存+可选 JSONL 原子；持久化需 owner 决策 |
| C7 | 事件 action | 任意工具 / 白名单 action id | 任意危险；白名单安全但需映射 | 白名单 action + Policy |
| C8 | 充电未知状态 | 当可用 / 排除 / 待确认 | 当可用是造假；排除太保守；待确认可透明 | 待确认；严格模式排除 |
| C9 | 时间默认 | 继续09:00 / 用户输入 / 相对时长 | 09:00 是确定缺陷；强制输入更慢；相对未知诚实 | 不默认；缺失给相对/澄清 |
| C10 | 真实 provider 数据 | 补造 / 标 unknown / 禁用 | 补造违规；禁用损失功能；unknown 安全 | 标 unknown + 安全约束 |

## 8. 各业务依赖的契约（给 Codex 的接口依赖清单）

| 业务 | 依赖字段/接口 | 备注 |
| --- | --- | --- |
| Vehicle | `Vehicle` 扩展、`GET /vehicle`、`Operation.source/undoable`、Recovery 字段、Memory STATE_FIELDS | F1 冻结命名/范围 |
| Weather | `Provenance`、condition 扩展、forecast/time、`ToolResult` 元数据 | 旧 weather enum 兼容 |
| Music | `MediaQueue/PlaybackState`、稳定 item ID、媒体优先级 | 不改变 Vehicle 唯一状态原则 |
| Navigation | LocationSource、RouteLeg/Alternative、持续 JourneyState | origin 真实来源 |
| Dining | 坐标/near/RouteCorridor、可选 booking intent、价格/营业 unknown | 不真实预订 |
| Energy | EnergyInput/Estimate、ChargingCandidate、RouteLeg | F1 最小 |
| Cinema | 坐标/时间/价格、模拟 BookingState、UI seat ID | 不真实交易 |
| Parking | available/price/unknown/observed_at、ReservationIntent | 不真实保留 |
| Trip | JourneyRequest/Plan、RouteLeg、Energy/Charging、TaskRecord | 不再固定09:00 |
| Manual | article source/version/model/applicable、answer citation/unknown | 不冒充官方 |

## 9. 待负责人/Codex 决定

- `fan_level` 档位、AC 默认、副驾温度默认、`sunroof_pct` 是否 P2（字段冻结前必须选）。
- `GET /api/v3/vehicle` 是否加入 F1 路由；若不加，CAR-15 的替代方案是什么。
- `Condition` 旧枚举扩展还是新 TypedCondition；`ToolResult.weather` 是否扩展。
- Task/事件持久化采用内存还是轻量文件；崩溃恢复/幂等如何验收。
- 确认 `source/observed_at/valid_until` 是否作为 F1 必须项；本报告建议必须。
- 真实 provider 的缺字段策略：是否允许“待确认候选”；是否禁止 unknown 参与硬决策。
- 哪些字段/接口在 F1 冻结、哪些留 F2；不要把所有字段塞进 F1 导致赶工/破坏兼容。
