# 工程总规范

DriveMind 采用单进程模块化单体。规范覆盖 [项目范围](PROJECT_SPEC.md)、[模块边界](ARCHITECTURE.md)、[技术栈](TECH_STACK.md) 和 [验收](ACCEPTANCE.md)。

公共接口遵循 [契约](CONTRACTS.md)、[HTTP](API_SPEC.md) 和 [事件](EVENT_SPEC.md) 规范。模型与车辆工具之间运行 [Model Gateway](MODEL_PROVIDER_SPEC.md) 和 [DriveGuard](SECURITY_SPEC.md)。参阅 [威胁模型](THREAT_MODEL.md)、[测试策略](TEST_STRATEGY.md) 和 [评测规范](BENCHMARK_SPEC.md)。

开发从 [阶段入口](../management/CURRENT_STEP.yaml) 开始。A 负责运行时与集成，B 负责安全与模拟器，C 负责前端与端到端验证。任务验收及推进由负责人确认。
