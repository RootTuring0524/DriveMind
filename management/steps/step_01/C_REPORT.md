# Step 1 R1 成员 C 报告

- 开发分支 `feature/step01-c-ui-benchmark`，PR 目标 `integration/step-01`。
- 开发基线 `4ed9c2bdc04ae58e1d2ff94e8bd48b32f0e6044a`，冻结 gate `510f3ffd3c16ef2e328e51eb00feb83c2f79157d`。
- 实现提交 `5e9de7a8b36bbf60be3689f0cf396f5b618ec381`。
- 远端 main 的 Step 1 R1 处于 active / parallel_development，A0 gate 为 accepted，C1–C4 已授权。A0 验收记录链接至通过的集成 CI。当前 C 分支的托管 CI 查询遇 GitHub API 代理 CONNECT 403，状态未确认。

## 变更与范围

| 任务 | 实现与验证 |
| --- | --- |
| S1-C1 | `frontend/src/views/Cockpit.vue`、车辆与空调组件、vehicle store。展示全部契约车辆字段和版本，初次 GET 让位于 WS 快照，断线保留并标记过期，重连采用完整权威快照。 |
| S1-C2 | agent store、ChatPanel、ExecutionPlan、TraceTimeline。最多保留 20 轮，同一会话保留 UUID，支持新会话。展示实际步骤、决策、错误、版本及请求/调用追踪，保留旧单步结果。UI 选择语义 P1 未实施。 |
| S1-C3 | `benchmark/`、`scripts/evaluate.py`、`tests/e2e/test_step01_benchmark.py`。25 个内部合成场景，隔离 TestClient、会话、前后快照、顺序断言、试验权限标记及失败退出码。 |
| S1-C4 | 保留原 26/100°C 双标签页、拒绝及版本回归，先通过真实 chat 将温度设为 22°C，避免依赖前一用例状态。新增跨域、部分拒绝、相对温度/会话隔离三个真实用例及两个单独标记的 fixture 用例。 |

冻结 Pydantic、TypeScript 产物、后端、依赖锁和共享 CI 无变更。座舱命令统一提交给后端 chat；车辆显示只消费 GET/WS。真实车型、真实模型、Windows 实机和官方评测协议均未验证。

## 实际证据

环境见 [environment.txt](../../../reports/tests/C/step01/environment.txt)。依赖用 `npm --prefix frontend ci` 安装。以下命令从仓库根目录执行。

| 检查 | 当前 C 开发分支 |
| --- | --- |
| `MODEL_ADAPTER=mock .venv/bin/python -m pytest -ra` | 73 通过，含 7 项新增评测测试 |
| `MODEL_ADAPTER=mock .venv/bin/python -m scripts.contracts.validate_contracts` | 通过 |
| `npm --prefix frontend run build` | 类型检查和生产构建通过 |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 1 项真实 Bootstrap 通过，2 项 fixture 通过，3 项真实 R1 失败。共同基线的响应没有 R1 状态，三个用例在状态断言失败。 |
| `.venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output reports/benchmark/raw/step01/results.json` | 0/25，通过率 0%，退出码 1。所有样例实际执行并记录，高阶状态与步骤断言未满足。 |

日志见 [Python、契约与构建](../../../reports/tests/C/step01/checks.txt)、[开发分支浏览器](../../../reports/tests/C/step01/playwright-baseline.txt) 和 [逐轮评测结果](../../../reports/benchmark/raw/step01/results.json)。

## 集成快照诊断

在临时目录将 C 实现叠加到远端集成快照 `b665094e7d1b2bdbcbd54d8bd492ba5d8e2e6405`，真实启动 A 已接入的后端及 C 前端。本次验证没有改动集成分支。

- Playwright 通过 2 项真实用例（原回归、空调加媒体跨域双标签页）和 2 项 fixture。部分失败用例的前一步提交和后续跳过已出现，但副驾工具未注册，未产生预期的参数越界拒绝；同会话相对温度未执行。两项真实用例失败。
- Mock 评测通过 12/25（48%），退出 1。13 个失败含五个新增工具未注册，以及相对执行返回 `relative_execution_unavailable`。评测百分比仅用于本地内部回归。
- 阻塞解除条件为 B1–B3 的工具/策略注册、扩展状态写入及锁内版本复检接入 A 的运行时。届时重新运行全部 Playwright 与 25 条评测，核对部分执行的错误码、状态差、版本及会话隔离，然后提交 C4 最终验收证据。

[组合来源](../../../reports/tests/C/step01/integration-composition.txt) · [组合浏览器日志](../../../reports/tests/C/step01/playwright-integration-composition.txt) · [组合评测原始数据](../../../reports/benchmark/raw/step01/integration-composition.json)

## 提交与 PR

