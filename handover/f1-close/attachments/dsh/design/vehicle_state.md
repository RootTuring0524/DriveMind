# V4 车辆仿真扩展设计（单一权威状态）

> 本文是 F1 设计/字段反馈，不是已实现代码。F1 不授权改 `contracts.py`/产品；
> 待 Codex 契约冻结和正式业务开发授权后，由对应 owner 实施。
> 约束：不连接真实汽车/CAN/ECU；不新增第二套车辆状态；所有状态仍由 `Session.Vehicle` 权威。

## 1. 设计原则

1. **唯一状态源**：所有车辆字段（含 SOC/位置/空调/车窗）只存在于 `Session.vehicle: Vehicle`。
   不允许 `energy.SOC`、`trip.SOC`、`frontendVehicleStore.soc` 各自维护一份。
2. **操作可回放**：任何用户/确认执行的车控变更都通过 `ToolContext.update_vehicle(**changes)`，
   产生 `Operation(before,after)`；`after.revision = before.revision + 1`；历史/撤销/审计共用。
3. **模拟来源明确**：所有状态 `source="simulator"`，附带 `observed_at`（模拟时钟）与
   `simulation_revision`；不是真实车辆/实时遥测。
4. **未知不猜**：字段可以 `None` 表示未知；禁止用 0/默认值冒充“无故障/无电量/无位置”。
5. **轮内与轮间事务边界**：
   - 轮级：`Runtime.turn` 使用 session draft，轮内异常最终丢弃 draft；成功轮统一写回（现有行为）。
   - 步骤级：每个工具成功后立即 commit operation；后续步骤失败仍可能保留前面成功操作，
     `TurnResult.status=partial`，这是需要明示的产品语义，不宣称“整轮回滚”。
   - 新增能源/事件更新若不希望用户撤销，必须标记来源/可撤销性，不能伪装成用户操作。
6. **兼容 V3**：旧请求/响应/workflow 不变；新字段全部有默认值/可选，旧客户端可忽略；
   生成 TS 不手写漂移。

## 2. 字段清单（推荐 P0/P1 分阶段）

### 2.1 兼容策略（先给结论）

`Vehicle` 现有 `temperature_c` 是 V3 主驾温度。**推荐保留该字段作为主驾温度兼容字段**，
新增 `passenger_temperature_c`；不把 `temperature_c` 改成嵌套对象，避免旧 API/撤销/前端大迁移。
其他字段平铺加入可选默认值；若需要结构化，可用只读 `climate_state` 属性/派生视图，而非第二个可变状态。

字段新增均应为 optional/default，并加入严格范围；`Wire` 的 `extra="forbid"` 要求字段名/类型先冻结。

### 2.2 P0（决赛必需）

| 字段 | 类型/单位/范围 | 默认 | 含义/边界 | 操作工具（未来） |
| --- | --- | --- | --- | --- |
| `temperature_c` | int，16–30 °C | 22 | 主驾温度（V3 兼容；不得删/改语义） | `temperature_set` 扩展 `zone=driver` |
| `passenger_temperature_c` | int，16–30 °C 或 None | None/22? | 副驾独立温度；None=未知/未设置 | `temperature_set(zone=passenger)` |
| `ac_on` | bool | True/False（需 owner 冻结） | 空调总开关；关闭时温度仅设定/不送风 | `climate_power` |
| `fan_level` | int，0–7 或 0–5（**必须定一个**） | 3 | 风量档；0=关/最小，具体含义需冻结 | `fan_set` |
| `fan_auto` | bool | False | 自动风量；与 fan_level 的优先级需定义 | `fan_auto_set` |
| `air_circulation` | enum `fresh/recirc/auto` | `auto` | 内外循环 | `circulation_set` |
| `seat_heat_driver` | int，0–3 | 0 | 主驾座椅加热档（0关） | `seat_comfort_set` |
| `seat_heat_passenger` | int，0–3 | 0 | 副驾座椅加热 | 同上 |
| `seat_vent_driver` | int，0–3 | 0 | 主驾通风档 | 同上 |
| `seat_vent_passenger` | int，0–3 | 0 | 副驾通风档 | 同上 |
| `window_fl/fr/rl/rr_pct` | int，0–100 % | 0 | 四车窗开度；100=全开 | `window_set` |
| `sunroof_pct` | int，0–100 % | 0 | 天窗开度（P2） | `sunroof_set` |
| `ambient_light_on` | bool | False | 氛围灯开关 | `ambient_light_set` |
| `ambient_color` | enum/str 白名单（如 `warm/neutral/cool`，可扩展 8 色） | `neutral` | 只允许白名单，不接受任意字符串 | `ambient_light_set` |
| `ambient_brightness` | int，0–100 % | 50 | 氛围灯亮度 | `ambient_light_set` |
| `battery_capacity_kwh` | float，40–150 kWh 或 None | None | 模拟电池可用容量；None=未知，不能算续航 | 初始化/模拟设置 |
| `soc_pct` | float/int，0–100 % | None | 当前 SOC；未知不猜 | 模拟器/确认补能 |
| `consumption_kwh_per_100km` | float，5–50 或 None | None | 模拟基础能耗；不宣称真实车型值 | 初始化/模拟 |
| `reserve_soc_pct` | float，0–50 % | 15 | 安全余量策略；用户可配置需确认 | 设置/偏好 |
| `drive_state` | enum `parked/driving/charging/fault` | `parked` | 行驻车/充电/故障；不是自动驾驶状态 | 模拟事件/任务 |
| `speed_kph` | int，0–220（模拟） | 0 | 模拟车速，仅驻车/演示；不接 CAN | 模拟事件 |
| `location` | `Location | None`（经纬度 + crs + source + observed_at） | None | 模拟当前位置；不能冒充浏览器定位 | 模拟事件/地图定位 |
| `estimated_range_km` | float≥0 或 None（**派生**） | None | 由 SOC/容量/能耗计算的快照；不单独权威 | 只读计算 |
| `vehicle_faults` | tuple[`VehicleFault`,...]（code/severity/source/observed_at） | () | 模拟异常/故障码；不能伪造真实诊断 | 模拟事件 |
| `revision` | int≥0 | 0 | 每次成功 operation +1；现有 | 自动 |

