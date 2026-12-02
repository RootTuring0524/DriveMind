# Step 2 R1 · S2-A0 公共契约与 B/C 接口交接

本提案使用候选契约 **0.3.0**。现行运行版本为 **0.2.0**。负责人专项验收及后续授权以正式状态文件为准。候选 Pydantic 位于 `contracts/v2`，候选 OpenAPI、JSON Schema 和工具目录位于 `contracts/generated/v2`，候选 TypeScript 位于 `frontend/src/types/generated/contracts-v2.ts`。这些模块只定义模型、验证器和 Protocol。线上运行 OpenAPI 仍由现行 FastAPI 装配生成。

## v1/v2 兼容矩阵

| 事项 | 现行 0.2.0 / v1 | 候选 0.3.0 / v2 |
| --- | --- | --- |
| 入口和版本 | `/api/v1`、`/ws/events`、健康版本 0.2.0、现行 TS | 提案 `/api/v2`、`/ws/v2/events`，独立文档和 TS |
| 名称和权限 | 原八工具、`vehicle:read` / `vehicle:control`，冻结模型与未知字段拒绝规则保留 | 原工具 ID 保留，新增工具明确域、权限、副作用、联网和可用性标记。开放域不代表授权 |
| 调用与顺序 | 最多六步，首失败后 `skipped` | 服务端预算内最多十步，白名单类型条件和依赖。明确未尝试的拒绝、条件假和依赖失败 |
| 回复 | `success`、`tool_result`、`error` 及 `outcomes` 的规则保留 | `reply`、可选 `execution/speech`。普通成功可无工具。已提交前步保留，失败或拒绝后终止剩余步骤 |
| 车辆写入 | Step 1 主副驾相对温度、事务锁内版本复检、拒绝与旧 WS 完整保留 | 提案可指定绝对值或非零差值。内部信封由服务端绑定版本。提交仍需经过 DriveGuard |
| 工具结果 | 冻结 `VehicleState` 及原结果形状 | 车辆和非车辆结果由 `kind` 区分。外部结果保留真实来源、时间、实体与可选缓存时长 |
| 客户端上下文 | `UIContext` 旧提示和会话语义保留 | 服务端结果集、view、revision、从 1 开始的可见位置及实体 ID。过期、越权或重排后澄清 |
| 用量与评测 | 原追踪字段、六项浏览器及 25 条 Step 1 Mock 数据集保留 | 物理尝试账本和独立评测 query/reset、错误注入、真实有序工具投影 |
| 浏览器事件 | 权威 `vehicle_state` 单一冻结事件 | 候选快照要求完整字段，车辆仍以同一权威模拟器版本为准。媒体、UI 和语音各自排序 |

保持现有 v1 导入和类型路径。后续消费者显式选择 v2；不得把 v2 字段追加到 v1 响应，或通过把 v2 无工具正常回复塞入 v1 `tool_result` 来迁移。新 `state_version_conflict` 语义对应旧 `stale_state_version`，映射应当在各版本边界进行。

## 成员 B

- **工具目录与注册。** 读取 [候选目录](../../../contracts/generated/v2/tool_catalog.json)。每项的 `parameters_schema` 和 `result_schema` 指向 [JSON Schema 定义集](../../../contracts/generated/v2/contracts.schema.json)，两文件相对路径需一起保留。ToolCall 通过工具名识别参数，未知成员、额外字段与错误数值类型被拒绝。Registry 返回可信 ToolSpec；模式、域和来源校验是必要条件，后续启用仍需服务端能力与授权。原八工具标记为现有模拟能力，此标记仅描述 v1 能力。
- **域和权限。** D01 模拟车辆与候选空调/除雾/车窗，D02 天气及餐饮/商店/医院，D03 歌曲/歌单与模拟试听，D04 路线与可选途经点，D05 加油/充电，D06 停车，D07 本地日程，D08 联系人与模拟通信，D09 Mock 票务查询与报价，D10 仿真诊断。 `base3` 仅前 3 域，`step2_extension` 为 D01–D05，`expanded10` 为十域评测语义。可用性由服务端配置；D06–D10 条目是未来契约，扩展配置不会开启任何新服务。
- **执行安全。** `ToolCall` 仅携带 UUID、名称和严格参数。权限来自可信服务端；只有 `AuthorizedCall` 可承载 `expected_state_version`，相对温度必须有服务端绑定版本。锁内重检读取版本、权限和候选状态，再原子提交；网络、模型和音频等待均在车锁外。 `ExecutionPlan.validate_for` 校验完整计划、域和步数/调用预算，执行端仍须测量截止时间。条件只能观察前序依赖的已验证天气枚举和数值，未知天气类别产生依赖跳过。首失败/拒绝后不再尝试剩余步骤；任何车辆写入结果不确定时使用 `write_outcome_unknown` 并停止，禁止盲重试。
- **工具结果。** `succeeded` 与 `failed` 的 `attempted=true` 指业务执行连接已进入；权限/确认/版本保护的 `denied` 和两类跳过都是 `false`。 `ExecutionReport` 要求按计划 UUID 顺序覆盖所有步骤、结果类型符合目录，并保留此前成功。 `Place` 区分直线/驾车米数、秒、人民币分；未知余量、价格和 ETA 保持 null。路线仅用 GCJ-02。 `Provenance` 保留采集时间、供应商和来源；`fixture_id` 仅固定 fixture 使用，缓存保留原来源与采集时间并附缓存年龄。音乐授权待决，仅合成歌曲、歌单和模拟试听；票务报价留在固定 fixture，通信不外发。拒绝/失败展示稳定错误码和对人可读提示。
- **服务隔离。** `live` 为真实模型、获准业务和获准地图；`contest` 为真实模型、固定业务 Mock 与合成地图；`dev` 为 Mock 模型和业务及合成地图。域与模式正交，不自动换模型或降级。后续联网前必须验证服务端 `ServiceGrant`、HTTPS、Host allowlist、解析结果及重定向，屏蔽非公网目标；`ServiceGrant` 的字段校验本身不代替网络策略。后续真实 provider 只在负责人授权后装配。

