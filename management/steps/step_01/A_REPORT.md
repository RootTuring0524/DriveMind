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

---

# 成员 A 交付报告 · S1-A1 至 S1-A4

## 基线与范围

- 统一基线 `4ed9c2bdc04ae58e1d2ff94e8bd48b32f0e6044a`，冻结契约 `510f3ffd3c16ef2e328e51eb00feb83c2f79157d`，实现提交 `097dc7ddae53cd9f545c7e49a0c78b6106639a5d`。
- 开发分支 `feature/step01-a-runtime`，PR 目标 `integration/step-01`。远端 main 的正式记录确认 R1 并行开发授权、A0 accepted。批准记录注明 A0 集成 CI 成功，当前基线 GitHub Actions 查询返回 `Forbidden`。[A0 验收记录](A0_ACCEPTANCE.md)
- 文件集中在 `backend/agent/`、`backend/context/`、模型适配器、`backend/bootstrap.py`、A 的测试与文档。冻结契约、B 业务实现、C 前端和正式任务状态文件的差异检查通过。

## 交付与依赖

| 任务 | 可审查的交付 | 仍待验证 |
| --- | --- | --- |
| S1-A1 | 全计划验证、UUID 唯一性、顺序调用 SecureExecutor、结果 ID 与名称以及成功和安全决策的一致性、部分失败和逐步追踪。实际模拟器验证写入递增、拒绝后停止并保留前一步 | B 新增工具的跨域计划，以及针对副驾驶 100°C 的真实范围拒绝 |
| S1-A2 | 256 会话、30 分钟 TTL、会话串行、UI 与记忆歧义澄清、只读状态附带版本及无模型调用追踪。每次只记忆实际成功的温度目标 | **真实集成阻塞于 B3**。测试替身验证 25→23°C、版本竞争、TTL、交叉会话和容量。A 装配明确拒绝相对写入，等待 B3 锁内版本复检完成后接线 |
| S1-A3 | Mock 八工具完整子句解析，兼容模型按顺序读取 0–6 个函数调用，严格 JSON 及 ID 校验，保留错误、有限重试和 token。用本地 HTTP 模拟上游驱动真实 Runtime、DriveGuard 和 Simulator，验证全成功及中途拒绝 | 真实商业提供方缺少地址、模型名及密钥，BOOT-RISK-01 仍待验证 |
| S1-A4 | A 侧装配、HTTP 和 WS 回归、旧响应字段兼容、规范更新。八工具列表的接口形状已用注册表替身验证 | **整体联调阻塞于 B/C**。核对时两分支仍在统一基线。真实八工具清单、B3 复检、新版 UI、跨域/部分失败浏览器用例及评测待两侧交付。BOOT-RISK-02 的 Windows 实机未验证 |

A0 的单工具过渡测试已等价迁移。仍验证原 HTTP/WS 状态流及旧 `tool_result`，同时检查一步结果的真实状态及调用 ID。原兼容适配器拒绝多工具的过渡测试已更新为验证实际顺序、独立服务端 UUID 及版本字段隔离。原协议探测、温度范围及安全断言继续执行，工具元数据按名称定位。

## 实测与证据

环境为 Debian 13 x86_64，Python 3.12.14、Node.js 24.22.3、Chromium 156.0.8078.79。默认使用 Mock。

| 命令或检查 | 实际结果 |
| --- | --- |
| 精确基线 `pytest -ra` 与契约校验 | 66 项后端与契约校验通过 |
| `sh scripts/setup.sh` | 锁定依赖安装成功 |
| A 范围的 Pytest 命令 | 94 项通过 |
| 全量 `.venv/bin/python -m pytest -ra` | 103 项通过，较基线新增 37 项，0 失败，0 跳过。保留 Starlette TestClient 弃用提示 |
| `.venv/bin/python -m scripts.contracts.validate_contracts` | 通过，生成产物和 gate 内容一致 |
| `npm --prefix frontend run build` | 类型检查和构建通过 |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 1 项 Bootstrap 浏览器用例通过 |
| Git 差异、路径归属、文件体积与基础凭据特征扫描 | 通过 |

[基线与 CI 查询](../../../reports/tests/A/step01/s1-a-runtime-baseline.log) · [安装、后端与契约](../../../reports/tests/A/step01/s1-a-runtime-backend.log) · [构建及浏览器](../../../reports/tests/A/step01/s1-a-runtime-frontend.log) · [集成输入与环境](../../../reports/tests/A/step01/s1-a-runtime-integration-inputs.log)

B3 提供事务内复检后，先在真实集成装配验证版本竞争与无写入，再开放相对写入并迁移保护断言。B/C 三方齐备后重跑八工具、API/WS、端到端和逐条评测。正式验收仍由负责人依据集成 SHA 和 CI 决定。

## A 独立专项验收收尾 · 2026-12-01