**字段范围/单位冻结建议**：
- 温度统一 °C、整数；风量/座椅统一离散档；车窗/亮度 0–100 整数百分比；SOC 允许 0.1% 精度吗？
  **建议 SOC 用 float 但输入校验 0–100，显示一位小数**；容量/能耗 float。
- 位置 `Location` 必须带 `crs=gcj02/wgs84`；模拟位置单独 `source=mock/simulator`，不允许 `real`。
- `observed_at` ISO8601 带时区；模拟时钟与真实时钟要区分，避免把 fixture 时间当实时。
- `estimated_range_km` 由 `energy` 算法派生；若存储，写入时必须带 `derived_from/soc/revision`，
  不能作为第二套电池状态；更推荐接口响应时动态计算，`Vehicle` 不存该值。

### 2.3 P1/P2

- `door_fl/fr/rl/rr`（open/closed/unknown）、`trunk_open`、`charge_port_open`（P2 CAR-07/08）；
- `charging_power_kw`/`charging_state`（仅模拟；不能宣称真实）——若做，必须与 `drive_state=charging`
  和能耗模型共用同一 SOC，不允许第二个电池对象；
- `driver_seat_position`、方向盘加热、后视镜等舒适功能（P2，按时间与价值取舍）；
- `vehicle_mode`（comfort/eco/sport）可影响能耗修正；先不扩展，避免范围膨胀。

## 3. 事务、撤销、恢复、历史

### 3.1 写入路径（唯一）

```
Tool.run -> context.update_vehicle(**changes)
         -> after = Vehicle(**before.dump() | changes | revision+1)
         -> pending Operation(before, after)
Tool returns successful ToolResult -> executor context.commit()
         -> session.vehicle=after; operations.append(op)
```

- 一个工具最多 stage 一个 operation（现状）；需要一次改多个字段时应一次 `update_vehicle` 多字段，
  而不是多个 pending。
- 模型只能选择工具/参数；数值范围、权限、状态版本由 Runtime/Pydantic/Policy 校验。
- 事件/主动场景不得直接调用 `session.vehicle=...`；必须生成 action/confirmation，
  经统一执行入口调用工具（或内部受控 `apply_operation`），同一把 session lock。

### 3.2 撤销/重做

- 扩展 `Recovery.field` 白名单和 `LABELS`，至少包含：
  `temperature_c, passenger_temperature_c, volume, climate, playing, ac_on, fan_level,
  air_circulation, seat_heat_*, window_*, ambient_*`。
- `recover()` 按 before/after 字段比较；撤销后写入新的 operation 并记录 reversal，
  revision 继续递增（不要回退 revision）。
- 非用户来源的模拟更新（SOC/位置/车速）建议**不进入用户撤销栈**或在 operation 标记
  `origin=simulation/user/event`；`Recovery` 只挑 `undoable=True` 且 speaker 匹配的操作。
  这需要 `Operation` 增加 source/undoable 字段（契约反馈项）。
- `vehicle_recovery` 的 speaker 校验保留；主副驾只能撤销自己的操作（或按明确授权策略）。

### 3.3 记忆/历史

- `core/memory.py:STATE_FIELDS` 需扩展；否则新字段变化不会被记忆/召回，M3 多轮记忆会遗漏。
- `Operation.before/after` 完整快照自动包含新字段；历史 JSONL 可能变大，需评估 payload；
  可用 `changed_fields` + 完整 snapshot 双层（契约反馈）。