## 成员 C

- **UI 和会话。** 取 `ServerResultSet` 的 session/view、result_set ID、revision、稳定实体 ID、可见顺序与允许属性。客户端提交 `UIReference` 的 ID 和位置，服务端 `resolve` 同时检查作用域、到期时间、顺序和 ID。多标签使用各自 view；失效返回 `clarify/ui_context_invalid`，任何引用都不授予权限。状态卡片区分条件假、依赖失败、拒绝、失败、部分成功、空结果、真实来源和缓存。内部上下文分为近期文本、事实来源与角色、实体、任务、车辆前后值、偏好，并受 TTL、会话及总记录预算约束。事实和 UI 仅供推理，车辆写入仍取权威状态。
- **语音。** 上传元数据含录音和会话 UUID、音频 MIME、实际字节数和毫秒，候选上限为 5 MiB / 30 s，支持 WebM、Ogg、WAV。服务端须校验实际容器、长度、权限；录音无默认持久化。ASR 分 partial/final/low_confidence/cancelled/error，低置信度允许澄清/编辑，最终确认文本通过同一 ChatRequest 进入 Runtime。 `spoken_text` 用口语短句，播放用独立 ID。客户端实际播放后回执 started/completed/stopped/interrupted/error，界面用回执确认完成。停止、打断和防回声由后续装配处理。浏览器和 Windows 的实机能力由后续证据确认。
- **WS。** `vehicle_state` 使用权威车版本，`ui_result_set` 使用 view revision，`media_playback` 使用会话级媒体 revision，转写/回执使用各自 recording/playback 的 sequence。客户端 `playback_receipt` 在提案双向流上传。重连、去重、时间窗及发送权限由后续应用装配实施。
- **评测接口。** 候选 HTTP 是 `POST /api/v2/evaluation`。候选命令格式 `python -m evaluation_adapter.entrypoint --profile contest`，逐行 JSON 输入和输出，该入口留待后续实现。query 和 reset 使用 `action` 区分。仅 server-provisioned sandbox 可以重置初态或注入独立的 `tool_failure`、`model_timeout`、`model_error`；live 禁注入和 reset。服务端比对 profile、domain_profile、sandbox 与会话，评测 query 使用同一 Runtime。 `actual_calls` 只列有序的实际尝试、参数和结果；计划及跳过由 `execution` 另列。输出 reply、trace、latency_ms、input_tokens、llm_calls 和 usage_complete。T/T0/T2 仅可配置且可为 null，由赛事正式口径确认后再计分。

## A 组账本与共同消费方式

每次物理模型调用写一条 ModelAttempt，包含逻辑 call_id、唯一 invocation_id、从 1 递增的重试次数、真实消息和实际发送的工具 schema、服务商、模型、耗时、成功/错误、供应商报告的输入与输出计数。未知使用 null；零调用用空 attempts、0 次、0 token、complete=true。失败和重试均计入总尝试，缺失的维度汇总为 null 且 incomplete。不得用估算冒充真实 token。受控证据只导出合成或合法脱敏且标明脱敏的载荷，禁止采集真实私密输入、Key 或鉴权头。运行期采集、授权存储和脱敏实现留待后续任务。客户端常规回复不携带原始账本。

正反例入口见 [候选样例](../../../contracts/fixtures/v2/README.md)。JSON Schema/TS 表达结构、判别标签、枚举、范围与工具参数。跨字段、TTL、跨对象一致性、顺序与权限来源须用 Pydantic、受信任服务端和后续运行层的验证补齐。成员 B/C 从 A 生成的类型导入，不手动补字段或改生成物。
