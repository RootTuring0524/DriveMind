# F4 初始综合审查

综合基线 67373fb75f8c74044b0affde101b12eab97f6afe。初始 Push CI 49086030778 与 PR CI 49085997809 失败于前端构建。本地独立复现，TasksPanel.vue 未穷尽新条件与动作的联合类型，v4-cockpit.spec.ts 夹具的 notifications 和 latched 与新生成类型不一致。前端及测试文件归 ZCode，请其在 feature/v4-f4-cockpit 修复；本核心分支保留原始日志。[构建日志](logs/initial-build.txt)

综合基线执行全量 pytest 849 passed。[日志](logs/initial-pytest.txt)

Registry.fast_matches 现在过滤当前目录域，避免 base3 会话意外匹配 all10 工具。针对性测试通过。此修复不解决车控授权接线。

INT-01 仍需 DSH 将 ControlTool 迁移至 WriteAccess。当前服务子类自行覆盖 policy，普通轮次确认目标也只识别旧工具。需要两边在保持统一执行器和字段级校验的基础上联调。

INT-02 至 INT-07 仍需实际完成和验证。候选目前是工作中草稿，尚无三方端到端结论。
