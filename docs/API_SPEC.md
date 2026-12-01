# HTTP 接口

本机接口前缀为 `/api/v1`，默认监听 `127.0.0.1:8765`。Vite 同源代理保留浏览器 Host。JSON 错误体为 `ErrorDetail`，请求结构校验失败返回 422。

| 方法 | 路径 | 契约与行为 |
| --- | --- | --- |
| GET | `/health` | 进程健康、版本、模型模式。外部模型由诊断命令探测 |
| GET | `/vehicle/state` | 当前 `VehicleState` |
| POST | `/chat` | 接收 `AgentRequest` 并返回 `AgentResponse`。任务拒绝或失败时 `success=false` |
| GET | `/tools` | 注册的 `ToolSpec[]` |
| GET | `/traces?session_id=<UUID>` | 指定会话的有限 `TraceEvent[]` |

直接写状态、执行工具和测试重置不注册 HTTP 路由。详见 [OpenAPI](../contracts/generated/openapi.json) 与 [事件](EVENT_SPEC.md)。