- 轮次级事实 record 只保留必要摘要，避免既有 Token 稳态被新状态撑大；新增字段只在
  相关 query/topic 注入，不默认全量进 prompt（MEM-09）。

### 3.4 启动读取初始状态（CAR-15）

推荐：
1. 新增 `GET /api/v3/vehicle?session_id=...`（或 `GET /api/v3/session/{id}`）返回
   `vehicle + revision + observed_at + source`；不存在则创建/返回默认模拟车。
2. 或 `POST /api/v3/session` 返回 session_id + 初始 vehicle；`/turn` 仍返回当前 vehicle。
3. 前端首屏在第一条 turn 前拉取；不把默认值硬编码成“真实状态”；`revision` 用于过期/竞态。
4. 该接口只读，不改变执行体系；不得把前端本地 store 当第二权威。

## 4. 模拟器与主动事件

- 初始模拟车参数由 fixture/config 固定（如 80 kWh、SOC 72%、15 kWh/100km，**需 owner 确认示例值**）；
  会话创建时复制到 Vehicle，仍只此一份。
- 模拟时钟：`observed_at` 用明确的 session simulation clock；事件触发（低 SOC/位置变化/
  充电/驻车）通过 `ScenarioEvent` 进入统一入口，先产生 proposal → 用户确认/规则授权 → 执行。
- 模拟异常：只做 `VehicleFault` 元数据展示/手册联动，不控制真实车辆。
- 行车/驻车：`drive_state` 约束可执行操作（如行车减少复杂 UI/限制某些配置），但由策略层检查，
  不能在各业务模块复制一套权限逻辑。
- 充电：`soc_pct` 增加必须经过 `charge_session` 模拟/确认；不能由 LLM 直接给 SOC 赋值。

## 5. API/合同兼容性

### 选项 A（推荐）：平铺可选字段 + 只读派生端点
- 保留 `temperature_c`，新增 `passenger_temperature_c`、`ac_on` 等平铺字段；
- `Vehicle` 继续作为 `TurnResult.vehicle`/`Operation.before/after`；
- 新增 `VehicleTelemetry` 作为 **只读投影/DTO**（包含 source/observed_at/derived range），
  不单独保存/修改；或直接复用 Vehicle + metadata wrapper；
- 优点：V3 兼容、Pydantic/TS 生成简单、撤销/历史复用；缺点：字段多、类型约束需严格、前端组织要清晰。

### 选项 B：嵌套 `climate/comfort/battery` 子模型
- 结构清晰；但 `temperature_c` 兼容、旧客户端/撤销字段路径、TS 迁移成本高；
- 仅在 F1 契约允许 breaking v4 API 且前端同步改造时考虑；不推荐作为最小 F1。

### 选项 C：新 `VehicleTelemetry` 独立实体
- 适合只读遥测，但若可变状态也放这里会变成第二套状态；**不推荐**。
- 可作为 Vehicle 的只读快照 DTO（source/time/derived），不承担写入权威。

## 6. 验证方案

### 6.1 单元/属性测试

- 边界：16/30/31/-1、风量0/7/8、SOC0/100/101/-1、车窗0–100、容量0/负、能耗0/负；
  非法值必须 validation error，不允许夹紧后成功。
- 每次操作：
  - `after.revision == before.revision+1`；
  - 除目标字段外其他字段完全不变；
  - `Operation.before` 是修改前快照，`after` 唯一可写状态；
  - 失败的工具不得 commit；pending 不泄漏。
- 撤销/重做：每个新字段独立；撤销后 revision 递增；speaker 不匹配拒绝；非用户模拟更新不撤销。
- 记忆：新字段变化能被 `STATE_FIELDS` 识别（仅在相关话题召回），不把全量状态注入所有 prompt。
- 线程/会话：两个 session 独立，互不影响；启动 GET 与首轮 turn 的 revision 一致/有定义。

### 6.2 集成/离线

- 车控工具 + fake executor + `/api/v3/turn`：空调/副驾温度/风量/座椅/车窗/氛围灯/播放；
- `GET /vehicle` 初始状态 → 车控 → turn 返回 → 面板快照 revision 一致；
- 低 SOC/位置事件 → 事件不进业务直接写，产生 proposal；模拟充电后 SOC 更新；
- 与能源/行程/手册联动（未来）；
- 保留 V3 所有原有车控/撤销/记忆测试通过。

### 6.3 测试数据

- 模拟车 fixture：至少 3 组（正常 80kWh/SOC 80%、低电 SOC 12%、未知 SOC/容量）用于边界；
- 明确标注 simulated；不得把 fixture 数值当真实车型参数。
