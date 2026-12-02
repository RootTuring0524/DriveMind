# HTTP 接口

本机接口前缀为 `/api/v1`，默认监听 `127.0.0.1:8765`。Vite 同源代理保留浏览器 Host。JSON 错误体为 `ErrorDetail`，请求结构校验失败返回 422。

| 方法 | 路径 | 契约与行为 |
| --- | --- | --- |
| GET | `/health` | 进程健康、版本、模型模式。外部模型由诊断命令探测 |
| GET | `/vehicle/state` | 当前 `VehicleState` |
| POST | `/chat` | 接收 `AgentRequest` 并返回 `AgentResponse`。逐步结果按计划顺序返回 |
| GET | `/tools` | 注册的 `ToolSpec[]` |
| GET | `/traces?session_id=<UUID>` | 指定会话的有限 `TraceEvent[]` |

`status` 为 `success`、`partial`、`failed` 或 `clarify`，只有全部步骤成功时 `success=true`。失败后尚未尝试的步骤为 `skipped`。旧 `tool_result` 反映最后实际尝试，结果不可确认时可为 `null`，已确认的早期结果仍在 `outcomes` 中。用受控的 `outcome.tool_name` 展示步骤。

`/tools` 返回正常 A+B 装配注册的八项 R1 工具。相对温度仍通过 `/chat` 执行，服务端绑定的版本在事务锁内复检，过期返回 `stale_state_version`。API 与 WS 继续限制为本机及同源调用。会话 UUID 用于隔离应用内记忆和追踪，当前按单机使用场景设计。

直接写状态、执行工具和测试重置不注册 HTTP 路由。详见 [OpenAPI](../contracts/generated/openapi.json) 与 [事件](EVENT_SPEC.md)。

## 0.3.0 候选 HTTP

[独立候选 OpenAPI](../contracts/generated/v2/openapi.json) 描述聊天、评测 query/reset、转写上传/取消、TTS 播放控制、v2 权威车况/历史、音乐状态/待执行控制及合法本地音频读取。提案操作标记 `x-implemented=false`，实际应用目前只公开现行 v1 API。评测沙盒由服务端提供，live 禁止 reset 和故障注入。[字段及使用限制](../management/steps/step_02/CONTRACT_DRAFT.md)
