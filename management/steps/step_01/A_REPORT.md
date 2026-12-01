# 成员 A 交付报告 · S1-A0

## 提交信息

- R1 发布基线 `5d7b298e543291dece93211e9b984994165869ed`
- 实现及生成物提交 `51252290753c71adf06525466c42cd7db16c4923`
- 分支 `feature/step01-a-contracts`，PR 目标 `integration/step-01`
- 验收申请为公共契约专项审查。正式 contract gate SHA 由负责人审核后发布。

## 实际交付

- 在 `contracts/schemas.py`、`contracts/enums.py` 定义五个扩展状态字段、工具域、计划上限及调用 ID 唯一性、期望版本、请求状态和逐工具结果、服务端上下文、追踪步骤标识。保留原本的只读状态、模型、上下文、注册和安全执行协议签名。
- 为八个约定工具提供七种严格参数模型。保留通用 ToolCall 的原始提案，以便已有 DriveGuard 拒绝未知工具和越界值。五个新增工具只提供契约。
- 以契约版本 `0.2.0` 生成 23 份独立 JSON Schema、OpenAPI 和 TypeScript，保留 HTTP v1 路径及 WS 快照格式。补齐 12 个可反序列化样例，包含全成功、部分失败、拒绝、完整状态及事件。
- 通过旧客户端的实际 HTTP 和 WS 路径验证字段兼容。兼容模型适配器在 A0 仍拒绝多工具提案，旧执行安全逻辑继续生效。[契约与工具交接](../../../docs/CONTRACTS.md)

## 实测与证据

环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、Chromium 156.0.8078.79，默认 Mock。

| 检查 | 结果 |
| --- | --- |
| 发布基线锁定安装、全量 Pytest、契约同步、前端构建、浏览器回归 | 27 项 Pytest、1 项 Playwright，其余检查通过 |
| 候选 JSON Schema、OpenAPI、TypeScript 重新生成与同步检查 | 通过，重新生成无差异 |
| A 负责范围的 Pytest | 57 项通过 |
| 全量 Pytest | 66 项通过，其中 39 项新增。Bootstrap 27 项用例保留 |
| 前端类型检查和构建 | 通过 |
| Bootstrap 浏览器回归 | 1 项通过。双标签页收到 26°C 更新，100°C 被拒且状态保持 |
| 范围、差异和基本凭据检查 | 通过。仅修改 A0 所辖路径 |

原始输出包含现有 Starlette TestClient 弃用提示。GitHub API 对指定发布 SHA 的运行查询返回 `Forbidden`，托管 CI 结论未独立取得。本地回归只记录云机实际执行的结果。

[发布基线](../../../reports/tests/A/step01/s1-a0-baseline.log) · [生成与后端](../../../reports/tests/A/step01/s1-a0-generation.log) · [前端与浏览器](../../../reports/tests/A/step01/s1-a0-frontend.log)

## 遗留与交接

实际多工具调度、服务端会话记忆、版本复检、工具注册扩展、兼容模型多工具执行和前端消费由后续获授权任务实现。真实模型及 Windows 实机沿用 Bootstrap 待验证项。下一步为负责人审查本次契约、样例、兼容回归及托管 CI，再确认 contract gate SHA。
