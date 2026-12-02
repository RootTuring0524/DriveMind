# Step 2 R1 · S2-A0 公共契约与 B/C 接口交接

本提案使用候选契约 **0.3.0**。现行运行版本为 **0.2.0**。负责人专项验收及后续授权以正式状态文件为准。候选 Pydantic 位于 `contracts/v2`，候选 OpenAPI、JSON Schema 和工具目录位于 `contracts/generated/v2`，候选 TypeScript 位于 `frontend/src/types/generated/contracts-v2.ts`。这些模块只定义模型、验证器和 Protocol。线上运行 OpenAPI 仍由现行 FastAPI 装配生成。

## v1/v2 兼容矩阵

| 事项 | 现行 0.2.0 / v1 | 候选 0.3.0 / v2 |
| --- | --- | --- |
| 入口和版本 | `/api/v1`、`/ws/events`、健康版本 0.2.0、现行 TS | 提案 `/api/v2`、`/ws/v2/events`，独立文档和 TS |
| 名称和权限 | 原八工具、`vehicle:read` / `vehicle:control`，冻结模型与未知字段拒绝规则保留 | 原工具 ID 保留，29 个候选工具标明域、权限、副作用、联网和可用性。服务端按授权注册 |
| 调用与顺序 | 最多六步，首失败后 `skipped` | 服务端预算内最多十步，白名单类型条件和依赖。明确未尝试的拒绝、条件假和依赖失败 |
| 回复 | `success`、`tool_result`、`error` 及 `outcomes` 的规则保留 | `reply`、可选 `execution/speech`。普通成功可无工具。已提交前步保留，失败或拒绝后终止剩余步骤 |
| 车辆写入 | Step 1 主副驾相对温度、事务锁内版本复检、拒绝与旧 WS 完整保留 | 提案可指定绝对值或非零差值。内部信封由服务端绑定版本。提交仍需经过 DriveGuard；空调、座舱除湿、风挡除雾为独立状态 |
| 工具结果 | 冻结 `VehicleState` 及原结果形状 | 按 `kind` 区分车辆、地点解析、路线选项及音乐回执状态。外部结果保留实际来源、时间、实体与可选缓存时长 |
| 客户端上下文 | `UIContext` 旧提示和会话语义保留 | 服务端结果集、view、revision、从 1 开始的可见位置及实体 ID。过期、越权或重排后澄清 |
| 用量与评测 | 原追踪字段、六项浏览器及 25 条 Step 1 Mock 数据集保留 | 物理尝试、供应商报告的零值与未知 null、空账本零调用证明、隔离评测及真实有序工具投影 |
| 浏览器事件 | 权威 `vehicle_state` 单一冻结事件 | 候选快照要求完整字段，车辆按 `stream_id+version` 同步。媒体、UI 和语音各自排序 |

保持现有 v1 导入和类型路径。后续消费者显式选择 v2；不得把 v2 字段追加到 v1 响应，或通过把 v2 无工具正常回复塞入 v1 `tool_result` 来迁移。新 `state_version_conflict` 语义对应旧 `stale_state_version`，映射应当在各版本边界进行。

## 成员 B

- **工具目录与注册。** 读取 [候选目录](../../../contracts/generated/v2/tool_catalog.json)。每项的 `parameters_schema` 和 `result_schema` 指向 [JSON Schema 定义集](../../../contracts/generated/v2/contracts.schema.json)，两文件相对路径需一起保留。ToolCall 通过工具名识别参数，未知成员、额外字段与错误数值类型被拒绝。Registry 返回可信 ToolSpec；模式、域和来源校验是必要条件，后续启用仍需服务端能力与授权。原八工具标记为现有模拟能力，此标记仅描述 v1 能力。
- **域和权限。** D01 模拟车辆与候选空调/除雾/车窗，D02 天气及餐饮/商店/医院，D03 歌曲/歌单与模拟试听，D04 路线与可选途经点，D05 加油/充电，D06 停车，D07 本地日程，D08 联系人与模拟通信，D09 Mock 票务查询与报价，D10 仿真诊断。 `base3` 仅前 3 域，`step2_extension` 为 D01–D05，`expanded10` 为十域评测语义。可用性由服务端配置；D06–D10 条目是未来契约，扩展配置不会开启任何新服务。
- **执行安全。** `ToolCall` 仅携带 UUID、名称和严格参数。权限来自可信服务端；只有 `AuthorizedCall` 可承载 `expected_vehicle`，相对温度必须由服务端绑定 `{stream_id, version}`。锁内重检读取版本、权限和候选状态，再原子提交；网络、模型和音频等待均在车锁外。 `ExecutionPlan.validate_for` 校验完整计划、域和步数/调用预算，执行端仍须测量截止时间。条件只能观察前序依赖的已验证天气枚举和数值，未知天气类别或未解歧的地点解析产生依赖跳过。首失败/拒绝后不再尝试剩余步骤；车辆写入或音乐指令是否发出不确定时使用 `write_outcome_unknown` 并停止，禁止盲重试。
- **工具结果。** `succeeded` 与 `failed` 的 `attempted=true` 指业务执行连接已进入；权限/确认/版本保护的 `denied` 和两类跳过都是 `false`。 `ExecutionReport` 要求按计划 UUID 顺序覆盖所有步骤、结果类型符合目录，并保留此前成功。 `Place` 区分直线/驾车米数、秒、人民币分；未知余量、价格和 ETA 保持 null。路线仅用 GCJ-02。 `Provenance` 保留采集时间、供应商和来源；`fixture_id` 仅固定 fixture 使用，缓存保留原来源与采集时间并附缓存年龄。商业曲库授权待决，开发和评测使用合成或已获授权的受控本地素材；票务报价留在固定 fixture，通信不外发。拒绝/失败展示稳定错误码和对人可读提示。
- **服务隔离。** `live` 为真实模型、获准业务和获准地图；`contest` 为真实模型、固定业务 Mock 与合成地图；`dev` 为 Mock 模型和业务及合成地图。域与模式正交，不自动换模型或降级。后续联网前必须验证服务端 `ServiceGrant`、HTTPS、Host allowlist、解析结果及重定向，屏蔽非公网目标；`ServiceGrant` 的字段校验本身不代替网络策略。后续真实 provider 只在负责人授权后装配。

