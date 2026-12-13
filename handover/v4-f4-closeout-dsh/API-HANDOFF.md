# F4 CLOSEOUT DSH → ZCode API 交接

- 分支：`feature/v4-f4-closeout-dsh`
- 基线：`a878a2d286e3980b193687fced831326a10026a9`
- PR 目标：`candidate/v4-f4-final`
- 所有接口均使用现有 `X-Scenario-Token`；本轮未新增真实供应商调用，未收费。
- `frontend/src/v3/contracts.ts` 由 `scripts/generate-v3-contract.py` 生成，不手写。

## 1. 车控确认（Core 已完成）

新增可确认目标值：

```text
TurnConfirmation.target = "cabin_control"
final_value              = "cabin.passenger_temperature_c=24"
arguments                = 原始工具参数
impact                   = 具体字段/最终值预览
```

慢路径（模型提议）现在覆盖：

- `cabin_climate_set`：绝对/相对副驾温度、AC、绝对/相对风量、循环；
- `seat_comfort_set`；
- `window_control_set`（必须有新鲜可信 parked telemetry）；
- `ambient_light_set`。

相对参数（新增）：

```json
{"passenger_temperature_delta_c": 2, "fan_delta_pct": -10}
```

服务端用**最新可信车辆值**解析，未知当前值返回 `unknown_state`，绝不按 0 计算；确认后重新解析，车辆版本/状态变化则旧确认失效。

字段权限仍由服务 handler 再校验：passenger 只能改副驾温度、副驾座椅、副驾车窗；混合请求原子拒绝。快路径只接受完整明确命令。

## 2. 行程接口

### 2.1 创建

`POST /api/v4/journeys/plan`

请求（`JourneyPlanRequest`）：

```json
{
  "session_id": "uuid",
  "query": "导航到云杉公园",              // 可选自然语言
  "destination_query": "云杉公园",        // 或
  "destination": {"longitude": 121.48, "latitude": 31.235, "crs": "gcj02"},
  "origin_query": "上海站",               // 可选，缺省用最新可信 position
  "city": "上海",
  "depart_at": "2026-12-13T19:00:00+08:00",
  "arrive_by": "2026-12-13T21:00:00+08:00",
  "stops": [
    {"query": "星港购物中心", "dwell_s": 600, "required": true}
  ],
  "reserve_pct": 15.0,
  "fixed_order": true
}
```

响应（`JourneyPlanOutcome`）：

```json
{
  "status": "planned|needs_clarification|unknown|infeasible|stale|conflict",
  "explanation": "...",
  "journey": { "...JourneyPlan..." },
  "candidates": [],
  "unknowns": []
}
```

- `planned` 已通过 `ScenarioHub.set_journey` 发布；`status` 仅表示计划/证据状态，不表示可执行车写。
- 同名候选返回 `needs_clarification` + `candidates`（`PlaceItem[]`），不自动选第一条。
- 无真实位置/路线/能源依据返回 `unknown`，不伪造。
- 请求含 `stops.location` 时可直接用客户端坐标；仅 `place_id` 无坐标会返回 `journey_stop_location_required`。
- 若预取路线证据的有效期不覆盖未来某段计划出发时刻（例如 mock 路线 10 分钟证据 + 600 秒停留），计划仍返回 200 并保留路线/停靠点预览，但候选标记 `route_evidence_expired_at_departure`、不选中路线；**不会 500，也不伪造 verified**。

### 2.2 修改

`POST /api/v4/journeys/change`（原有 `JourneyEdit`）现在在 stage 后自动调用 DSH `plan_edit` 重新核验并发布。成功返回最新 `CockpitSnapshot`；失败保留 `journey_edit`，不伪造成功。

### 2.3 重新计算

`POST /api/v4/journeys/replan`

```json
{"session_id":"uuid","plan_id":"uuid","request_id":"uuid","expected_cursor":12}
```

返回最新 `CockpitSnapshot`；已有 plan 不变，失败保留原行程。

### 2.4 取消

`POST /api/v4/journeys/cancel`

```json
{"session_id":"uuid","plan_id":"uuid","request_id":"uuid"}
```

返回 `CockpitSnapshot`（`journey:null`）。取消后同一 `plan_id` 的晚到 `set_journey` 会返回 `journey_cancelled`，不会复活。

## 3. 模拟遥测接口（仅 dev/contest）

模式 | 行为
--- | ---
dev/contest | 允许（数据来源明确 `simulator`）
live | 返回 403 `simulation_disabled`，不冒充真实车辆

初始会话：dev/contest 新 cockpit 会话带一条 `simulator` 初始 telemetry（SOC/容量/能耗/位置，motion=parked，明确模拟来源）。该 seed 不写入 profile 归档，恢复会话不注入模拟遥测；主动提醒优先级仍按保守值处理，直到客户端/供应商首条观测。成功车控后服务端只刷新同一模拟观测的车辆版本（仍标 simulator，不升级 real），以保持车窗驻车校验的产品可用性。

