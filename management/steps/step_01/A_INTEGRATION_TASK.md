# Step 1 R1 — A 专项集成任务（A2 / A4 的 A+B 部分）

负责人已批准 B 独立验收并合并 PR #6；B3 锁内版本复检通过独立审查。只授权本专项 A2 安全接线及 A4 的 A+B API 回归，不重复 A0/A1/A3 或代替 C 完成联调。当前 Step 1 R1 保持 active / parallel_development，Step 2 未授权。

1. 核对远程 main 的 CURRENT_STEP.yaml、task_state.yaml、A/CURRENT_TASK.md、本文件、A_INDEPENDENT_ACCEPTANCE.md、B_INDEPENDENT_ACCEPTANCE.md、S1-B-B3 交接申请、PLAN 与冻结契约。确认 PR #6 已 merged，合并 SHA `3689247b26d845106450fc29a36cc9e2d48e05a8` 是当前 integration/step-01 的祖先，冻结 gate `510f3ffd3c16ef2e328e51eb00feb83c2f79157d` 不变；确认最新集成分支 CI success。若 CI 未通过/尚未完成或远程授权不符，停止并报告。
2. 在既有 feature/step01-a-runtime 分支安全合入最新 integration/step-01，保留历史及本地用户修改，不强推。核对 B 的 registry、DriveGuard、Simulator 事务锁实现与测试，确保版本比较与提交在同锁内，过期返回 DENY/stale_state_version、无状态或事件更新、无自动重试。若发现 B3 实际未达门槛，保留保护并报告。
3. 只在 A 所辖装配层（backend/bootstrap.py）接通真实 SecureExecutor 的 relative_execution_enabled=True；必要的 A 侧最小修正须有测试。保持服务器根据权威状态绑定 expected_state_version；不得信任模型/UI/记忆指定权限或版本，不绕过 DriveGuard、不直接写状态、不放宽权限/运动/确认。B 源码、公共契约和 C 前端/评测不改。
4. 将原默认阻断测试等价迁移为正常 create_app 装配下的真实成功与安全拒绝测试。严格 /tools 恰好8项（不再允许3项，移除仅用于过渡的 registry 替身断言或等价迁移）。真实 API 验证主驾25→23、副驾23→25、无依据/跨会话澄清、同会话读取实时权威状态、越界拒绝、过期版本与并发竞争只成功一次/拒绝不写/无重试、失败后 skipped、跨域两步成功、主驾26→副驾100→媒体跳过，核对完整状态、版本、trace、WS。竞争测试用确定性同步点驱动真实 DriveGuard，测试装配/注入须明确标记，不能用替身代替正常装配验收。保留 BOOT-RISK-01/02，复查之前 WS 偶发 CancelledError，不删除/跳过/弱化断言。
5. 执行全量 Pytest、冻结契约一致性、前端构建、原有真实浏览器回归，记录实际结果。C 尚未合并，C 的25条评测和6项浏览器属于随后 C 联调，不宣称已经达标；可在临时组合验证但明确来源 SHA、日志与结果，不能修改或提交 C 代码。
6. 更新 A_REPORT.md、members/A/PROGRESS.md、AI_LOG.md、reports/tests/A/step01/ 下证据，标注本次代码 SHA、基线、测试命令及所有失败。推送原 A 分支，新建指向 integration/step-01 的专项 PR（PR #5 已合并，不重复使用）；无创建权限则报告 SHA 和实际错误。不要修改正式管理状态、不自行合并、不发布 Step 2。完成后停止，等待负责人审查。最终交付：实际提交、PR、测试结果、阻塞与 C 交接建议。
