# 0.3.0 候选契约样例

这些文件使用人为构造的 ID、语句和来源。它们演示结构校验，现行 v1 样例仍在上一级，实际 v1 应用无 v2 路由和 WebSocket 装配。

| 文件 | 正例 | 反例 |
| --- | --- | --- |
| dialogue.json | 普通回复、天气条件真/假、部分成功、拒绝后跳过及澄清 | 测试从正例变更调用 ID、结果类型与条件，检查伪执行和失败后继续执行 |
| invalid_plan.json | 使用 dialogue 中同一计划 | 前向依赖、动态表达式与模型伪造权限/版本 |
| tool_arguments.json | 25 个候选工具各一个参数正例，涵盖十域 | 测试逐个附加未知字段并拒绝 |
| typed_results.json | 车辆、天气、位置、路线、歌曲和位置列表 | 测试去除 fixture ID、加伪造车辆状态、伪造 live 音乐 |
| context_ui.json | 受限多维上下文和匹配当前可见顺序的 UI 引用 | 过期、实体伪造、会话或 view/revision 不同、顺序变化 |
| usage.json | 真实零调用语义、两次物理尝试且一次用量未知 | 测试将未知报告为零、漏记尝试、模型切换或增加鉴权字段 |
| speech_events.json | 限长音频、可编辑低置信度转写、取消、打断回执和独立事件版本 | 超尺寸；测试加入车辆版本、给取消附文本、错误回执缺少错误体 |
| evaluation.json | query/reset、三类隔离故障、实际顺序与用量未知 | live 注入，测试还覆盖缺少沙盒、跨会话和跳过冒充实际工具 |

加载入口为 `contracts.v2` 模型或联合类型的 Pydantic TypeAdapter。见 `tests/contracts/test_candidate_v2.py`。
