# 公共接口增量供总控审查

冻结 F1 接口继续可调用。新增合并前请审查 [Pydantic](../../drivemind/contracts_v4.py)、[OpenAPI 生成类型](../../frontend/src/v3/contracts.ts) 与 [路由](../../drivemind/scenario_api.py)。除恢复入口外，本表均使用同源回环请求及现有 `X-Scenario-Token`。身份能力及旧会话令牌应保存在各自隔离的本地存储中，恢复能力按机密处理，禁止写 URL 或日志。

| 路由 / 接入点 | 请求和结果 | 权限与模式 |
|---|---|---|
| POST `/api/v4/turns/cancel` | `{session_id, request_id}`，其中 request_id 是原 V3 turn 的 X-Request-ID。返回 `{request_id, state, operations, completed_steps, snapshot_cursor}`。状态可为 cancelling、cancelled、partially_completed、finished。 | dev/live/contest。同会话令牌。未识别的请求 404，错误会话 403。 |
| POST `/api/v4/profiles/enroll` | `{session_id, speaker:"driver"}`，返回 `{recovery_key, speaker, identity:"local_simulated"}`。乘客使用独立空会话和 passenger。 | 各产品模式。现有数据为空的会话才能绑定。一次初始授权。 |
| POST `/api/v4/profiles/restore` | `{recovery_key}`，返回现有 CockpitAccess 形状和新令牌、新会话。已暂停任务有 recovery 字段。 | 同源回环、已登记的恢复能力，配置模式一致。旧会话令牌不可用。 |
| GET `/api/v4/profiles/{session_id}/history` | 返回归档摘要、模拟乘员偏好、行程、任务、轨迹、观测和通知。响应的 current_observations 始终为 false。 | 当前绑定的会话/乘员。历史观测原始时标留存。 |
| DELETE `/api/v4/profiles/{session_id}` | 写入撤销标记并关闭当前会话，返回 204。随后恢复能力失效。 | 当前绑定会话、无未完成对话轮次。 |
| DELETE `/api/v4/cockpit/sessions/{session_id}` | 关闭当前会话和授权，返回 204，历史档案可用恢复能力另开会话。 | 当前会话、无未完成对话轮次。超过 30 分钟未活动的会话自动回收。 |
| POST `/api/v4/preferences`、GET 同路径 | 原 session_id、speaker、operation 或查询参数。已登记的相同身份显式 save/clear 时同步归档。 | 已登记的会话仅能访问已绑定模拟乘员。 |
| POST `/api/v4/journeys/change` | `{session_id, plan_id, request_id, expected_cursor, arrive_by}` 是一例。可声明目的地、停靠点和必要停靠 ID。返回包含可选 journey_edit 的 CockpitSnapshot。 | 主驾授权。使用当前 plan_id 和最新游标；调用只记录意图，规划发布由可信服务完成。 |
| POST `/api/v4/notifications/read` | `{session_id, notification_id, operation:"read"}`，也支持 dismiss，返回新 Notification。通过快照游标获取列表。 | 主驾授权，通知稳定 ID 属于当前会话。 |
| GET `/api/v4/cockpit/sessions/{session_id}/planner` | 当前 provider/model/protocol、configured、json_object、thinking。 | 会话授权。状态只读，无运行请求。 |

## DSH 接线

- `Tool.write_access` 声明字段、允许座位与驻车约束。可信程序集成可注册 `Tool.fast_match(text) → Wire 或 None`。完整且唯一的命令可零模型执行。注册函数仍通过 Executor 的参数、座位及停车权限门槛。主动计划的写工具另须有 `scenario="confirm_parked"`。读取工具需显式 `scenario_read=True`（现有 vehicle_status 自带批准）。
- `ScenarioHub.publish_fact(BusinessFact)` 仅服务端可调用。导航接近/到达、停车可用性、能源需求须有来源、观测时间、有效期及当前车辆/遥测序号。导航证据须绑定行程 ID。提供方、模式、时效、排序和重复验证均由后端执行。
- `ScenarioHub.set_journey(plan, edit_id=…, resolved=…)` 处理已有修订。文本目的地须由服务端提供已解析坐标，再验证新路线终点。当前未部署 DSH 文本地理编码或重算服务。
- 工具结果 `$result` 保持原定位字段，且需要显式 requires、唯一地点。真实结果和地点均要有匹配提供方、原观测时间和有效期。缺证据时返回 result_reference_unavailable。

## ZCode 接线

- 发轮次时生成唯一 X-Request-ID。取消用当前会话令牌和原 ID。cancelling 后等待原响应或重查取消回执；若状态为 partially_completed，按 operations 展示真实已提交动作及最新快照，保留原操作撤销语义。
- 规则预览、保存和版本编辑仍使用原路由。新增 `remind`、`steps`、`follow_on` 及新条件。用任务的稳定 task_id 引用，业务结果的 visible_ids 继续只用于原视图。面对同名任务要求明确稳定 ID。
- TaskRecord.recovery 包含 source_session、previous_state、recovered_at 和 requirements。新会话必须在安全暂停状态显示未完成任务，明确恢复再授权。旧确认不能在新会话使用。
- 通知列表在快照，按 expires_at 显示有效项，保留已读、忽略与历史状态。行驶或驻车未知时自动提醒优先级为 low。语音健康继续通过现有快照。
- 登记模拟身份、恢复和撤销的 UI 接线待 ZCode 完成。当前 API 仅处理本地模拟身份能力。撤销后清除本地令牌；历史观测只在归档视图呈现。

## 暂不可用

正式分区业务工具、DSH 自动行程重算、领域查询生产接线、座舱相关 UI、实时模型配置写入和真实 Windows/供应商验收均未交付。行程修订和提醒接口无需借助这些组件即可离线测试。
