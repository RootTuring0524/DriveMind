# Bootstrap 验证记录

代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。2026-12-01 在 Debian 13 x86_64 云实例验证，Python 3.12.14、Node.js 24.22.3、npm 11.19.1、Chromium 156.0.8078.79。下列 Python 命令使用项目 `.venv/bin/python`。

| 验收项 | 实际命令或验证路径 | 结果 |
| --- | --- | --- |
| 安装、锁及依赖一致性 | 全新 Git 归档中运行 `sh scripts/setup.sh` 与 `python -m pip check` | 安装 28 个 Python 包与 96 个 npm 包，无破损依赖 |
| 前后端启动与操作 | `sh scripts/start.sh backend`、`sh scripts/start.sh frontend` | Health、座舱 HTML 与入口模块返回 200。经 Vite POST 指令后，后端读取温度 26°C、版本 1 |
| 公共契约 | `python -m scripts.contracts.validate_contracts` | JSON Schema、OpenAPI 及生成的 TypeScript 同步 |
| 请求契约、Mock、模拟兼容协议和故障 | `python -m pytest -ra` | 27 项通过，无失败或跳过。本地 HTTP 服务验证函数工具参数、认证头及 token；401、503、超时和格式错误有断言 |
| Mock 连通性 | `python -m scripts.doctor --check-model` | Mock 探测通过 |
| 车辆状态安全 | `python -m pytest -ra` | 合法调用、100°C、参数类型、未知工具、权限、运动状态、并发、异常及结果验证均有断言 |
| 安全入口与脱敏 | `python -m pytest -ra` 与路由和源码审阅 | 禁止直接写入、直接工具执行和生产测试重置；检查 Host、Origin 与追踪。Fast Path 尚未暴露控制入口 |
| 前端类型和构建 | `npm --prefix frontend run build` | vue-tsc 与 Vite 通过 |
| 浏览器端到端状态同步 | `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 1 项通过。两个标签页都收到 26°C 的真实推送，100°C 被拒且版本保持 |
| 基础提交安全检查 | `git diff --cached --check`、`git check-ignore`、凭据特征与体积扫描、`npm --prefix frontend audit --audit-level=high` | Git 检查通过，工作目录产物受忽略，扫描未命中常见凭据特征，npm audit 报告 0 项 |
| 三人协作与阶段门控 | 读取 `management/CURRENT_STEP.yaml`、`task_state.yaml`、成员角色与模板 | Bootstrap 全部任务待负责人验收，下一阶段未授权 |

Starlette 的 TestClient 针对当前 HTTPX 后端发出弃用提醒。测试实际完成。启动冒烟脚本清理 Vite 子进程时中断了后台预转换，浏览器测试已另行通过。GitHub 托管 CI、Windows 安装与启动、真实模型连通性未在本机验证。真实模型连通性是负责人验收待确认项。

原始输出 [安装](../../../reports/tests/bootstrap/setup.log) · [启动](../../../reports/tests/bootstrap/startup.log) · [后端与契约](../../../reports/tests/bootstrap/backend.log) · [前端与浏览器](../../../reports/tests/bootstrap/frontend.log) · [代码变更清单](../../../reports/tests/bootstrap/changes.txt)


## 收尾复核 · 2026-12-01

本轮核对基线为远端 `bootstrap/foundation` 的 `f8404e57b631489fde6d55c2ff45e6f3aa18689d`。负责人确认该提交对应的 **Bootstrap CI 成功**，并在首轮给出有条件通过的验收意见。云机执行 `gh run list` 访问 `api.github.com` 返回 `Forbidden`，因此本轮未独立取得运行 ID 或托管日志。该确认对应基线提交，收尾提交的托管状态单独核对。

| 项目 | 本轮证据与结论 |
| --- | --- |
| 本地回归 | Debian 13 x86_64 上 27 项 Pytest、1 项 Chromium Playwright、契约同步、Vue 类型检查与 Vite 构建均通过。[原始日志](../../../reports/tests/bootstrap/closeout-local.log) |
| 兼容工具闭环 | 本地 HTTP 模拟服务返回工具提案。应用在 `openai_compatible` 模式执行 `set_driver_temperature`，决策为 `ALLOW`，模拟温度 22→26°C，状态版本 0→1，并记录工具追踪。[原始日志](../../../reports/tests/bootstrap/closeout-model.log) |
| 真实模型 | 未配置 `MODEL_API_KEY`、服务地址或模型名，且根目录无 `.env`。显式运行兼容模式探测返回配置错误，未发送外部请求。真实模型连通性与该模型生成工具提案的能力均待验。[负责人验证步骤](CLOSEOUT_CHECKS.md#真实模型与工具调用) |
| Windows | Debian 上 PowerShell 7.6.10 解析两个脚本，均为 0 个语法错误。面向 Windows x64 / Python 3.12 的哈希锁依赖 dry run 成功解析 28 个包。Windows 安装、命令启动、HTTP 与前端运行仍待在 Windows 上实测。[原始日志](../../../reports/tests/bootstrap/closeout-windows.log) · [负责人验证步骤](CLOSEOUT_CHECKS.md#windows-实机) |

[GitHub 核对记录](../../../reports/tests/bootstrap/closeout-github.log) · [负责人验证命令](CLOSEOUT_CHECKS.md)


## 负责人正式复验及批准 · 2026-12-01

受审提交 `66d2357d18aa28e692a0d792096cccea4d28bfc0` 对应 [Bootstrap CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46619562662) 成功（安装、Pytest、契约校验、前端构建、Playwright 均通过），另一次 [CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46617854085) 亦成功。负责人明确批准有条件通过，真实模型及 Windows 实机仍未验证，详见 [正式验收](ACCEPTANCE.md)。未授权 Step 1。
