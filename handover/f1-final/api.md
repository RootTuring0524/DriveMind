# F1 公共契约与接口

共享类型以 [V3 Pydantic](../../drivemind/contracts.py) 和 [V4 Pydantic](../../drivemind/contracts_v4.py) 为准，运行 `.venv/bin/python scripts/generate-v3-contract.py` 生成 [TypeScript](../../frontend/src/v3/contracts.ts)。契约为 PR 草案，V3 评测入口继续接受原入参，并仅在请求适用时附加可选字段。

## HTTP

以下接口供本地回环服务使用，V4 JSON 请求上限为 16 KiB，带同源校验。产品页面在创建会话后，将服务端返回的令牌放在 `X-Scenario-Token`。令牌只存当前标签页 sessionStorage，本地日志及 URL 不携带该令牌。旧 V3 客户端继续使用既有请求。对于由旧轮次创建的会话，随机确认 UUID 与同一会话 ID 共同标识一次决策。客户端不应从对话文字推断授权。

| 方法与路径 | 入参与输出 | 运行模式 |
|---|---|---|
| POST `/api/v4/cockpit/sessions` | 空请求体。返回 CockpitAccess，含 token、snapshot、policies。 | dev、live、contest |
| GET `/api/v4/cockpit/sessions/{session_id}/updates?after=N` | 令牌、会话 UUID、可选 cursor。返回 SnapshotUpdate。 | dev、live、contest |
| POST `/api/v3/turn` | TurnRequest。已有会话可带 X-Request-ID UUID，同内容重试返回原始回执。响应 TurnResult，可含 snapshot_cursor、confirmation。 | dev、live、contest，contest 沿用保守写入策略 |
| POST `/api/v4/confirmations/decision` | TurnDecision 的 session_id、confirmation_id、request_id 与 confirm/reject/cancel。返回 TurnDecisionReceipt，含 status、vehicle、真正执行的 outcomes/operations、snapshot_cursor 及后继确认。 | dev、live |
| POST `/api/v4/rules` | ScenarioRule，令牌和会话必须匹配。返回 ScenarioSnapshot。 | dev、live、contest 的受控本地会话 |
| POST `/api/v4/commands` | TaskCommand，含 task_id、version、request_id。执行确认时须带服务端确认 ID。返回 ScenarioSnapshot。 | dev、live、contest 的受控本地会话 |
| GET `/api/v4/sessions/{session_id}` | 原场景状态和 trace，令牌必需。 | dev、live、contest 的受控本地会话 |
| POST `/api/v4/sessions` | 原模拟会话创建，返回 ScenarioAccess。 | dev |
| POST `/api/v4/events` | ScenarioEvent，来源须为 simulator，时序及版本须有效，令牌必需。 | dev |
| POST `/api/v3/speech/transcribe`、`/api/v3/speech/synthesize` | 原音频或文本契约。模型和语音配置语义由原 health 保留，动态语音状态通过快照提供。 | 原 V3 运行边界 |

服务端内部接入点 `ScenarioHub.observe(event)` 仅接受 live、会话已注册且来源为 real 的观测。受控 provider adapter 持有此能力。该方法通过同一事件验证、会话锁及任务状态机进入系统，不接收普通 HTTP 输入。算法 adapter 用 `ScenarioHub.set_journey(plan)` 发布和车辆及遥测版本相符的结果。

- 403 表示会话令牌无效、跨来源或运行模式阻止。
- 404 表示任务或确认不存在。刷新会话，核实完成状态后再操作。
- 409 表示幂等 ID 冲突、旧版本、非法转换或旧事件。重新读取快照再决定是否提交。
- 413 表示超过接口请求限制，422 表示字段校验失败，429 表示会话、任务或历史记录达到上限。
- 确认的终态在回执 status 中区分 completed、failed、expired、stale、rejected、cancelled。HTTP 成功只说明决策已处理。
- 连接中断后查询快照。重复相同 ID 的已处理决策得到同一回执，改变内容则 409。回执有界，删除后的已消费确认仍不能执行。旧 V3 的普通写请求若省略 X-Request-ID，维持旧的非幂等行为。在运行中断线不能证明服务端终止了已提交的操作。

## 车辆、来源与能源

