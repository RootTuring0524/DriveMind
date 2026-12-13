# F4 DSH 接口交接：INT-01 / INT-02 / INT-03

- 开发分支：`feature/v4-f4-services`
- 统一综合基线：`67373fb75f8c74044b0affde101b12eab97f6afe`
- PR 目标：`candidate/v4-integration`（本文件不代表已合并）
- 零费用：不调用真实 DeepSeek/高德/百炼/支付；live 路径只以 `httpx.MockTransport`/测试替身验证协议。

## 1. INT-01：座舱工具（DSH 已注册，Codex 不需要改工具实现）

注册点：`drivemind/services/extension_domains.py` → `vehicle_controls.register(registry)`（all10）。
所有写工具通过 core `Registry.WriteAccess`，不再有独立 `ControlTool` policy。

| 工具 | ControlField | 写时驻车 | 乘员（工具级） | 场景写入 |
|---|---|---|---|---:|
| `cabin_climate_set` | `cabin.passenger_temperature_c`, `cabin.climate_on`, `cabin.fan_pct`, `cabin.circulation` | 否 | driver/passenger | deny |
| `seat_comfort_set` | 4 个座椅加热/通风字段 | 否 | driver/passenger | deny |
| `window_control_set` | 4 个车窗字段 | **是** | driver/passenger | deny |
| `ambient_light_set` | `cabin.ambient_light_pct`, `cabin.ambient_color` | 否 | driver/passenger | deny |
| `cabin_status` | 无（只读） | — | `scenario_read=True` | — |

字段级权限（handler 内逐项复检，混合请求原子拒绝）：

| 字段 | driver | passenger |
|---|---:|---:|
| passenger_temperature_c | ✓ | ✓ |
| climate_on / fan_pct / circulation | ✓ | — |
| driver_heat_level / driver_vent_level | ✓ | — |
| passenger_heat_level / passenger_vent_level | ✓ | ✓ |
| driver_window_pct / rear_left_window_pct / rear_right_window_pct | ✓ | — |
| passenger_window_pct | ✓ | ✓ |
| ambient_light_pct / ambient_color | ✓ | — |

可信 fast_match（完整且唯一才匹配；未匹配走正常模型/慢路径）：
- 副驾温度：“把副驾温度调到24度”等；
- 空调：“打开空调/关闭空调/空调打开”等；
- 风量：“风量调到60%”；循环：“切换到内循环/外循环/自动循环”；
- 座椅：“主驾座椅加热调到2档”；混合“主驾和副驾座椅加热调到2档”；
- 车窗：“主驾车窗开到30%”“关闭主驾车窗”（parked-only）；
- 氛围灯：“氛围灯调到55%”“氛围灯调成蓝色”。

正常产品 turn 行为：
- 明确完整命令在 fast 路径由确定性 grant 执行，不经过模型；
- 无 telemetry 时 climate/seat/ambient 可执行；window 返回 `parked_state_required`；
- 副驾设置主驾字段/共享字段返回 `permission_denied`，不产生 Operation；
- 参数越界由 Pydantic 验证，返回 `clarify`/`invalid_arguments`，不写状态；
- 相同 `X-Request-ID` 返回同一 receipt，不重复写；
- 主动场景 `ScenarioSteps` 对这四个写工具目前返回 `scenario_tool_denied`（`scenario=deny`），符合“业务事实不能直接授权车写”。

> Codex 待办：若慢路径模型要为新工具生成动作预览/确认，仍需在 `core/confirmations.py::target_value` 添加映射；DSH 未修改共享 core。fast 路径已可正常执行明确命令。

## 2. INT-02：DriveJourney 适配器

模块：`drivemind/services/journey_adapter.py`。

### 2.1 创建行程

```python
from drivemind.services.journey_adapter import (
    JourneyIntent, StopIntent, ResolvedPlace,
    parse_user_intent, plan_intent,
    resolver_for, route_source_for,
)

intent = parse_user_intent(
    query, session_id=sid, depart_at=depart_at, arrive_by=arrive_by,
    city=city, reserve_pct=15.0,
) or JourneyIntent(...)  # 模型/表单可以构造更完整的 intent
result = await plan_intent(
    hub, intent,
    resolver=resolver_for(amap, live=(settings.mode == Mode.LIVE)),
    route_source=route_source_for(amap, live=(settings.mode == Mode.LIVE)),
)
if result.plan:
    # plan_intent(publish=True) 已经调用 hub.set_journey；
    # snapshot/API 读取 session.journey 即可。
```