### 3.1 驱动

`POST /api/v4/simulation/drive`

```json
{"session_id":"uuid","distance_km":100,"duration_s":3600,
 "destination":{"longitude":121.49,"latitude":31.25,"crs":"gcj02"},
 "park":false}
```

返回 `SimulationOutcome { snapshot, anomalies[] }`。SOC 按线性模拟模型下降，motion/speed/position 更新，telemetry sequence 递增；事件进入 `ScenarioHub` 并触发事件有效性检查。

`park:true` 生成 parked/speed=0 观测；可用于车控驻车校验。

### 3.2 异常

`POST /api/v4/simulation/fault`

```json
{"session_id":"uuid","action":"inject","code":"tire_pressure_low"}
{"session_id":"uuid","action":"clear","code":"tire_pressure_low"}
```

返回异常（含 mock 手册 `manual_id`/`manual_title`）；不改变 Vehicle。

## 4. 事实与任务

- `ScenarioHub.dispatch(ScenarioEvent)`、`simulate_drive`、`set_journey` 成功后自动发布可用的 energy/navigation `BusinessFact`（基于当前证据；不会直接授予车写）。
- 低电事实+规则 → timer `tick` 评估 → 通知；事实来源/有效期/车辆版本/telemetry sequence/journey 版本由 core 校验。
- 天气/行程风险/服务异常仍以 `AdvisoryFact` 提供；冻结 `BusinessFact.kind` 只有 energy/navigation/parking，不能伪装成其他 kind。

## 5. 错误码

- `journey_intent_required` 422：自然语言无法解析出目的地。
- `journey_stop_location_required` 422：只有 place_id 无 location。
- `journey_cancelled`：已取消 plan_id 被晚到发布。
- `telemetry_unavailable` 422：模拟端点无初始/当前观测。
- `simulation_disabled` 403：live 模式请求模拟。
- `stale_state` / `journey_stale`：依据版本/sequence 不匹配。
- `parked_state_required`：需要驻车的写操作缺少新鲜 parked 状态。

## 6. 前端接入建议

- 车控：现有 VehiclePanel 控件可直接使用；服务端现在慢路径会返回 `cabin_control` 确认卡，确认按钮沿用现有 `/api/v4/confirmations/decision`。
- 行程：在行程 tab 增加“规划/修改/重算/取消”按钮，调用上述 4 个接口；`journey_stale`/`journey_edit` 继续按快照展示。
- 模拟：dev 管理面板可增加“驾驶/驻车/异常注入”；不要在 live 模式调用或展示为真实数据。
- 所有新类型来自生成的 `frontend/src/v3/contracts.ts`；ZCode 只在自身分支修改消费者代码。

## 7. 验证入口

```powershell
python -m pytest tests/v3/test_f4_closeout_core.py -q
python -m pytest tests/v3/test_f4_services_integration.py tests/v3/test_v4_core_orchestration.py tests/v3/test_v4_core_recovery.py -q
python scripts/generate-v3-contract.py --check
npm --prefix frontend run build
```

测试均使用 dev/fixture/MockTransport；不触达真实模型、高德、百炼、支付或票务。


## 8. F4 CLOSEOUT FINAL 增量接口（2026-12-13）

### 8.1 停靠实例身份

`JourneyStopIntent` 新增可选 `stop_id`（向后兼容）：

```json
{"stop_id": "visit-a", "query": "星港购物中心", "dwell_s": 600,
 "required": true, "arrive_by": "..."}
```

- `stop_id` = 停靠实例身份，必须唯一；`place_id` = 地点身份，可在多个停靠实例间共享。
- 同一地点可停两次；各自必须有独立 `stop_id`/时间窗/停留时间。
- 未传 `stop_id` 时服务端按实例序号生成稳定 ID；**不会**用 `place_id` 当实例 ID。
- 重复显式 `stop_id` → 422 `Duplicate stop instance`。
- `/journeys/change` 修订不携带新 stops 时保留旧 `stop_id`；携带 stops 时必须保留合法旧实例 ID。
- 生成契约同步增加 `stop_id`；旧客户端不传仍兼容。

### 8.2 相对车控权威语义

- 相对参数只复用已有 `passenger_temperature_delta_c`、`fan_delta_pct`。
- 未知当前值：`/api/v3/turn` outcome code = **`unknown_state`**；慢路径同样返回 failed/`unknown_state`，不会生成确认卡，也不会按 0/24 猜测。
- 服务端用最新可信 `Vehicle` 计算；客户端不得用旧快照先算成绝对命令。
- `seat_comfort_set` / `window_control_set` / `ambient_light_set` **没有相对参数**：前端未知时必须显示未知、要求绝对目标或禁用，禁止默认 0/24 后提交绝对命令。
- 相对执行后确认卡 `target="cabin_control"`，`final_value` 为服务端解析后的绝对规范值（例 `cabin.passenger_temperature_c=26`），确认时重新解析并校验车辆版本。
- 常用短语：
  - `副驾温度调高2度` / `副驾温度调低2度`（相对）
  - `风量调高10%` / `风量调低10%`（相对）
  - `副驾温度调到24度` / `风量调到60%`（绝对）