## 成员 C

- **UI 和会话。** 取 `ServerResultSet` 的 session/view、result_set ID、revision、稳定实体 ID、可见顺序与允许属性（包括地址）。客户端提交 `UIReference` 的 ID 和位置，服务端 `resolve` 同时检查作用域、到期时间、顺序和 ID。多标签使用各自 view；失效返回 `clarify/ui_context_invalid`，任何引用都不授予权限。状态卡片区分条件假、依赖失败、拒绝、失败、部分成功、空结果、真实来源和缓存。内部上下文分为近期文本、事实来源与角色、实体、任务、车辆前后值、偏好，并受 TTL、会话及总记录预算约束。事实和 UI 仅供推理，车辆写入仍取权威状态。
- **语音。** 上传元数据含录音和会话 UUID、音频 MIME、实际字节数和毫秒，候选上限为 5 MiB / 30 s，支持 WebM、Ogg、WAV。服务端须校验实际容器、长度、权限；录音无默认持久化。ASR 分 partial/final/low_confidence/cancelled/error，低置信度允许澄清/编辑，最终确认文本通过同一 ChatRequest 进入 Runtime。 `spoken_text` 用口语短句，播放用独立 ID。客户端实际播放后回执 started/completed/stopped/interrupted/error，界面用回执确认完成。停止、打断和防回声由后续装配处理。浏览器和 Windows 的实机能力由后续证据确认。
- **WS。** `vehicle_state` 使用同一个完整权威快照，`ui_result_set` 使用 view revision，`media_playback` 使用会话级媒体 revision，转写/TTS 回执使用各自 recording/playback 的 sequence。客户端在候选流上分别发送 `playback_receipt`（TTS）、`music_player_receipt`（音乐）和订阅消息。发送权限、去重及时间窗由后续应用装配实施。
- **评测接口。** 候选 HTTP 是 `POST /api/v2/evaluation`。候选命令格式 `python -m evaluation_adapter.entrypoint --profile contest`，逐行 JSON 输入和输出，该入口留待后续实现。query 和 reset 使用 `action` 区分。仅 server-provisioned sandbox 可以重置初态或注入独立的 `tool_failure`、`model_timeout`、`model_error`；live 禁注入和 reset。服务端比对 profile、domain_profile、sandbox 与会话，评测 query 使用同一 Runtime。 `actual_calls` 只列有序的实际尝试、参数和结果；计划及跳过由 `execution` 另列。输出 reply、trace、latency_ms、input_tokens、output_tokens、llm_calls 和 usage_complete。T/T0/T2 仅可配置且可为 null，由赛事正式口径确认后再计分。

## A 组账本与共同消费方式

每次物理模型调用写一条 ModelAttempt，包含逻辑 call_id、唯一 invocation_id、从 1 递增的重试次数、真实消息和实际发送的工具 schema、服务商、模型、耗时、成功/错误、供应商报告的输入与输出计数。供应商报告 0 时原样保留，未知或未报告使用 null。真实调用即使输入或输出为 0 也计为一次尝试。Fast Path 零调用由空 attempts、0 次、两项 0 token、complete=true 和无模型 trace 共同验证。失败和重试均计入总尝试，任何一次缺失的维度汇总为 null 且 incomplete。不得用估算冒充真实 token。受控证据只导出合成或合法脱敏且标明脱敏的载荷，禁止采集真实私密输入、Key 或鉴权头。运行期采集、授权存储和脱敏实现留待后续任务。客户端常规回复不携带原始账本。