负责人对独立成果的审查意见为有条件通过。受审提交为 `b9e33e68c68d255df5e779f33c85d021551decc2`，本轮修正提交为 `e35713b252de09a4fffdb9b6ef7875eece64c766`。

调度器要求八项 R1 车辆工具的成功结果携带非空且符合冻结模型的 `VehicleState`。缺失或无效时，当前步骤以 `tool_result_invalid` 结束，已确认的前序结果保留，后续步骤跳过。被拒绝的结果和无车辆状态返回要求的扩展工具沿用原行为。

| 实测项 | 结果 |
| --- | --- |
| 在受审调度器上执行新缺失状态用例 | 9 项按预期失败，验证原实现接受空状态并继续调度 |
| 修正后的受影响测试 | 38 项通过 |
| 修正后的串行全量 Pytest | 114 项通过，新增 11 项，0 跳过 |
| 冻结契约校验及与 gate SHA 对比 | 通过 |
| 前端类型检查与构建、Chromium 端到端 | 构建通过，1 项 Bootstrap 浏览器回归通过 |

首次并行验证的全量运行有两项既有 WebSocket 用例在 TestClient 关闭时抛出 `CancelledError`。本轮串行全量通过，受审基线对该两项执行 8 次隔离复测也均通过。取消异常的触发原因未确认，保留首次失败输出，复现与并行日志仅清理行尾空白。

相对写入继续受保护。B3 锁内版本复检、真实八工具、新版座舱和评测均待实际集成。测试替身只作为独立测试证据。PR 目标为 `integration/step-01`，正式验收由负责人在集成后判定。

[问题复现](../../../reports/tests/A/step01/s1-a-closeout-reproduction.log) · [首次并行运行](../../../reports/tests/A/step01/s1-a-closeout-parallel-attempt.log) · [串行后端与契约](../../../reports/tests/A/step01/s1-a-closeout-backend.log) · [构建与浏览器](../../../reports/tests/A/step01/s1-a-closeout-frontend.log) · [受审基线 WebSocket 复测](../../../reports/tests/A/step01/s1-a-closeout-websocket-baseline.log)

---

## S1-A2 / S1-A4 · A+B 专项集成 · 2026-12-02