- 否定/疑问/条件/复合跨域请求不走错误写入路径；合法完整命令保持 fast/零模型。

### 8.3 行程自然语言入口

`POST /api/v3/turn` 现在识别**综合行程**语句（如 `规划去云杉公园的行程`、`帮我安排去云杉公园的路线`）并调用同一 `journey_adapter.plan_intent`，返回 `TurnResult` 并发布 `CockpitSnapshot.journey`；路径 `fast`、`llm_calls=0`。

- 普通导航（`导航到云杉公园`）不触发综合行程，继续走普通导航工具；两者不混用算法。
- 未命中综合行程语法时回退正常规划器，不猜测。
- 自然语言入口与 `/api/v4/journeys/plan` 共享规划服务；默认窗口 now+1min → now+2h。
- 同一 `X-Request-ID` 幂等；不同 query 同 ID → 409 `id_conflict`。
- 行程取消后 epoch 增加；迟到旧 plan（即使 tombstone 已淘汰）返回 `journey_cancelled`。
- 长停留/多站若路线证据不覆盖未来出发，返回 HTTP 200 + `unknown` + `route_evidence_expired_at_departure`，保留 preview，不伪造 verified。

### 8.4 取消/并发/模拟边界

- `POST /api/v4/journeys/cancel` 同一 request_id 幂等；不同 request_id 重复取消返回 409。
- 取消记录有界（64 tombstone）+ 单调 `JourneyPlan.lifecycle_epoch`；淘汰旧 tombstone 不影响抑制。
- `simulate_drive`/`simulate_fault` 每会话串行；并发 drive 生成递增 sequence，不会双写同一序列。
- seed 被首个客户端/供应商事件替换后 `seeded=false`，旧 sequence 不会重新打开。
- 车控后的 simulator revision 刷新仅在原观测仍新鲜且 provenance 可用时发生；过期 seed 不恢复新鲜、不伪造成 parked 基准。
- live 模式模拟端点 403；异常响应 `SimulationOutcome.anomalies` 带 mock manual。

### 8.5 停车事实

- 普通产品 `parking_search` 结果进入 `TurnResult.view` 后，后端对带 `available_spaces` 的模拟快照发布 `BusinessFact(kind="parking")`。
- fact provenance 保持 `simulated`；不会把 mock 的 live-only unknowns 冒充真实；无空位证据不发布。
- 任务条件使用既有 `BusinessCondition(domain="parking")`；前端展示需标注模拟快照。

### 8.6 生成类型

`frontend/src/v3/contracts.ts` 已重新生成，包含：
`JourneyStopIntent.stop_id`、`JourneyPlan.lifecycle_epoch`、取消/重算/模拟类型。
### 8.7 行程修订/重算失败响应（消费者必须处理）

`POST /api/v4/journeys/change` 与 `POST /api/v4/journeys/replan`：

- **成功**：HTTP 200，仍返回 `CockpitSnapshot`（与旧兼容）。
- **失败**：不再返回静默 200 快照；改为 HTTP 409/422，body 为 `{"detail": JourneyFailure}`：
  - 409：`conflict` / `stale` / `cancelled` / `failed`
  - 422：`needs_clarification` / `unknown` / `infeasible`
- `JourneyFailure` 字段：`status`、`explanation`、`plan_id`、`journey`（失败时如可用）、`candidates`。
- 失败时**原行程保留**（取消除外）；ZCode 收到非 2xx 必须展示 `detail.explanation`，401/403/网络错误分开处理；不得自动重试或把旧快照当成功。
- `/journeys/plan` 仍为 HTTP 200 + `JourneyPlanOutcome.status` 显式状态（planned/needs_clarification/unknown/infeasible/stale/conflict）。
- 示例：

```json
HTTP 409
{"detail":{"status":"conflict","explanation":"行程依据已变化，未发布新计划。","plan_id":"…","journey":null,"candidates":[]}}
```

```json
HTTP 422
{"detail":{"status":"unknown","explanation":"无法解析修改后的目的地。","plan_id":null,"journey":null,"candidates":[]}}
```

- 生成 TS 包含 `JourneyFailure` schema；旧客户端若只处理 2xx 会进入错误分支，这是有意的安全语义变化。
- 同一请求期间取消：旧 plan/旧修订结果绝不重新发布；409 `cancelled`/`conflict` 而非 200。