正反例入口见 [候选样例](../../../contracts/fixtures/v2/README.md)。JSON Schema/TS 表达结构、判别标签、枚举、范围与工具参数。跨字段、TTL、跨对象一致性、顺序与权限来源须用 Pydantic、受信任服务端和后续运行层的验证补齐。成员 B/C 从 A 生成的类型导入，不手动补字段或改生成物。

## 专项复核接口细则

### 出行

- A 通过 `ChatRequest.location` 接收同会话的用户授权位置提示。设备采样含 CRS、采样时间和精度，权限拒绝/超时/不可用可与手动起点同时存在。手动起点可为地址、POI、稳定地点 ID 或用户明确输入的地图点。工具提案只能用 `current_location` 或 `manual_origin` 选择已有提示，或显式提供待解析地址、POI 文本、地点 ID。模型生成的坐标和授权信息不进入调用参数。授权、定位新鲜度、地点 ID 作用域和坐标转换由后续服务端验证。浏览器 WGS84 输入与高德输出 GCJ-02 必须标明；无授权或无有效观测时使用 `location_unavailable` 或澄清。
- B 在 `resolve_place` 返回 `PlaceResolution`。唯一命中有一个坐标与稳定实体 ID，歧义有多个候选，无命中列表为空。地点 ID 由服务端在搜索结果和会话内解析复用，客户端无需重抄经纬度。歧义/无命中时，A 可带着只读解析结果请求澄清；其依赖步骤跳过。C 用已有结果集 ID、view/revision 和实体 ID 提交选择。
- `plan_route` 返回 1–3 条以内的 `RouteOptions`，受请求 `max_routes` 限制。每条路线有独立 ID、同一组已解析起终点及途经点、总米数/秒数和 provider 实际返回的有序 GCJ-02 轨迹。 `segments` 用包含两端的轨迹索引描述路段，可附道路名、指令、路段距离、耗时和交通数据。分段存在时按顺序覆盖轨迹，交通状态已知时必须有观测时间。供应商缺少几何时用 `geometry=null`、空分段并展示可用摘要，禁止画一条假路线；无路返回 `no_route`。现有测试点仅用于标明来源的固定合成样例。

### 权威车况

- B 在 v2 `VehicleSnapshot` 中初始化 `air_conditioning_on`、`dehumidification_on` 和 `defog_on`。空调开关控制空调，除湿是去除座舱空气湿气，除雾是以风挡可视性为目标的独立状态。三个独立工具经 DriveGuard 提交，对应成功结果必须反映目标字段。未具备能力的车窗值可为 null。v1 继续输出冻结字段。
- A/B 通过 `VehicleStateReader` 提供统一快照和已提交操作。相对温度在同一事务锁内校验流 ID 与版本，写入成功按版本推进一次。初始化、重启或隔离沙盒重置时由服务器分配流 ID；隔离 reset 仅接受初始值，客户端无法指定流 ID、版本和时钟。 `VehicleHistory` 记录工具、call ID、提交前后完整快照，单页必须连续。 `next_after` 供分页，游标过期或流不同应给出 `history_cursor_expired` 或 `vehicle_stream_changed`。
- C 收到初始、重新连接或实时更新事件均使用全量快照。同一 stream 只采纳更新版本，重新连接时允许切换到服务端新 stream。断线间隔的已提交操作在 `GET /api/v2/vehicle/history` 查询；游标过期时以最新快照恢复，不合成丢失操作。音乐和 UI 的 revision 不影响车辆版本。

### 音乐与播放器

- `control_music` 和候选 HTTP 请求使用同一命令类型，支持 `select`（仅曲目 ID）、`play`、`pause`、`previous`、`next`；`get_music_state` 读取观察到的当前曲目和状态。切歌以播放队列为依据；客户端不传 URL、文件路径或自授播放权。
- 发出指令返回带曲目及资产句柄的 `MusicDispatch(status=pending)`，HTTP 使用 202。C 将播放器绑定到当前 session 与 player，再按 `command_id`、`playback_id`、`track_id` 及 sequence 回传实际加载、开始、恢复、暂停、结束或错误。选择、上一首和下一首成功加载时回执 `loaded`，真正播放后才回执 `started` 或 `resumed`。同一播放实例只认递增 sequence，结束需要对应播放已开始；后端校验已分派命令及当前有效 player/版本。C 以 `MusicPlayerState` 和媒体 WS 展示实际状态，语音 TTS 回执保持独立。
- 本地合法授权样本或合成音频以服务器注册的 `MusicAsset` 句柄访问，含来源、授权或 fixture 证据 ID、MIME；读取候选二进制端点时仍验证会话对该资产的授权。素材合法性由服务端查验，字段本身不授予播放权。QQ 音乐、网易云及其他商业真实音源待负责人授权；本轮 fixture 只有协议元数据，播放器、素材与网络接入均待后续实现。