- 集成基线 `f0b814b37fec23cbc86ab51bd759d22f92a6d4f6`，B 合并 SHA `3689247b26d845106450fc29a36cc9e2d48e05a8`，冻结 gate `510f3ffd3c16ef2e328e51eb00feb83c2f79157d`。在原 `feature/step01-a-runtime` 快进同步。已通过 GitHub API 核实 [PR #6](https://github.com/RootTuring0524/DriveMind/pull/6) 及精确基线 [CI 46795293416](https://github.com/RootTuring0524/DriveMind/actions/runs/46795293416) 的成功结论。
- 实现提交 `90ce24bd2cf60598fc716cb7b7b4aa17de8c1a2c`。核查 B3 在 `Simulator._transaction` 的同一锁内比较当前版本、验证候选、提交及发布。先重跑 52 项 B 相关测试，再在 A 的装配层启用相对写入。
- 正常 `create_app` 实测 `/tools` 恰好八项，逐个经 `/chat` 执行。七项写入每次恰好增加一个版本，只读查询不修改状态。实测主驾 25→23°C、副驾 23→25°C，旧会话按当前状态计算，新会话无依据时澄清。
- 正常装配实测主驾 26°C 加媒体播放两步成功，以及主驾成功、副驾 100°C 拒绝、媒体跳过。验证完整快照、逐步追踪、权限、移动状态与越界拒绝。竞争和过期测试只插入时序同步与观测，使用实际 API、DriveGuard、Simulator。竞争恰好一次提交和一次发布，失败方 `DENY/stale_state_version`，无重试。独立过期测试在中间写入后确认拒绝未发布新快照。

| 实测项 | 结果 |
| --- | --- |
| 基线 B 安全、工具、模拟器和 API 安全回归 | 52 项通过 |
| 候选专项定向回归 | 27 项通过 |
| 全量 Pytest | 174 项通过 |
| 依赖安装、冻结契约一致性、前端类型及构建 | 通过 |
| 原有 Chromium 浏览器回归 | 1 项通过 |
| WebSocket 复测 | 7 项分别重复 8 轮，56 次均通过，未复现此前 TestClient 的 `CancelledError` |

运行环境为 Debian 13、Python 3.12.14、Node.js 24.22.3 与 Chromium 156，使用 Mock。保留已存在的 Starlette TestClient 弃用提示。浏览器断言通过后的退出阶段出现 Vite WS 代理 `ECONNRESET`，未出现测试失败，日志保留供复验。

**后续交接**。C 尚未进入本分支。完整 A4、C 侧 6 项浏览器场景及 25 条评测留待三方集成时，以实际座舱验证相对温度、失败后跳过和状态重连。真实模型及 Windows 实机继续作为 BOOT-RISK-01/02。PR 目标为 `integration/step-01`，正式阶段状态仍由负责人维护。

[基线 CI 和 B3 回归](../../../reports/tests/A/step01/s1-ab-baseline-b3.log) · [A+B 全量回归](../../../reports/tests/A/step01/s1-ab-regression.log) · [WebSocket 重复验证](../../../reports/tests/A/step01/s1-ab-websocket-repeat.log)

---

## S1-A-WS-TEARDOWN · WebSocket 稳定性专项 · 2026-12-02

快进原 `feature/step01-a-runtime` 至集成基线 `1375c55cfd457f4769f1d08f6db9f372b4b0bc79`。修复提交 `d167ddfd366d174662a5af7cfd16f527e814c374`。GitHub API 核实 [失败 CI 46798555180](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180) 的合并 SHA 是 `804f0d18d15a154af8aa75aba830d309b55e844e`，Pytest 步骤失败且后续检查跳过。日志下载主机返回 `Forbidden`，CI 用例和退出栈行取自负责人阻塞记录。API 元数据和读取限制已保存。

### 根因及证据

- 在同一锁定依赖上以正常应用装配重复 500 次主驾 25→23°C WebSocket 流程。旧实现两次在业务断言通过后抛出 `concurrent.futures.CancelledError`。这两次应用堆栈都停在连接的 `asyncio.gather(..., return_exceptions=True)`，退出异常为空参数的 `asyncio.CancelledError`。常规框架取消则带有 AnyIO cancel scope 标记。
- 已安装的 Starlette TestClient 退出时先发送 disconnect，再取消自己的 AnyIO scope，最后等待 portal Future。旧连接同时直接取消两个 asyncio 子任务并等待 gather。CPython 的 gather 自身被取消时会用完成子任务的取消异常传播，可能丢掉原 scope 标记。AnyIO 按标记识别 scope 内的取消，未标记的异常传到了 TestClient 的 Future。证据支持应用清理方式与测试框架取消时序发生竞争，未发现单独的依赖版本回归证据。
- 独立的 ASGI 可控测试覆盖先收到 disconnect 和先收到宿主取消。让模拟器锁在注销时仍被占用后，旧实现两种时序都在未注销时退出。这确认了独立于 TestClient 异常表现的应用资源清理缺口。
- 本机异常复现走 TestClient 的进程内 ASGI 路径，没有 Vite 或浏览器。此次 Chromium 回归也未重现先前的代理 `ECONNRESET`。现有结果不能确定那次代理重置的根因或它与本次异常的关系。

### 修复与实测

`backend/main.py` 改用同一 AnyIO 任务组管理收发并等待结束，退出阶段仅屏蔽模拟器订阅注销期间的外层取消。仍只处理已有的正常断开及传输错误，其他异常照常传播。`tests/integration/test_api.py` 新增两种确定性取消测试，原有业务和状态断言全部保留。冻结契约、DriveGuard、A+B 接线、B/C 源码、依赖锁与 CI 配置通过差异检查。

| 检查 | 实际结果 |
| --- | --- |
| 旧实现自然复现 | 500 次中 2 次 TestClient 退出异常，已保留 ASGI 和客户端栈节选 |
| 确定性回归 | 旧实现 2 项均失败，修复后两项均通过 |
| WebSocket 重复回归 | 50 轮，每轮 9 项，共 450 次执行，0 失败 |
| 连续全量 Pytest | 10 轮，每轮 176 项，共 1,760 次执行，0 失败 |
| 修复后 TestClient 探针 | 500 次，0 客户端取消异常，0 未标记 ASGI 取消，0 订阅泄漏 |
| 真实 Uvicorn TCP | 客户端正常断开 1000，宿主带连接退出返回 1012，退出后无剩余订阅或任务 |
| 契约一致性、前端类型检查及生产构建 | 通过 |
| 原有真实 Chromium 回归 | 1 项通过，未出现 Vite 代理重置 |

环境为 Debian 13、Python 3.12.14、FastAPI 0.165.0、Starlette 1.10.0、AnyIO 4.16.0、Node.js 24.22.3、Chromium 156。HTTPX 后端弃用提醒仍存在，未观察到它导致本次失败。结果验证了已知取消时序，在后续集成和其他运行环境中仍需观察。阻塞单保持开放，由负责人审核决定。三方真实座舱及评测、BOOT-RISK-01/02 仍待验证。

[CI 元数据与读取限制](../../../reports/tests/A/step01/websocket-stability) · [50 轮专项](../../../reports/tests/A/step01/websocket-stability/pytest-websocket-50.log) · [10 轮全量](../../../reports/tests/A/step01/websocket-stability/pytest-full-10.log)
