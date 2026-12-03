# 成员 A Bootstrap 进度

已完成 BOOT-01 至 BOOT-13 基础实现与验证材料，申请负责人验收。代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](../../steps/bootstrap/VALIDATION.md)。

已执行 `python -m pytest -ra`、`python -m scripts.contracts.validate_contracts`、`npm --prefix frontend run build` 及 Playwright 双标签页测试，均通过。主要变更见 [集成报告](../../steps/bootstrap/INTEGRATION.md)。真实模型连通性和 Windows 实机执行待验证。


负责人已批准 Bootstrap 有条件通过，真实模型及 Windows 实机仍待补验。详见 [验收](../../steps/bootstrap/ACCEPTANCE.md)。Step 1 未授权。

## Step 1 R1 · S1-A0 · 2026-12-01

契约候选提交 `51252290753c71adf06525466c42cd7db16c4923`。已完成状态、计划、步骤结果、上下文及追踪的扩展契约，生成 JSON Schema、OpenAPI 和 TypeScript，并添加可反序列化样例。准备申请公共契约专项验收。A1–A4 等待授权。

基线和候选的实测结果、证据及托管 CI 可见性见 [S1-A0 报告](../../steps/step_01/A_REPORT.md)。

## Step 1 R1 · S1-A1 至 S1-A4 · 2026-12-01

实现提交 `097dc7ddae53cd9f545c7e49a0c78b6106639a5d`。

| 任务 | 本轮进度 |
| --- | --- |
| S1-A1 | 完成全计划校验、顺序安全调度、结果与决策核对、部分失败及追踪。真实 Bootstrap 工具已回归 |
| S1-A2 | 完成会话上限、TTL、相对指代和版本绑定。竞争与拒绝路径由版本感知测试替身验证，实际相对写入等待 B3 |
| S1-A3 | 完成 Mock 八工具提案和兼容协议 0–6 步。通过本地模拟 HTTP 与实际 DriveGuard、Simulator 联调旧工具 |
| S1-A4 | 完成 A 侧装配、规范、API/WS 回归及交接。完整八工具、相对写入、新版座舱和评测待 B/C 集成 |

[本轮报告与原始证据](../../steps/step_01/A_REPORT.md)

## Step 1 R1 · A 独立专项验收收尾 · 2026-12-01

按负责人有条件通过的审查意见补齐八项 R1 工具的成功状态校验，修正提交 `e35713b252de09a4fffdb9b6ef7875eece64c766`。缺失或无效状态按 `tool_result_invalid` 处理，后续步骤跳过。38 项定向测试、114 项全量 Pytest、契约校验、前端构建和 1 项 Chromium 回归通过。

A2 的真实相对写入仍受保护，等待 B3 事务锁内复检的实测。真实八工具、新版座舱和评测继续列为 A4 待集成事项。[收尾报告](../../steps/step_01/A_REPORT.md)

## Step 1 R1 · A+B 专项集成 · 2026-12-02

- S1-A2 已在正常应用装配启用相对温度写入。B3 在模拟器事务锁内复检服务端绑定的版本。实测主驾 25→23°C、副驾 23→25°C，确认无依据澄清、跨会话隔离、越界拒绝，以及同版本竞争仅提交一次。
- S1-A4 的 A+B 部分已核对八项实际注册和执行、跨域顺序执行、中途拒绝保留前序状态、完整 API/WS 及追踪。C 的座舱、浏览器场景与评测留待三方集成。
- 集成基线为 `f0b814b37fec23cbc86ab51bd759d22f92a6d4f6`，实现提交为 `90ce24bd2cf60598fc716cb7b7b4aa17de8c1a2c`。[专项报告](../../steps/step_01/A_REPORT.md)

## Step 1 R1 · WebSocket 稳定性专项 · 2026-12-02

