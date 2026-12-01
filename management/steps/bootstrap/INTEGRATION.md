# 最小闭环集成

代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](VALIDATION.md)。

座舱提交 AgentRequest，经 Runtime、只读片段上下文和 Mock Gateway 得到 ToolCall。DriveGuard 对统一注册表、参数、权限和当前状态进行校验。工具产生候选状态，在 Simulator 事务内验证后更新权威状态并发布 WebSocket 快照。HTTP 返回 AgentResponse，并记录模型、工具及请求三阶段追踪。

运行 `sh scripts/start.sh backend` 及 `sh scripts/start.sh frontend`，实际请求验证了 Vite 到 FastAPI 的代理路径。运行 `npm --prefix frontend run test:e2e` 验证两标签页联动，26°C 写入真实状态并推送给旁观标签页，100°C 不改变状态。运行 `python -m scripts.contracts.validate_contracts` 验证 Pydantic、JSON Schema、OpenAPI 及 TypeScript 同步。Pytest 进一步检验未知工具和错误结果不会产生成功或写入。


## 收尾复核

在 `f8404e5` 上将本地模拟 HTTP 服务接入 OpenAI 兼容适配器，调用真实应用的 `/api/v1/chat`。兼容服务返回 `set_driver_temperature` 提案，经 Runtime 与 DriveGuard 执行后，读取 `/api/v1/vehicle/state` 得到 26°C、版本 1，且会话追踪记录工具决策 `ALLOW`。真实商业提供方的调用仍待验证。[本轮验证](VALIDATION.md#收尾复核--2026-12-01)
