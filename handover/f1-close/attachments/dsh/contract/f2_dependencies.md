# 后续正式业务开发依赖的公共契约（F2 前置）

> 基于 PR #44 的 F1 候选与 DSH 反馈；不修改候选/共享文件。以下为 F2/F3 开始前的依赖清单。
> “必须”=在相应业务代码开工前需要冻结/明确；“可延后”=F1 可用占位，F2/F3 实现时补。

## 1. 必须（F2 前置）

1. **Vehicle/Telemetry authority**
   - canonical 可写 `Vehicle` 与只读 `VehicleTelemetry` 的关系；
   - energy state 的唯一来源/版本（建议 snapshot 提供带 `source/observed_at/sequence` 的 projection）；
   - 禁止业务模块各自缓存 SOC/容量。
2. **Vehicle 扩展字段与单位**
   - 主副驾温度、AC/风量/循环、座椅/车窗/氛围灯、SOC/容量/能耗/续航/行驻车/位置；
   - 默认值、范围、`revision`/撤销/记忆白名单。
3. **来源/时效/未知**
   - `Provenance`：source/provider/observed_at/valid_until/degraded/reason；
   - `UnknownRef`：字段/原因/需要确认；
   - 地图路线/POI/充电/停车/天气的 TTL；未知不按0/免费/可用。
4. **Route/Energy/Journey 类型**
   - `RouteLeg`（distance/duration/geometry/source/observed/valid）；
   - `EnergyEstimate`（feasible/arrival_soc/margin/range/assumptions/error band）；
   - `JourneyStop`（required/order/arrive_by/depart_by/charging ref）；
   - `JourneyCandidate`（legs/energy/violations/unknowns/explanation）；
   - `JourneyPlan`（depart/arrive/reserve/required order/selected + 无解解释）。
5. **ActionPolicy/写权限**
   - 每个新业务写工具的 `risk/permission/scenario/fields/owner/state preconditions`；
   - 新工具默认 read/read，禁止模型直接写；更新必须在核心统一；
   - 确认绑定会话/动作/参数/state version/有效期。
6. **事件/任务契约**
   - event kind union（telemetry/low_soc/route_shortfall/station/weather/delay/new_stop/map_failure/goal_change）；
   - TaskRecord/state transitions/idempotency/expiry；ActionPolicy/Confirmation；
   - F1 最小 telemetry+温度与 F2/F3 扩展边界写清楚。
7. **初始状态接口**
   - `GET /api/v3/vehicle` 或 session 初始化返回 vehicle + revision + source/observed；
   - 前端首屏不依赖默认值。
8. **UTF-8/TS/兼容**
   - 所有 JSONL/证据读写显式 UTF-8；Windows 默认 locale 测试必须过；
   - 新字段 optional/default；旧 `/turn` 兼容；`scripts/generate-v3-contract.py --check`；不手写 TS。

## 2. 按工作包依赖

| 工作包 | 主要依赖 | 开始条件 |
| --- | --- | --- |
| W04 车辆 | Vehicle 扩展/Policy/Recovery/Memory/初始状态 | F1 字段冻结；Codex 核心 |
| W05 天气/地图/餐饮/补能/电影/停车/手册 | Provenance/Unknown/Route/POI/位置/booking intent | F1 契约 + DSH 业务分支 |
| W12 能源/出行 | Vehicle energy/RouteLeg/EnergyEstimate/ChargingCandidate/Journey | F1 类型冻结；F2 算法先纯函数 |
| W15 评测 | 新数据/runner/metrics/旧回归；A4-expanded; JSONL UTF-8 | 新代码/契约版本；零费用先 dev |
| W10/W11/W13 事件/任务/安全 | ScenarioEvent/Task/ActionPolicy/Confirmation | Codex 扩展；DSH 事实/测试 |
| ZCode UI | 生成的 Scenario/Journey/Vehicle 类型、任务状态快照 | Codex 契约 + 前端 API |

## 3. 验收依赖

- F1 冻结：contracts --check、TS 生成、旧 602 tests 兼容、原 Chromium 回归、初始状态/策略/场景最小测试。
- F2 业务：旧回归不退化；新增单测/属性/未知/权限；0 真实费用。
- G4：原 A1–A5 + 新专项；A4-expanded 独立口径；未知/未测如实。
- G5：Windows/真实服务另批授权；不使用旧 S5/S6 额度。

## 4. 不能依赖/不能声称

- 不能依赖高德保证空闲充电桩/功率/价格/停车空位/餐厅营业；缺失保持未知。
- 不能依赖真实车辆/CAN/ECU；车辆是模拟。
- 不能依赖 PR #44 的 Journey 骨架已经验证算法；它只是类型/最小边界。
- 不能依赖旧 A4 作为 10 域证据；需要 A4-expanded。
- 不能依赖 prompt 中模型输出数值代替代码计算/校验。
