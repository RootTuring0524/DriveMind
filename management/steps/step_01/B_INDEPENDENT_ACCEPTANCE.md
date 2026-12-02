# Step 1 R1 — 成员 B 独立专项正式验收（2026-12-02）

负责人明确批准 B1–B4 独立成果有条件通过，并授权 [PR #6](https://github.com/RootTuring0524/DriveMind/pull/6) 合入 integration/step-01。已实际合并，未合入 main 业务。

- 原受审 SHA `9a82b2909547bf065d4c8dae9b1533f79fbe5aa4`；实现 SHA `b10c3a4d8772c9121cd678f10b5e23f47376d862`；同步 SHA `2fbbb7fcf9019de6f284fb063e577932f7ecee17`；最终受审 SHA `53b1306cc5247c611d00a347bd42fa3ca150c3bc`。
- PR 基线 `b665094e7d1b2bdbcbd54d8bd492ba5d8e2e6405`，合并 SHA `3689247b26d845106450fc29a36cc9e2d48e05a8`；合并树与最终受审树一致（4b78f09d0da1eba3dbc2a12119824986034c70be）。相对集成基线 51 个新增/修改文件、无删除，B 实现与原受审代码一致，A/C 业务、冻结契约/生成物、CI、锁文件无额外变更。
- 原独立分支 108 通过、1 失败（旧 API 三工具断言）。B 正常合入集成分支，未弱化测试，收尾 157 Pytest、原有 1 Playwright、契约、构建通过。[独立 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46794276813) 与 [PR CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46794283752) 均 success，合并前 mergeable_state=clean。[合并后 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46795053883) 核验时 completed/success，以实际最终记录为准。
- [B报告](https://github.com/RootTuring0524/DriveMind/blob/53b1306cc5247c611d00a347bd42fa3ca150c3bc/management/steps/step_01/B_REPORT.md)；[专项测试](https://github.com/RootTuring0524/DriveMind/blob/53b1306cc5247c611d00a347bd42fa3ca150c3bc/reports/tests/B/step01/targeted.log) 52 通过，新增43项；[收尾全量](https://github.com/RootTuring0524/DriveMind/blob/53b1306cc5247c611d00a347bd42fa3ca150c3bc/reports/tests/B/step01/acceptance-closeout/pytest.log)。审查依据远程源码、断言、日志及 CI，未独立重跑。

| 任务 | 独立验收 | 待最终集成 |
|---|---|---|
| S1-B1 | 通过：可信注册、严格参数、独立处理器与验证规则 | 严格八项真实 API 清单 |
| S1-B2 | 通过：五项新增工具、版本递增、完整 WS 快照 | 三方真实控制回归 |
| S1-B3 | 通过：同锁校验/候选验证/提交、过期版本拒绝、并发同版本只成功一次、权限/运动/确认阻断 | A 正常装配安全接线及真实竞争 |
| S1-B4 | 通过：43 项新增测试、原两类故障注入及未知工具脱敏 | 三方回归、最终评测 |

B 临时 A+B+C 组合（A=b665094、B=b10c3a4、C=f03b7d1）170 Pytest、5/6 Playwright、23/25 内部 Mock 案例；剩余失败为相对执行门控，非正式集成结果。测试装配中主驾 25→23 和跨会话隔离通过，不等同正常装配通过。B3 交接申请已批准进入 A 的有限集成范围，见 [交接单](../../requests/changes/S1-B-B3.md) 与 [A 集成任务](A_INTEGRATION_TASK.md)。当前代码仍保留门控，A 须先确认集成 CI 成功，再按任务接线。不得扩大权限、修改冻结契约或跳过安全测试。真实模型和 Windows 实机遗留不关闭。B 无需重复开发，等待最终联调。Step 2 未授权。
