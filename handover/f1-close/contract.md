# F1 正式公共契约候选

Pydantic 是类型及跨字段约束的权威定义。公开 API、单位、状态及旧客户端行为见 [F1 API](../f1-final/api.md)，本页补充 CLOSE 变更。JSON Schema 生成 [TypeScript](../../frontend/src/v3/contracts.ts)，运行时约束以服务端为准。

- [Vehicle](../../drivemind/contracts.py) 是唯一可写控制状态，旧四字段保持。CabinControls 未提供的字段为未知，分区工具须注册 ControlField 和许可。每次写入经 Session/Executor，写入前后值供撤销及已提交记忆。
- [VehicleTelemetry](../../drivemind/contracts_v4.py) 是只读观测来源。EnergyEstimate 明确绑定车辆 revision 和 telemetry sequence，发布到 ScenarioHub 时校验容量、SOC、能耗与该观测相符。遥测不再有效或版本变化时，行程标记 stale，游标通知前端。实际能源算法由 DSH 接线。
- JourneyPlan 的 depart_at 是有效出发时间，earliest_depart_at、latest_depart_at 和 arrive_by 约束计划时间窗。JourneyStop 的 arrive_by、depart_by 和 dwell_s 独立检查。分段顺序中累计秒数按 UTC 计算，跨午夜与时区偏移有效。依次计入行驶、补能及停留，补能时间和停留时间不重叠。可选 JourneyLeg depart_at/arrive_at 如提供必须与累计结果一致。
- stops 声明唯一 stop_id 与 required 标志。place_id 是可重复的地点 ID。required_stops 引用实例，fixed 保持必要实例相对顺序，flexible 容许重新排列且不能遗漏必要实例。可选实例可略去。候选 via 必须与已声明实例一致。旧简单单程保留原聚合验证路径，带停靠点的选路需分段证明。
- JourneyLeg 用 from_stop_id/to_stop_id 连接相邻实例，首尾 null 表示行程起终点。RouteItem 提供几何、米、秒及来源，leg_id 唯一。各段给出出发 SOC、预计 kWh、到达 SOC 和假设。验证 SOC 连续性，补能前逐段达到最低余量，充入电量不超容量，聚合距离、行驶时间、能耗和末段 SOC 与各段一致。
- ChargingCandidate 提供站点、接口类型、绕行距离米、可用状态、可用桩数、功率 kW、资费 CNY/kWh、估算补能 kWh、秒、预估费用、假设和来源。充入电量不能超过所报功率乘时间的上限。可选中的补能需要可用状态、已知正桩数、接口、功率、资费和充电估算。有效期须覆盖计划充电区间。它是规划依据，实际可用性仍需行前复检。
- 候选状态区分 verified、conditional、unknown、infeasible。缺字段可通过 UnknownRef 指明原因、字段、来源及实例或分段 ID。conditional 和 unknown 可供展示，selected_id 仅接受符合硬约束的候选。缺少段及能源证据的聚合旧单程结果不得声明 verified。
- 产品快照使用相同会话的请求游标，保留最近 64 条变更分类。初次或过期回完整快照，使用 sessionStorage 隔离令牌。V3 turn 使用 X-Request-ID，最多保留 128 个原回执，达到上限拒绝新增 ID；不承诺十分钟。确认回执最近 128 条，过时回执即使被淘汰，消费过的确认也不重新执行。任务消息去重按会话及既有容量限制运行。
- ASR/TTS 独立状态由同一快照提供，配置存在初始是 unverified。浏览器云 ASR 不能写为真正离线。当前 dev 遥测/温控、场景测试只覆盖原授权，live 事件来自受控服务端入口。发布决策和确认均保持统一 Executor。
- DSH 可直接使用 `ScenarioHub.observe` 和 `set_journey` 的受控接入点与新类型。ZCode 可用 `CockpitSnapshot`、`SnapshotUpdate`、`JourneyPlan`、`TurnConfirmation`、`TaskRecord` 及语音健康字段。新通知、多动作计划、预测、排序和地图 UI 按后续授权开发。
