# Step 1 公共契约草案 R1（R1 已验收冻结；历史文件名保留）

本文件由规划 PR #3 提出，A0 经 PR #4 验收冻结，实际 Pydantic、Schema、OpenAPI、TS 以 gate SHA `510f3ffd3c16ef2e328e51eb00feb83c2f79157d` 为准；B/C 不私自定义公共类型。保持 /api/v1 路径、旧字段语义、错误结构、现有 ToolCall/ToolResult、SecureExecutor.execute(call, permissions) 和 Registry.list() 兼容。新字段用默认值，Pydantic extra=forbid；新增字段以 A0 生成产物为权威。不得手改生成 TS。版本建议 VERSION=0.2.0，HTTP 路径仍 v1。

## 1. VehicleState 扩展
保留 speed_kph、gear、battery_percent、driver_temperature_c=22、media_playing=false、version=0、timestamp。新增：
| 字段 | 类型与范围 | 初始值 |
|---|---|---|
| passenger_temperature_c | 严格整数 16–30 | 22 |
| fan_level | 严格整数 0–5 | 2 |
| driver_seat_heating_level | 严格整数 0–3 | 0 |
| ambient_light_on | 严格布尔 | false |
| media_volume | 严格整数 0–100 | 30 |

每次成功写入（包括设置同值，沿用 Bootstrap 语义）version+1、UTC timestamp 不倒退；查询和拒绝不更新。WS 仍为 vehicle_state 全量快照；前端断线后显示未知/过期连接，重连接收权威快照，不能假定所有中间版本均收到；后端重启版本可重置，不做跨进程单调性保证。

## 2. 固定工具接口

名称必须符合当前 Identifier，不使用点号。无额外字段，数值不得强制转换字符串或布尔。返回沿用 ToolResult；所有 write 权限 vehicle:control，当前 speed_kph>0 一律拒绝，不放宽已有策略。query vehicle:read。所有工具均仅操作仿真。

| name | 参数（精确键） | 允许变更字段 |
|---|---|---|
| get_vehicle_state | {} | 无 |
| set_driver_temperature | temperature_c: int 16–30 | driver_temperature_c |
| set_media_playback | playing: bool | media_playing |
| set_passenger_temperature | temperature_c: int 16–30 | passenger_temperature_c |
| set_fan_level | level: int 0–5 | fan_level |
| set_driver_seat_heating | level: int 0–3 | driver_seat_heating_level |
| set_ambient_light | enabled: bool | ambient_light_on |
| set_media_volume | volume: int 0–100 | media_volume |

ToolSpec 可加 domain（vehicle/climate/media/seat/lighting，默认 vehicle），不暴露执行 callable。B 负责内部 RegisteredTool 扩展，绑定可信注册定义、严格参数类、候选状态处理器、独立期望差值验证规则；启动时注册，重复名称失败，禁止模型动态加载代码/网络/任意工具。保持 Registry()、get/list 接口及 DriveGuard(registry, transaction) 构造兼容；若必需修改装配由 A 负责。没有确认能力的敏感工具一律阻断，暂不开放确认执行。

## 3. 多步计划与结果
- ExecutionPlan.calls：list[ToolCall]，0..6，顺序数组，call_id 唯一；不引入 DAG、并行、变量引用、循环或补偿；格式/数量/重复 ID 先校验，非法计划不执行。
- ToolCall 新增 expected_state_version: int | None = None（非负严格整数）；仅服务端在相对指令读取实时状态后绑定，模型适配器从外部只接受工具 name/arguments，不接受外部指定版本或权限。B 在 Simulator 事务锁内、提交前核对，旧版本返回 stale_state_version、DENY，不写入、不自动重试。
- RequestStatus 枚举 success / partial / failed / clarify；OutcomeStatus 枚举 succeeded / failed / skipped。
- 新 ToolOutcome：call_id UUID、tool_name Identifier|null（注册名才公开于显示/追踪，未知为 null）、status OutcomeStatus、result ToolResult|null（尝试过才有）、error ErrorDetail|null（失败或跳过原因）。skipped 使用 code=prior_step_failed，result=null。模型原始参数和原始内容不写入追踪/计划展示。
- AgentResponse 新增 status: RequestStatus|null = None、outcomes: list[ToolOutcome] 默认空（A0 过渡仅兼容旧单步运行；A1 后所有正常响应必须填写 status）。旧 success、message、tool_result、error 保留；tool_result 为最后一个实际尝试的结果，不能覆盖前面成功状态；旧单步完全兼容。success=true 仅全部计划步骤成功；partial=前面至少一成功、后面失败；failed=首次失败或模型/计划异常；clarify=无可执行计划或不明确引用。error 为首个真实失败或澄清原因，不得返回整体成功掩盖部分失败。
- 逐步按顺序 await SecureExecutor.execute；成功继续，DENY/CONFIRM/CLARIFY/工具失败即停止后续并返回 skipped。已有成功不回滚，UI 清楚展示。无写操作重试。模型格式错误/超长计划/重复 ID 无副作用；未知合法名称交给 DriveGuard 拒绝（维持现有回归）。拒绝原因不得泄露原始未知名、参数或异常详情到追踪；保留现有 ToolResult.name 兼容字段，前端只显示受控 tool_name。
- TraceEvent 增加 call_id: UUID|null、step_index: int|null（0-based）；保持原 stage model/tool/request；对每次实际尝试记录真实决策、耗时，skipped 可以在 outcome 表达，不伪造工具耗时。追踪按 request/session 关联；模型 token 缺失为 null。