C 分支已通过 Git HTTPS 推送。随后执行 `gh pr create --base integration/step-01 --head feature/step01-c-ui-benchmark`，GitHub GraphQL 请求由云环境出口拒绝（Forbidden），PR 未创建。[打开 GitHub 比较页](https://github.com/RootTuring0524/DriveMind/compare/integration/step-01...feature/step01-c-ui-benchmark?expand=1) 可在已登录且具备权限的环境提交 PR。

## 独立专项收尾

受审起点 `590237bbf121638f9c76bb15113b9b889e99f84a`，专项代码提交 `1c3aceec4d3f8fcf927df165e8a333be2ae1343c`。

- 评测根据步骤状态识别实际尝试。失败且没有有效 `ToolResult` 的步骤仍须有匹配的工具追踪，并记录空安全决策；跳过步骤不计为尝试。已有 25 个样例的预期保持不变。
- 应用启动、单轮请求或关闭异常均记录原因。CLI 将异常样例标记为失败，继续运行后续样例，报告保留已采集的结果。无 Git 元数据时仍可写报告。
- 专项 13 项、全量 79 项 Pytest 通过。公共契约校验、前端类型检查及构建通过。[复跑日志](../../../reports/tests/C/step01/closeout/checks.txt)
- CLI 复跑覆盖 25 个样例、30 轮。C 分支 0/25；临时将 C 代码叠加到集成快照 `b665094e7d1b2bdbcbd54d8bd492ba5d8e2e6405` 后为 12/25。集成组合的失败仍包括 `unknown_tool` 与 `relative_execution_unavailable`，两轮评测均按失败退出 1。[C 分支原始结果](../../../reports/benchmark/raw/step01/closeout/results.json) · [组合原始结果](../../../reports/benchmark/raw/step01/closeout/integration-composition.json)
- Chromium 复跑未改动浏览器用例。C 分支通过 1 项真实回归和 2 项 fixture，3 项真实 R1 失败。临时集成组合通过 2 项真实用例和 2 项 fixture，部分拒绝与相对温度两项仍失败。[C 分支浏览器日志](../../../reports/tests/C/step01/closeout/playwright-branch.txt) · [组合浏览器日志](../../../reports/tests/C/step01/closeout/playwright-integration-composition.txt)

等待 B 的五个工具及相关安全策略交付、B3 锁内版本复检验收，以及 A 启用相对温度执行。后续由负责人安排统一联调。

专项证据已推送至 C 分支。面向 `integration/step-01` 的 Draft PR 创建请求返回 `Post "https://api.github.com/graphql": Forbidden`，交由负责人处理。

## 最终三方联调

- 2026-12-02 依据远端 main `b012dfac843dcd9481cf983695226c2a70847079` 的专项任务执行。集成基线 `cf8320436bdb572d154fba54f737d259282a715b` 包含 PR #5–#8，其中 PR #8 合并提交为 `b19f0f89ea826baa760b22fa398541a3fce52f81`。[基线 CI 46805763628](https://github.com/RootTuring0524/DriveMind/actions/runs/46805763628)
- 原 C 分支保留独立收尾 `f03b7d11307e37b2c440fdb515b7454009ec3ded`，通过合并得到测试候选 `cbb74b2c200fd2d0d5951e10a7ae1ae8d62998e1`。本次联调仅生成证据及报告，业务与测试源码无需调整。A/B 源码及回归与集成基线一致，冻结契约和生成类型与冻结提交一致，C 评测数据集保持 25 条。[测试环境](../../../reports/tests/C/step01/final-integration/environment.txt)

| 检查 | 实际结果 |
| --- | --- |
| 全量 Pytest | 189/189 通过，含 C 专项 13 项和 PR #8 两项确定性关闭回归。[原始日志](../../../reports/tests/C/step01/final-integration/pytest.txt) |
| 锁定依赖、契约、类型和生产构建 | `npm ci`、公共契约一致性校验、`vue-tsc`、Vite 构建通过。[原始日志](../../../reports/tests/C/step01/final-integration/frontend-contract.txt) |
| Playwright Chromium | 4/4 真实浏览器、2/2 fixture 通过。两项 fixture 验证部分成功呈现及重连后的低版本状态。[原始日志](../../../reports/tests/C/step01/final-integration/playwright.txt) |
| 内部 Mock 评测 | 25/25、30 轮全部通过，通过率 100%，退出 0。[执行日志](../../../reports/tests/C/step01/final-integration/evaluation.txt) · [完整实际结果](../../../reports/benchmark/raw/step01/final-integration/results.json) |
| WebSocket 稳定性复测 | `tests/integration/test_api.py` 9 项 × 10 轮，共 90/90，通过每轮的两项确定性关闭回归。本地日志未出现 WebSocket 退出 `CancelledError` 或 Vite `ECONNRESET`。[复测日志](../../../reports/tests/C/step01/final-integration/websocket-repeat.txt) |

正常后端装配下，主驾相对温度 25→23°C、副驾 23→25°C，多轮状态写入每次版本加一；独立会话缺少依据时澄清且版本不变。空调与媒体按顺序成功，版本加二，两个真实标签页通过 WebSocket 同步。副驾 100°C 在部分执行中返回 `DENY/invalid_arguments`，媒体跳过，已完成的主驾写入保留，版本只加一。权限拒绝及首步失败均未写入状态。

本地 P0 无阻塞，申请负责人总验收。此前 Vite `ECONNRESET` 还是独立观察项，根因未确认。P1 UI 选择语义、真实商业模型、Windows 实机及官方评测协议延续既有遗留。
