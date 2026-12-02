# Step 1 R1 成员 B 交付报告

- 实现提交 `b10c3a4d8772c9121cd678f10b5e23f47376d862`，分支 `feature/step01-b-tools-security`，PR 目标 `integration/step-01`。 [PR #6](https://github.com/RootTuring0524/DriveMind/pull/6)
- 统一实施基线 `4ed9c2bdc04ae58e1d2ff94e8bd48b32f0e6044a`。冻结 SHA `510f3ffd3c16ef2e328e51eb00feb83c2f79157d` 为祖先，B 实施提交未修改公共契约、生成产物及 A/C 源文件。远程 main 确认为 step_01、revision 1、active、parallel_development，契约已验收，B1–B4 已授权。
- 开工所见 B 基线 CI、集成分支 CI 均通过。C 最新分支 CI 失败于 Playwright。 [B 基线](https://github.com/RootTuring0524/DriveMind/actions/runs/46640332960) · [集成基线](https://github.com/RootTuring0524/DriveMind/actions/runs/46662496049) · [C 分支](https://github.com/RootTuring0524/DriveMind/actions/runs/46675918113)

| 任务 | 实现 |
| --- | --- |
| S1-B1 | `backend/tools/` 使用可信启动定义，绑定公共 ToolSpec、冻结参数类、候选 handler 与独立预期字段映射。原查询、主驾温度、媒体播放迁入域模块。registry 对外返回元数据副本，拒绝重复及无效定义。测试专用工具通过同一个执行和核验流程，注册无须修改中心分发。未做性能估计。 |
| S1-B2 | 副驾空调、风量、主驾座椅加热、氛围灯、媒体音量按冻结契约实现。每次成功写（含同值）版本加一，UTC 时间戳不回退。只读不提交。默认状态来自 A0 VehicleState。mock_data 的四份 JSON 只供严格加载的测试场景，运行时不会自动载入。WS 仍发送完整快照，队列容量为 1。 |
| S1-B3 | DriveGuard 保持同一个 Simulator 锁内完成白名单、严格参数、服务端权限、确认、运动检查、期望版本、独立结果验证及提交。旧版本返回 `DENY/stale_state_version`，无重试。handler 输入为副本，无 Simulator 写接口，验证失败不发布。权限和策略由可信代码决定，两个 YAML 仅说明。私有 Python 方法属于应用内部边界，进程内任意可信代码仍须遵守调用约定。本阶段仅模拟器。 |
| S1-B4 | 43 个新增 Python 用例，覆盖新工具、扩展注册、输入边界、只读、权限、运动、确认、故障、版本竞争、测试重置和事件。原两项 HTTP 失败注入从旧 `proposed_state` 改为替换可信注册的 handler，保留异常与无效候选、无成功、状态不变和不泄露断言，并增加追踪脱敏断言。原未知工具测试保留。 |

## 专项验收收尾

B1–B4 独立技术验收已通过。以受审提交 `9a82b2909547bf065d4c8dae9b1533f79fbe5aa4` 为第一父提交，将远程 `integration/step-01` 的 `b665094e7d1b2bdbcbd54d8bd492ba5d8e2e6405` 原样合入 B 分支，生成合并提交 `2fbbb7fcf9019de6f284fb063e577932f7ecee17`。集成分支已有兼容八项工具的 API 测试。收尾校验确认冻结契约和生成产物一致，A/C 代码及测试与集成分支一致，B 代码及测试与受审提交一致。 [合并核对记录](../../../reports/tests/B/step01/acceptance-closeout/merge-checks.txt)

在 B 分支的合并提交上，用 Mock 执行了下列回归。

| 检查 | 实测结果 |
| --- | --- |
| `MODEL_ADAPTER=mock .venv/bin/python -m pytest -ra` | 157 项通过，含正常装配阻断相对温度执行的测试。 [Pytest 日志](../../../reports/tests/B/step01/acceptance-closeout/pytest.log) |
| `MODEL_ADAPTER=mock .venv/bin/python -m scripts.contracts.validate_contracts` | JSON Schema、OpenAPI 和 TypeScript 契约一致性检查通过。 [契约日志](../../../reports/tests/B/step01/acceptance-closeout/contracts.log) |
| `npm --prefix frontend run build` | TypeScript 类型检查和 Vite 生产构建通过。 [构建日志](../../../reports/tests/B/step01/acceptance-closeout/frontend.log) |
| `MODEL_ADAPTER=mock PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 原有 Chromium 浏览器回归 1 项通过，验证真实请求更新模拟车辆状态及第二个标签页收到 WebSocket 更新。 [浏览器日志](../../../reports/tests/B/step01/acceptance-closeout/browser.log) |

相对温度执行继续由默认门控阻断。B 正式合并后，由 A 负责安全接线。后续审核与 CI 记录见 [PR #6](https://github.com/RootTuring0524/DriveMind/pull/6)。

## 原始实施及临时组合实测

Linux、Python 3.12.14、Node.js 24.22.3、仓库锁定依赖、系统 Chromium；均使用 Mock。临时组合使用 Git 合成树解包测试，未向本地或远程共享分支提交组合结果。

文件归属、冻结契约差异与常见凭据格式检查通过。 [检查证据](../../../reports/tests/B/step01/delivery-checks.txt)

| 检查 | 实际结果 |
| --- | --- |
| B 专项 `.venv/bin/python -m pytest tests/tools tests/simulator tests/security tests/integration/test_agent_security.py -ra` | 52 通过。 [专项日志](../../../reports/tests/B/step01/targeted.log) |
| 合入集成分支前的 B 分支全量 `.venv/bin/python -m pytest -ra --tb=short` | 108 通过、1 失败。唯一失败为 A 所属旧 API 测试把目录断言写死为 3 个工具。实现保持完整 8 个目录。 [原始全量日志](../../../reports/tests/B/step01/full-branch.log) |
| B 分支契约检查、前端构建、Chromium | `.venv/bin/python -m scripts.contracts.validate_contracts`、`npm --prefix frontend run build` 通过；`PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` 通过原有 1 项真实浏览器回归。 [契约与构建](../../../reports/tests/B/step01/contracts-build.log) · [浏览器](../../../reports/tests/B/step01/browser.log) |
| A+B 临时组合全量与实际 API | 157 项 Pytest 通过。真实 API 公开八项工具，五个新 handler 可在同一计划逐步写入；真实部分拒绝保留第一步、拒绝第二步、跳过第三步。默认装配阻断相对温度；测试装配显式启用 A 的开关并使用真实 DriveGuard，验证 25°C → 23°C、跨会话澄清。 [全量日志](../../../reports/tests/B/step01/merged-regression.log) · [测试脚本](../../../reports/tests/B/step01/merged-smoke.py) · [运行记录](../../../reports/tests/B/step01/merged-smoke.log) |
| A+B+C 临时组合 | 170 项 Pytest 通过，契约和构建通过。Chromium 5 通过（3 项真实、2 项 fixture）、1 失败（真实相对温度）；内部 Mock 评测实际执行 25 案例，23 通过、2 失败，失败于相对执行未启用，命令按失败退出。 [组合提交](../../../reports/tests/B/step01/abc-parents.txt) · [Pytest](../../../reports/tests/B/step01/abc-pytest.log) · [契约与构建](../../../reports/tests/B/step01/abc-contracts-build.log) · [浏览器](../../../reports/tests/B/step01/abc-browser.log) · [逐案例评测](../../../reports/tests/B/step01/abc-benchmark-cases.json) |

## 交接和验收边界

相对温度的正常应用装配由 A 在 B 正式合并后启用，随后由 A/C 使用正常装配重跑端到端和评测。C 分支仍独立，临时合成仅用于验证。真实模型和 Windows 实机未执行，保留 Bootstrap 遗留。Step 1 R1 的正式验收及推进由负责人负责。 [S1-B3 交接申请](../../requests/changes/S1-B-B3.md)