## 4. 上下文与 UI
- UIContext 保留 screen、selected_entity；P0 语义 ID 仅 driver_temperature / passenger_temperature（可展示其他工具控件 ID 但不作为权限）。screen=cockpit。选中项仅用户提供的非权威提示，不自动执行，不提升权限；未知 ID 忽略或澄清。
- 新 ContextSnapshot（服务端内部公共模型）：temperature_reference: Literal['driver','passenger']|None=None；vehicle_state: VehicleState|None=None。ModelRequest 新增 context: ContextSnapshot|None=None；ModelRequest.ui_context 仍保留；不让 AgentRequest 接受 context、权限或伪造历史。
- A 保持 ContextManager.resolve(request) 旧接口兼容（可新增方法/内部类），给 Runtime 注入只读 VehicleStateStore，服务端会话记忆仅保存最近成功温度操作的目标、受控关联及时间；按 session_id 隔离、容量上限 256、TTL 建议 30 分钟、每会话串行/全局容量有界；避免无限锁/缓存。失败、拒绝、未知命令不写成功记忆；若存在歧义（最近多个温度目标同次被改、UI 指示冲突）澄清，不随意猜。明确用户绝对目标优先。相对温度用当前权威数值和读取时 version，非历史温度；生成唯一绝对调用并带 expected_state_version；无依据/过期/冲突返回 clarify，越界经安全层拒绝。相对指令只支持单一温度目标/单步，混合复杂引用延期；不把用户文字/外部数据放入系统指令。
- P0 Mock 支持全匹配的单句和由逗号、顿号或“并/并且”连接的已支持命令（最多 6）。只接受全句各子句均明确的绝对指令，未知子句整体澄清，不只执行匹配前缀。基础表述：将主/副驾驶空调调到N度、将风量调到N档、将主驾驶座椅加热调到N档、打开/关闭氛围灯、将媒体音量调到N、播放/暂停媒体、查询当前车辆状态；“再低两度”“再高两度”及明确整数中文/阿拉伯数字的约定范围。Mock 明确是确定性测试实现，不代表真实语言理解。100°C 等数值应形成工具提案后由安全层拒绝，不能被截断为成功。
- OpenAI compatible provider 接受同一 response message 中 0..6 个标准 function tool_calls；严格解析 JSON 对象、格式、数量和受控 ID，保持 mode/token/错误，不将原始模型自由文本当权限或工具；保留 probe 不带 tools；不默默降级。A 对上下文仅发送最小必要结构，不发送密钥/原始历史；实际外部 API 仍待补验。

## 5. API/事件/前端交接
- 不增加直接写状态 API：GET /api/v1/health、/vehicle/state、/tools、/traces?session_id、POST /api/v1/chat、WS /ws/events 保持；统一原错误响应及本机 Host/Origin 限制。阶段不扩大网络暴露。
- C 从生成的 components['schemas'] 获取类型，使用 outcomes/status，过渡时显示旧 tool_result；不得自造后端接口。UI 手动控件若实现，生成明确的现有 chat 指令进入同一安全路径，不直接 PATCH/执行工具。
- A0 生成全部 JSON Schema、OpenAPI、TS（新增 ContextSnapshot、ToolOutcome 等进入生成列表）；fixtures 以合法样例覆盖 state、plan、response、拒绝/partial、WS；可新增具名 fixture。基线测试仍通过，且新增契约校验覆盖非法计划、重复 ID、字段范围、旧构造默认值。版本及生成产物同步，A 把确切 gate SHA 与字段/fixture 记录于 A_REPORT/PR。
- A0 不要求立即实现 A1/B/C 的运行能力；不得将扩展 schema 当已实现。任何接口语义变动在负责人批准 change request 后统一由 A 变更并生成，不允许成员互相绕过。



## 冻结与交接

版本 0.2.0；A0 已完成。未批准的契约变更不得由任何成员实施。阶段运行能力仍由 A1–A4、B1–B4、C1–C4 实现，冻结结构不等于功能通过。