复现旧实现关闭时的 TestClient 取消异常与锁竞争下的订阅注销问题，提交最小 WebSocket 生命周期修复 `d167ddfd366d174662a5af7cfd16f527e814c374`。9 项 WebSocket 用例通过 50 轮，全量 176 项通过连续 10 轮，契约、前端构建及原有 Chromium 回归通过。真实 Uvicorn 带连接停机后无订阅或任务残留。准备向负责人提交专项审查，阻塞单保持开放。[专项报告](../../steps/step_01/A_REPORT.md)

## Step 2 R1 · S2-A0 公共契约 · 2026-12-02

提交 0.3.0 候选契约及十域 25 个工具的参数例、兼容矩阵和 B/C 交接。条件计划、结构化结果、会话/UI、模型用量、双向语音、模式与评测由独立 v2 模型和生成物描述。Step 1 的 v1 运行装配和冻结产物通过差异检查。候选专项 103 项、全量 292 项、原有 Chromium 6 项、Step 1 Mock 25/25 均通过。等待负责人专项验收。[A0 报告](../../steps/step_02/A0_REPORT.md)

## Step 2 R1 · S2-A0 首轮审查收尾 · 2026-12-02

在原 PR #13 补齐出行解析及路线、权威车况的空调/除湿/除雾与历史同步、音乐命令与播放器实际回执和供应商零用量。候选目录更新为十域 29 项。全量 Pytest 349 项、原有 Chromium 6 项、Step 1 Mock 25/25 通过，另通过生成一致性和生产构建。等待负责人复核。[A0 报告及原始证据](../../steps/step_02/A0_REPORT.md)

## Step 2 R2 · A1–A4 独立交付 · 2026-12-02

A1 完成四种 OpenAI 兼容模型配置、实发消息用量账本与工具结果反馈。A2 完成 v2 有界调度和守卫端口。A3 验证连续 10 轮记忆、相对温度引用和跨会话隔离。A4 完成 Linux 运行入口、v2 HTTP/WS 和语音、音乐、评测端口独立接线。388 项 Pytest、6 项 Chromium、25/25 Step 1 Mock、契约一致性和前端构建均通过。B/C 真实装配、商业 Key、实机 Windows 和实际第 10 轮模型用量等待后续独立证据。[A 报告](../../steps/step_02/A_REPORT.md)

## Step 2 R2 · PR #14 第一轮审查修复 · 2026-12-02

所有车辆写入已统一绑定权威快照，缺少可信版本时拒绝。成功后中断保留已提交结果和请求 trace，历史不标完成。主副驾驶按角色使用同会话的可信前后值恢复设置。live HTTP/WS 等待可信授权端口，评测传递经验证的 grant。新增 40 项测试，全量 428 项、旧 Chromium 6 项、Step 1 Mock 25/25 及契约/前端检查均通过。等待 PR #14 复核和三方联调。[A 报告](../../steps/step_02/A_REPORT.md)

## Step 2 R2 · A+B 接口专项 · 2026-12-02

基于已合入 B 的 `80212a73f44cddc9dc3ed7945d3b49690b087133`，完成历史游标/换流 409 映射、音乐规范化错误回执和绑定释放。真实 A/B 组件的新增回归 23 项，接口专项共 42 项，全量 544 项。B 原 smoke 6 组且 0 个 A 接口发现，原有 Chromium 6/6 和 Step 1 Mock 25/25 通过。专项 PR 等待验收。[A 报告](../../steps/step_02/A_REPORT.md)

## 2026-12-03 · A4 正式装配

- 从三方集成基线建立 `feature/step02-final-integration`，完成正式同源入口、服务端授权、录音与播报、安全高德代理及现有评测沙盒接线。
- 581 Pytest、16 Chromium、WAV/WebM/Ogg 编解码 3/3、Step 1 Mock 25/25。base3 dev 仍为 7/16，未改数据集。真实服务和 Windows 标记 NOT_RUN，等待负责人验收。[装配报告](../../steps/step_02/A_REPORT.md#2026-12-03--a4-正式装配与非阻塞三方联调)