- `JourneyIntent`：`origin_query`/`origin`（可空时用最新 telemetry.position）、`destination_query`/`destination`、`stops`（`StopIntent`）、`depart_at`、`arrive_by`、`city`、`reserve_pct`、`fixed_order`、`plan_id`（仅编辑时由适配器使用）。
- `StopIntent`：`query`/`place`、`dwell_s`、`required`、`arrive_by`/`depart_by`、`charges`。
- `plan_intent(publish=True)` 只在当前 `latest.vehicle_revision == session.vehicle.revision` 且 provider 可用时调用 `ScenarioHub.set_journey`；live 模式下拒绝 fixture resolver/mock route。
- 同名候选返回 `status="needs_clarification"` + `candidates`（`PlaceItem`），不调用路线，不猜第一条。
- 路线失败返回 `unknown` 且 `plan=None`，不伪造路线。
- `result.request` 保留本次 basis，可用于后续重规划；`result.plan.plan_id` 是稳定 ID。

### 2.2 行程修订

```python
from drivemind.contracts_v4 import JourneyEdit
from drivemind.services.journey_adapter import plan_edit

# 先由 /api/v4/journeys/change 在 core 端 stage JourneyEdit；
# 或由 DSH plan_edit 在 session.journey_edit 为空时 stage（需 expected_cursor 正确）。
updated = await plan_edit(hub, edit)
```

- 复用旧 `plan_id`；`edit.request_id` 作为 `hub.set_journey(..., edit_id=...)`。
- `destination_query` 由 resolver 解析；`destination` 直接用；未改目的地时从旧 selected route 终点继承。
- `expected_cursor` 不匹配/旧 plan/另一条 edit 等待 → `conflict`，不发布新计划。
- 发布时把 `resolved` location 传给 core，由 `journey_change.fulfills` 校验终点/停靠/时间；旧确认不会复用。
- 修订失败不会伪造成功；原行程保留。

### 2.3 领域辅助

- `stop_from_item(item)`、`stops_from_items(items)`：从餐饮/停车/POI/影院结果构造停靠；缺坐标抛 `ValueError`，不填城市中心。
- `cinema_stop_from_item(item)`：从影院候选 `date/start_time/arrival_by/duration_min` 构造停靠和时间窗，不猜测场次。
- `MockRouteSource` 明确 source=mock；`AmapRouteSource` 只在 Amap 配置真实 key 时使用；live 无真实源时 `plan_intent` 返回 unknown。

### 2.4 Codex API 接线建议

1. 在用户行程请求入口解析为 `JourneyIntent`（模型/表单/`parse_user_intent` 均可）；
2. 从当前 session 的 latest telemetry 取 basis；调用 `plan_intent`；
3. 将 `result` 的 `status/explanation/candidates` 映射为 API 响应；`plan` 已由 hub 发布；
4. `/api/v4/journeys/change` 已有 `JourneyEdit` 时，直接 `plan_edit`；不要另建任务或新 plan_id；
5. 失败/候选/unknown 必须保留，不得用 mock 结果填真实路线。

## 3. INT-03：业务事实

模块：`drivemind/services/business_facts.py`。

已实现并可直接调用：

```python
await publish_energy_fact(hub, sid)
await publish_navigation_fact(hub, sid)
await publish_parking_fact(hub, sid, parking_item)
```

- 事实带 `session_id/fact_id/sequence/kind/state/provenance/vehicle_revision/telemetry_sequence/journey_id`。
- 事实只在近实时 telemetry、当前 vehicle revision、当前 journey basis、未 degraded/未知证据下生成；
- energy：`charge_required`/`sufficient`（基于 plan 或 reserve）；
- navigation：`active`/`near_destination`/`arrived`（需要当前 position + current journey + selected route）；
- parking：`available`/`unavailable`（仅明确模拟快照字段；live POI 没有空位字段 → 不生成）；
- sequence 自动递增，重复/乱序被 `ScenarioHub.publish_fact` 拒绝；
- 业务事实不授予 Vehicle 写权限；任务消费由 `ScenarioHub` 的规则/任务执行器完成。

限制（需 Codex/契约扩展）：
- 冻结 `BusinessFact.kind` 只有 navigation/parking/energy；**天气影响、行程延误、服务不可用/恢复** 已提供 `AdvisoryFact`（`weather_advisory`/`trip_advisory`/`service_advisory`），但不能伪装成现有 BusinessFact kind，需 W10/W11/W13 扩展或由任务层读取 advisory。
- 天气评估 `forecast_known` 恒为 false；`observation_covers_arrival` 只表示当前观测有效期是否覆盖到达时段，不是预报。
- `parking_fact` 不会对真实 AMap 缺失空位/价格字段编造事实。
- 若需要“路线不可达”“补能候选不可验证”作为正式 BusinessFact，需要契约增加 state/kind；当前由 JourneyPlan violations/unknown_details + energy fact 表达。

## 4. 测试入口

```powershell
python -m pytest tests/v3/test_f4_services_integration.py -q
python -m pytest tests/v3/test_f4_remaining_services.py -q
python -m pytest tests/v3/test_services_vehicle_v4.py -q
python -m pytest tests/v3/test_v4_core_orchestration.py -q
python -m pytest tests/v3/test_a4_expanded.py -q
python -m pytest -q
```

全部为离线；live 只使用 MockTransport/测试替身。
