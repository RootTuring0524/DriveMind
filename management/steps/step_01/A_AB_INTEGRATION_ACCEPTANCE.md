# Step 1 R1 — A+B 专项集成正式验收（2026-12-02）

负责人明确批准 A2 及 A4 的 A+B 专项集成通过，授权 [PR #7](https://github.com/RootTuring0524/DriveMind/pull/7) 合并至 integration/step-01。已实际合并，未合入 main 业务；A4 完整验收及 Step 1 总验收仍待 C。

- 基线 `f0b814b37fec23cbc86ab51bd759d22f92a6d4f6`；A 实现 `90ce24bd2cf60598fc716cb7b7b4aa17de8c1a2c`；最终受审 `bbf82279d7345bbcf6f5efc12f994984d4cf2b42`；合并 `804f0d18d15a154af8aa75aba830d309b55e844e`。合并树与受审树完全一致（0cbcd22a678c16f565bb091d020e0c68472de8cb）。
- 相对基线 13 个新增/修改文件、无删除；实际业务接线只修改 backend/bootstrap.py，另含 A 所辖测试、文档及证据。B/C 业务源码、冻结契约及生成物、CI/依赖锁无变更。
- [分支 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46796367898) 和 [PR CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46796422432) success，合并前 clean。[合并后 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180) 核验时 completed/failure，以实际最终记录为准。
- [A报告](https://github.com/RootTuring0524/DriveMind/blob/bbf82279d7345bbcf6f5efc12f994984d4cf2b42/management/steps/step_01/A_REPORT.md)；[专项和全量日志](https://github.com/RootTuring0524/DriveMind/blob/bbf82279d7345bbcf6f5efc12f994984d4cf2b42/reports/tests/A/step01/s1-ab-regression.log)；[WS复测](https://github.com/RootTuring0524/DriveMind/blob/bbf82279d7345bbcf6f5efc12f994984d4cf2b42/reports/tests/A/step01/s1-ab-websocket-repeat.log)。基线 B 专项52、A+B专项27、全量174、原有Chromium回归1均通过；契约、类型、构建通过。7项 WS 重复8轮共56次通过，未复现此前 CancelledError；浏览器退出阶段 Vite ECONNRESET 已保留，继续观察。审查依据远程源码、断言、日志及CI，未独立重跑。

## 验收范围

正常 create_app 装配经真实 DriveGuard 执行八工具（实际 /tools 恰好8项），七写各版本+1、读不写。主驾25→23、副驾23→25、权威状态更新后的相对计算、跨会话无依据澄清、越界/权限/运动拒绝、禁止客户端提供版本与服务端上下文、两步跨域及部分拒绝/跳过、HTTP/WS/trace 通过。并发测试只插入同步观测点，实际版本绑定与真实 DriveGuard/Simulator 执行，同版本竞争仅一次提交及发布，另一方 DENY/stale_state_version，无写入或重试；中间绝对写导致旧相对调用拒绝。B3 接线已验证并完成交接，见 [归档单](../../requests/resolved/S1-B-B3.md)。

A2 通过 A+B 专项，A4 A+B 部分通过；A1/A3 及 B1–B4 仍保留总体阶段集成待验状态。相对温度正式装配已启用但全部安全检查保留。C 独立收尾 `f03b7d11307e37b2c440fdb515b7454009ec3ded` 仍未合并，之前临时三方 170 Pytest、5/6 浏览器、23/25 Mock 评测不是本次正式结果。现批准 C 仅执行 [最终三方联调](C_INTEGRATION_TASK.md)，执行前确认最新集成 CI success。A/B 停止独立开发；真实商业模型及 Windows 实机遗留继续保留；Step 2 未授权。


## 合并后回归异常补记（2026-12-02）

PR #7 合并后的 [CI 46798555180](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180) 最终 failure，Pytest 173 passed / 1 failed。原始 job 143178740521 显示主驾相对温度用例 test_relative_command_updates_real_simulator_and_websocket 在 Starlette TestClient WebSocket 上下文退出时抛出 concurrent.futures.CancelledError，未报告业务断言失败；根因尚未确认，后续契约/构建/浏览器步骤未运行。不得将该轮写成通过。已开 [S1-A-WS-TEARDOWN](../../requests/blockers/S1-A-WS-TEARDOWN.md)；C 执行前仍需最新集成 CI success，若失败则停止并报告。A+B 接线的技术验收与 B3 交接完成记录保留，阶段总验收前必须调查并处理或由负责人依据实际证据明确接受该未关闭风险。不得仅靠重跑掩盖失败。管理同步 CI 46798835176 本次查询为 completed/success。
