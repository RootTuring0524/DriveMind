# DriveMind 工程协作

开始工作前阅读 `management/CURRENT_STEP.yaml`、`management/task_state.yaml`、`docs/MASTER_SPEC.md` 和职责对应的 `management/members/*/ROLE.md`、`CURRENT_TASK.md`。成员在独立分支完成获准任务，更新进度、AI 日志和阶段报告，通过 PR 申请验收。负责人按代码、报告和回归证据维护验收记录并批准阶段推进。Bootstrap 验收前禁止开始 Step 1 或发布正式成员需求。

车辆状态写入必须经过 DriveGuard。测试场景只在显式测试实例中重置。模型只产生工具提案。公共契约以 Pydantic 为准，变更先经负责人同意，然后同步 JSON Schema、OpenAPI、TypeScript 和测试。

保留用户现有改动。禁止直接向 main 提交、提交凭据或把跳过的检查写成通过。核心 CI 使用 Mock。
