# 成员 A Bootstrap AI 记录

核对仓库与远程 main，建立 Bootstrap 专用分支，实现契约、模拟链路、UI、CI 和阶段协作。代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](../../steps/bootstrap/VALIDATION.md)。

首轮 `npm --prefix frontend run build` 发现输出时间戳被生成成可选字段，随后更新输出 schema 必填字段规则。首轮浏览器运行暴露 Vite 的 HTTP Host 重写触发服务端 Origin 拒绝，随后保留代理 Host，并以实机 Chromium 双标签页重跑。最终契约验证、构建及 `python -m pytest -ra` 均通过。


## 收尾复核 · 2026-12-01

复核远端基线 `f8404e5`。记录负责人确认的 Bootstrap CI 成功和首轮有条件通过意见，同时保留云机 GitHub API 返回 `Forbidden` 的实测结果。27 项 Pytest、1 项浏览器测试、契约和构建回归通过。本地兼容 HTTP 模拟服务触发了实际温度工具更新。使用 Linux PowerShell 解析安装、启动脚本，通过 Windows x64 目标的 Python 依赖 dry run。已记录真实模型和 Windows 实机的验收命令，以及五项后续扩展边界。正式状态保持待负责人验收。[验证及原始证据](../../steps/bootstrap/VALIDATION.md)

## Step 1 R1 · S1-A0 · 2026-12-01

从精确的远端集成基线创建 `feature/step01-a-contracts`。保持通用 ToolCall 接受原始工具提案，由既有安全入口处理未知或越界参数。将八个标准工具的严格参数形状、计划 UUID 唯一性及结果一致性加入公共 Pydantic 契约。保留旧协议方法，验证兼容适配器仍拒绝多工具提案。

重新生成 JSON Schema、OpenAPI 和 TypeScript，确认重生成无差异。新增 39 项后端用例并重跑 Bootstrap 回归。托管基线运行查询返回 `Forbidden`，独立重跑了基线本地检查。命令和证据见 [S1-A0 报告](../../steps/step_01/A_REPORT.md)。

## Step 1 R1 · A 分支实施 · 2026-12-01

核对统一基线、远端 main 的并行授权和 A0 冻结树。基线 GitHub Actions 查询返回 `Forbidden`，本地复核基线 66 项后端和契约生成。执行器只接收逐个校验后的工具调用，响应保留旧字段并记录首个真实失败。测试包含结果 ID、名称、安全决策一致性与异常状态不确定。

将会话锁与记忆容量放在单机内存环节。相对指代从当前状态读取温度和版本，测试替身覆盖竞争。实际装配保留相对写入保护，避免在 B3 接入前忽略版本。等价迁移 A0 的单工具过渡断言，增加 Mock 与本地兼容 HTTP 多步用例。冻结契约、B/C 源码及正式授权文件均通过差异检查。[验证记录](../../steps/step_01/A_REPORT.md)

## Step 1 R1 · 成功状态防御复核 · 2026-12-01

在受审提交 `b9e33e68c68d255df5e779f33c85d021551decc2` 用新增测试复现空状态成功结果被接受及后续步骤继续的问题。将非空状态要求加到调度器结果检查，使用现有冻结模型复验字段。新增用例区分缺失状态、无效状态、合法状态及扩展工具的无状态结果。

初次与浏览器并行执行的全量 Pytest 出现两项既有 WebSocket 测试的 TestClient 关闭取消异常，保留实际失败输出。串行重跑 114 项通过。冻结契约、相对写入保护和正式阶段文件通过差异检查。[收尾报告与证据](../../steps/step_01/A_REPORT.md)

## Step 1 R1 · A+B 专项接线 · 2026-12-02

通过 GitHub Actions 核实精确集成 SHA `f0b814b37fec23cbc86ab51bd759d22f92a6d4f6` 的 Bootstrap CI 成功，核对 PR #6 的合并 SHA 和冻结契约后在 A 分支执行快进同步。阅读 DriveGuard 版本复检和 Simulator 锁内提交，先重跑 52 项 B 安全与工具测试，再启用 A 装配中的相对执行。

用真实注册替代八工具过渡替身，对正常 `create_app` 覆盖主副驾驶相对温度、当前状态与隔离、跨域及部分失败。竞争/过期测试仅控制读取后的时序，调用实际 DriveGuard 和 Simulator，并检查拒绝时零写入、零事件、零重试。记录 C 全量联调、真实商业模型和 Windows 实机仍待验证。[专项报告](../../steps/step_01/A_REPORT.md)

## Step 1 R1 · WebSocket 关闭排查 · 2026-12-02

核对失败 CI 元数据和负责人留存的堆栈。用 TestClient 和实际 API/WS 状态断言自然复现两次未标记取消，在持有模拟器锁的 ASGI 可控实验中复现旧实现提前退出。修复采用 AnyIO 任务组等待收发结束，注销阶段窄范围屏蔽外层取消。记录 50 轮专项、10 轮完整回归、500 次关闭探针及真实 TCP 停机。浏览器本轮未出现 Vite ECONNRESET，未将它归因于 Python 取消。[专项报告及证据](../../steps/step_01/A_REPORT.md)

## Step 2 R1 · S2-A0 · 2026-12-02

核对远端授权基线 `4304ac502fe10e33d2e8863847ce85043333de88` 与集成 CI 46846149759。采用独立候选命名空间和离线 OpenAPI，分别生成现行 v1 和候选 v2 类型。用目录定义驱动每个候选调用的严格参数，服务端权限、期望版本、沙盒和运行配置使用独立信封。

定向回归保留早期环境与断言修正的失败日志，并复现、修正布尔字面量接受数字的问题。最终在干净实现提交 `6c02024e0b6e123977bcfc275e97ec4077571298` 上验证候选专项 103 项、原有 Pytest 189 项、合计 292 项、契约一致性、前端构建、Chromium 6 项和 Mock 评测 25/25。原始 Mock JSON 记录 clean 工作树。真实商业模型、Windows 和候选接口运行装配仍待验证。[A0 报告与证据](../../steps/step_02/A0_REPORT.md)

## Step 2 R1 · S2-A0 首轮审查收尾 · 2026-12-02

以 PR #13 的 `9b6997460286c8b40c5fa5a1bbe6f16244996e40` 为审查基线。地点选择器把用户位置与模型工具参数分开，消歧后才使用稳定实体 ID。车况采用 `stream_id+version`，新字段统一由完整快照传递；音乐待执行命令单独关联实际回执；供应商报告 0 原样进入用量账本。兼容矩阵同步记录各方消费规则。

初次候选模型调整后，旧 fixture 导致 23 项定向失败并保存原始输出。迁移 v2 样例和强化正反例后定向 207 项通过。干净实现提交 `21d3469558e58ed3f575ec99feaa3f1d7a411761` 上全量 Pytest 349 项、浏览器 6 项、Mock 25/25 和构建、生成校验均通过。评测 JSON 记录 `working_tree_dirty=false`。[本轮报告](../../steps/step_02/A0_REPORT.md)
