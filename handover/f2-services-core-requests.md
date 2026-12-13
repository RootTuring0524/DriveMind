# F2/F3 共享文件变更请求（给 Codex / 总控）

> 分支：`feature/v4-services`，冻结基线 `689ca94814fab08773be05c1415ffb6a7820953e`。
> 本文件是请求，不是已修改共享文件。DSH 未修改 `contracts.py`、`contracts_v4.py`、`core/*`、`api.py`、`assembly.py`。
> 目标：让 W04 车辆控制与 DriveJourney 能在统一 Executor/确认/策略路径中实际执行。

## 1. 当前状态

DSH 已新增并注册：
- `cabin_climate_set`、`seat_comfort_set`、`window_control_set`、`ambient_light_set`、`cabin_status`
  （`drivemind/services/vehicle_controls.py`，all10 扩展）；
- 各工具通过 `ToolContext.update_vehicle`、`Vehicle.control_patch`、`ControlField` 提交；
  服务侧 `ControlTool` 声明 `ActionPolicy.fields`；直接 `Executor(..., grant=plan)` 测试已通过；
- `vehicle_sim.py` 产生只读模拟 telemetry（不创建第二辆 Vehicle）；
- `journey.py` 产生冻结 `JourneyPlan`，已通过 `ScenarioHub.set_journey` 集成测试（dev、合成数据）。

## 2. 阻断点（服务无法单方面解决）

### 2.1 运行时确认只认识旧工具
`drivemind/core/confirmations.py::target_value` 仅处理：
`temperature_set`、`volume_set`、`volume_adjust`、`climate_mode`、`music_playback`。
新工具经 `Executor` 时：
- 如果 policy.fields 非空且没有 grant，`Proposal.__call__` 返回 `invalid_arguments`/`permission_denied`；
- 不会生成可确认的 `TurnConfirmation`，产品用户无法确认执行。

### 2.2 本地授权/快路径只认识旧命令
`core/language.py::fast_plan/local_plan` 与 `core/runtime.py::_turn` 的 grant 逻辑只允许旧命令。
模型即使提出新工具，`grant=local_plan(query)` 没有对应写效果，最终被拒绝。

### 2.3 服务侧 policy 声明不能替代确认
`ControlTool.policy` 已声明字段，但 Executor 仍要求 grant 或 confirmed；
这不是可以绕过的“业务直写”；需要核心提供确认入口。

### 2.4 DriveJourney 的产品入口
`ScenarioHub.set_journey(plan)` 已存在，DSH 的 `journey.py` 可产出合法 plan；
但当前没有将“用户行程请求 → DSH route provider → set_journey”接起来的 API/适配器。
需要 Codex 确认由哪一方提供 adapter（建议 DSH 提供纯函数，Codex/API 调用并发布）。

### 2.5 业务主动事实
冻结 `ScenarioEvent` 只有 telemetry；`ScenarioRule` 动作只温度。
DSH 已提供 `journey.detect_journey_facts`（低电/路线不足/充电不可验证/延误），
但 W10/W11/W13 的 event kind/action 扩展仍需核心契约；不能强行塞进 telemetry。

## 3. 请求 Codex 的最小改动（按优先级）

### CORE-REQ-1（P0）：确认预览支持新控制工具
在 `core/confirmations.py::target_value` 增加新工具映射（或调用一个注册表）：
- `cabin_climate_set` → `cabin.passenger_temperature_c/climate_on/fan_pct/circulation`
- `seat_comfort_set` → 4 个座椅字段
- `window_control_set` → 4 个车窗字段
- `ambient_light_set` → 亮度/颜色
- final value/impact 必须从参数计算，不能从自然语言猜；例如：
  - `("cabin_passenger_temperature", args["passenger_temperature_c"], f"将模拟副驾温度设为 ...")`
  - 多字段操作可返回 `cabin_multi`，`impact` 列出具体字段。
- 需覆盖 invalid args、越界、未知字段、speaker/role 校验；新增测试。

### CORE-REQ-2（P0）：确定性快速语法或受控确认
最小方案：在 `core/language.py` 增加明确、白名单式快路径：
- 副驾温度：`副驾...调到N度/调高N度` → `cabin_climate_set`
- 空调开关/风量/循环：明确关键词 → 对应工具
- 座椅加热/通风、车窗开度、氛围灯：限定明确表达
- 否定/条件/模糊表达进入 slow/clarify；不得写死评测句
；并在 `fast_plan/local_plan` 生成对应 step 以提供 grant。
如果暂不做快路径，则至少让 **模型提议 + 明确意图** 能生成 confirmation；不能默认允许模型写。
- 新业务工具仍必须 `ActionPolicy.fields`，执行前复检 revision/参数。

### CORE-REQ-3（P0）：政策注册表
当前 `core/policy.WRITES` 只含旧工具。两种方案：
- A（推荐）：把新工具/字段加入 `WRITES`，由 Codex 统一维护；DSH 删除/保留 `ControlTool` 作为纯声明（避免双源）；
- B：正式允许服务侧 `ControlTool.policy` 作为扩展注册，但需 Codex 审核/测试，不能任意服务自授权。
不要两种同时长期存在；请选择并写入手册。

### CORE-REQ-4（P1）：Journey 产品适配器
请确认/实现：
- `ScenarioHub.set_journey` 的调用方（Codex/API 或 DSH adapter）；
- 输入：`VehicleTelemetry`（来自受控 observe/event）、route provider、用户 `JourneyRequest`；
- 输出：DSH `JourneyResult.plan`；
- 失败/未知不得 set 一个 fake plan；
- 过期/版本变化将 `journey_stale` 置真（已有）；
- 不入模型上下文原始密钥/大路线。

### CORE-REQ-5（P1）：事件扩展
- `ScenarioEvent.kind` 扩展 low_soc/route_energy_shortfall/station_unavailable/weather_change/trip_delay/new_stop/map_failure/goal_change；
- `ScenarioRule.action` 白名单扩展，不允许任意工具；
- 统一 ActionPolicy/确认/幂等；
- DSH 可提供事实检测/候选，不自己写状态。

## 4. 在请求前 DSH 已做的准备与测试

- `tests/v3/test_services_vehicle_v4.py`：控制工具通过 Executor + grant 的事务/字段/revision 测试；直接验证不会另建 Vehicle。
- `tests/v3/test_services_journey_v4.py`：JourneyPlan/EnergyEstimate/ChargingCandidate/ScenarioHub.set_journey/未知/充电/时间窗/重规划/业务事实测试。
- `tests/v3/test_services_trip_v4.py`：出发时间/停留/时间窗，移除 09:00。
- `tests/v3/test_services_energy_v4.py`：来源/未知/候选适配测试。
- 当前测试命令与结果见 `handover/f2-services-completion.md`（随后生成）。

## 5. 不请求/不修改

- 不请求把仿真能源当真实续航；不请求真实 provider 数据；
- 不在业务服务内复制 `Vehicle`/SOC 状态；
- 不请求关闭确认/策略检查；
- 不请求 API 公开密钥或绕过同源/令牌；
- 不请求改 main/冻结评测数据。
