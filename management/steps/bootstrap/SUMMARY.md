# Bootstrap 总结

代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](VALIDATION.md)。

已交付统一契约、FastAPI 与 Vue 座舱、确定性 Mock 与 OpenAI 兼容适配、受控仿真、最小安全执行、追踪、锁定依赖、自动化验证和阶段协作。逐项变更见 [计划](PLAN.md) 与 [源码变更清单](../../../reports/tests/bootstrap/changes.txt)。

`sh scripts/setup.sh` 在全新源码归档安装成功。启动脚本经真实 HTTP 测试，`npm --prefix frontend run build` 通过，浏览器验证真实状态同步。依赖和环境细节见 [启动说明](../../../README.md)。

模型网关与车辆写入隔离。当前状态在内存中，服务仅面向本机。Bootstrap 不定义赛事协议、评分规则、多用户认证或商业模型结果。首轮负责人给出有条件通过意见，并确认远端基线 `f8404e57b631489fde6d55c2ff45e6f3aa18689d` 的 Bootstrap CI 成功。云机 GitHub API 返回 `Forbidden`，本轮未独立取得托管运行元数据。兼容协议至实际模拟器工具链路、本地回归和 PowerShell 语法复核均通过。真实模型与 Windows 实机仍待按 [复验步骤](CLOSEOUT_CHECKS.md) 执行。

## 当前限制与后续方向

| 能力 | Bootstrap 限制 | 后续设计方向 |
| --- | --- | --- |
| 多工具执行计划 | 每次请求最多一个工具调用 | 定义依赖顺序、失败时停止或补偿、每一步状态版本复检与审计 |
| 动态工具注册 | 启动时固定注册三项模拟工具 | 对候选工具做受控注册、版本管理、权限审批和白名单变更审计 |
| 上下文记忆 | 单次请求的消息和 UI 元数据，未保存对话记忆 | 设计隔离的会话存储、保留期限、检索与不可信记忆边界 |
| 身份认证 | 本机单用户模拟权限，会话 UUID 只用于关联 | 建立已认证主体、会话归属和服务端授权策略后再考虑共享部署 |
| 敏感操作确认 | 策略可返回 `CONFIRM` 并阻断，确认流程尚未实现 | 将审批令牌绑定到主体、工具参数和状态版本，限制时效与重放，并在执行前复检 |

上述方向留待后续授权阶段。上述为开发阶段记录，正式验收结论见下文。


## 负责人正式复验及批准 · 2026-12-01

受审提交 `66d2357d18aa28e692a0d792096cccea4d28bfc0` 对应 [Bootstrap CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46619562662) 成功（安装、Pytest、契约校验、前端构建、Playwright 均通过），另一次 [CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46617854085) 亦成功。负责人明确批准有条件通过，真实模型及 Windows 实机仍未验证，详见 [正式验收](ACCEPTANCE.md)。未授权 Step 1。