Vehicle 为唯一可写状态。temperature_c 为原主驾设定值，16–30°C。volume 为 0–100% 整数，climate 为 comfort/fan/dry，playing 为模拟媒体状态。可选 cabin 采用 CabinControls，其字段为副驾设定温度、空调开关、百分比风量、fresh/recirculate/auto 循环、主副驾座椅的 0–3 级加热/通风、四个车窗开度百分比、氛围灯亮度百分比与 RGB 颜色。缺失为未支持或未知，不默认零。写入通过 ControlField、Vehicle.control_patch、ToolContext 和 Executor。调用者禁止直接维护副本或自行写 revision。证据保留实际前后值并可撤销同乘员控制。

VehicleTelemetry 是观测，不具备控制字段或提交权。ScenarioEvent 绑定观测车辆基线版本、独立会话序号和时间。SOC 与预计到站余量以百分比表示，电池容量使用 kWh，能耗使用 kWh/100km，车速使用 km/h，停车时速度必须为 0 或未知。位置包含经纬度、CRS（wgs84/gcj02）、来源、观测时间及精度米。时间使用带偏移的 ISO 8601。缺失的遥测值保持 null。实时场景以 60 秒观测窗口与可选 valid_until 中较早者为限。

Provenance 区分 real、simulated、estimated、cached、unavailable。observed_at、valid_until 仅在有来源时填入，后者必须晚于前者。degraded 标记降级，unknowns 只列出未知字段。V3 source 不变，真实 POI 附真实来源，未知资费不从高德通用 cost 推断。停车空位、充电功率、可用桩数未返回时保持未知。缓存或降级天气不得满足确认的条件。

EnergyEstimate 绑定观测状态版本和遥测序列。usable_range_km 需有效 SOC、容量、能耗、余量和明确假设。计算上限为 `容量 × max(0, SOC百分值 − 安全余量百分值) ÷ 百公里能耗`。JourneyStop 包含位置、停留秒数、可选到达期限及充电可用性来源。JourneyCandidate 包含路线 geometry、距离米、时间秒、耗电 kWh、到站余量百分比、via、violations、unknowns。JourneyPlan 验证时间窗、途经顺序、余量和能源依据，并与会话绑定。充电可用性带明确期限和来源，未知时不得选作已确认补能点。生产算法负责路径、分段消耗和运行中的重新规划。

## 快照、确认及任务

- Vehicle.revision 表示车控提交次数。ScenarioEvent.sequence 表示观测序号。TaskRecord.version 表示任务状态版本。ResultView.revision 是对话视图修订。CockpitSnapshot.cursor 是会话内变更游标。不同计数器不能互相替代。
- SnapshotUpdate 包含 reset、cursor、changes、snapshot。首次读取不传 after，拿完整快照。正常增量用上次 cursor，最近 64 次变化以类别及游标返回，同时给最新完整快照。无变化时 snapshot=null。过旧或超前的游标返回 reset=true。游标只在原会话有效，前端按当前 sessionId、请求代次、已知 cursor 丢弃迟到响应。
- CockpitSnapshot.view 是最近有效对话卡片。journey 是独立算法计划，journey_stale 标记车控或遥测基线已变。tasks、confirmations 提供待办。services.speech_input/speech_output 各自为 unavailable、unverified、ready 或 degraded，附 observed_at 和原因。
- TurnConfirmation 显示 tool、target、提交 parameters（arguments）、final_value、impact、speaker、requires、条件依据、vehicle_revision 和 expires_at。条件依据含原始天气判断、地点、已观察值、来源。服务端保留原计划和前置回执，客户端仅提交决策。禁止自动按“是”或模型输出触发确认，界面有明确的确认、拒绝和取消。
- TaskRecord 的状态转换沿用 active/triggered/pending/running/completed/failed/paused/cancelled/expired，草稿通过注册进入 active 或 paused。合法迁移在 scenarios.py 定义。进入已完成状态并不授予重复执行许可。规则 ID、事件 ID 和命令 ID 在会话内唯一；ID 重试内容必须一致。
- TaskCheckpoint 是进程内权威发布之前的持久化审计记录。磁盘日志有 process_id、session_id、游标、请求摘要、车辆、最新观测、任务及 trace。持久化错误会阻断发布，残缺尾行留存。进程重启产生新的身份空间，旧令牌及确认失效。跨进程状态恢复暂未启用，旧日志中的写入和待确认请求禁止重放。
