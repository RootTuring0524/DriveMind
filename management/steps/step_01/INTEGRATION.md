# Step 1 R1 集成记录

## 成员 A 首次集成 · 2026-12-01

- [PR #5](https://github.com/RootTuring0524/DriveMind/pull/5) 经负责人授权，已合并至 integration/step-01。
- 受审 SHA `7eee8a18b74c67cad431aa0d756e07f986ca3b04`；合并 SHA `5bca547cab1bcd2cfa3b94de3ec7dc31d70b26f9`；合并树与受审树完全一致。
- [PR CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46662025780) success；合并后 CI [46662396651](https://github.com/RootTuring0524/DriveMind/actions/runs/46662396651)，本次核验时状态 in_progress/pending。最终状态以对应 SHA 的实际运行记录为准。
- 负责人独立验收结论：[A_INDEPENDENT_ACCEPTANCE.md](A_INDEPENDENT_ACCEPTANCE.md)。本次只同步管理文件，不修改冻结契约或代码。
- A1/A3 独立有条件通过；A2/A4 等待真实集成。保留相对温度写入禁用，禁止在 B3 锁内复检验证前开启。后续严格八工具、跨域及部分失败、相对指代、WS 偶发取消异常、新版前端和评测仍需真实验证。
- B/C 尚待交付与独立审查；不批准 Step 1 总验收、不合并业务至 main、不授权 Step 2。


## 成员 B 集成 · 2026-12-02

- A 前次合并及同步 CI 46662396651、46662496049 已成功。B [PR #6](https://github.com/RootTuring0524/DriveMind/pull/6) 已合并，最终受审 `53b1306cc5247c611d00a347bd42fa3ca150c3bc`，合并 `3689247b26d845106450fc29a36cc9e2d48e05a8`，树完全一致。
- 双 CI [push 46794276813](https://github.com/RootTuring0524/DriveMind/actions/runs/46794276813) / [PR 46794283752](https://github.com/RootTuring0524/DriveMind/actions/runs/46794283752) success；[合并后 CI 46795053883](https://github.com/RootTuring0524/DriveMind/actions/runs/46795053883) 核验时 completed/success。157 Pytest、1 原回归、契约构建通过。B1–B4 独立有条件通过，见 [验收](B_INDEPENDENT_ACCEPTANCE.md)。
- B3 交接已批准，当前门控未启用。A 接线前确认最新集成 CI success；C 最新独立收尾 f03b7d1，等待 A+B 接线后同步。临时三方组合 170 Pytest、5/6 浏览器（含2 fixture）、23/25 内部 Mock 评测，未作为正式总验收。剩余相对执行门控，真实三方复测待完成。Step 2 未授权，main 不合并业务。


## A+B 专项集成验收 · 2026-12-02

- [PR #7](https://github.com/RootTuring0524/DriveMind/pull/7) 已合并，受审 bbf82279d7345bbcf6f5efc12f994984d4cf2b42，合并 804f0d18d15a154af8aa75aba830d309b55e844e；受审树与合并树完全一致。双CI [46796367898](https://github.com/RootTuring0524/DriveMind/actions/runs/46796367898) / [46796422432](https://github.com/RootTuring0524/DriveMind/actions/runs/46796422432) success，合并后 [46798555180](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180) 核验时 completed/failure。
- 174 Pytest、27专项、1原有浏览器、56次WS复测、契约和构建通过。相对温度经真实 DriveGuard 正常装配启用，事务锁内版本复检与竞争拒绝通过；保留浏览器退出 ECONNRESET 观察事项。B3 交接已归档。见 [专项验收](A_AB_INTEGRATION_ACCEPTANCE.md)。
- C 最新收尾 f03b7d11307e37b2c440fdb515b7454009ec3ded 待同步及最终真实三方联调，正式授权 [C任务](C_INTEGRATION_TASK.md)。A/B 停止独立开发。最终6浏览器/25条评测及总体验收未完成；Step 2 未授权，main 只更新管理文件。


## 合并后回归异常补记（2026-12-02）

PR #7 合并后的 [CI 46798555180](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180) 最终 failure，Pytest 173 passed / 1 failed。原始 job 143178740521 显示主驾相对温度用例 test_relative_command_updates_real_simulator_and_websocket 在 Starlette TestClient WebSocket 上下文退出时抛出 concurrent.futures.CancelledError，未报告业务断言失败；根因尚未确认，后续契约/构建/浏览器步骤未运行。不得将该轮写成通过。已开 [S1-A-WS-TEARDOWN](../../requests/blockers/S1-A-WS-TEARDOWN.md)；C 执行前仍需最新集成 CI success，若失败则停止并报告。A+B 接线的技术验收与 B3 交接完成记录保留，阶段总验收前必须调查并处理或由负责人依据实际证据明确接受该未关闭风险。不得仅靠重跑掩盖失败。管理同步 CI 46798835176 本次查询为 completed/success。


## WebSocket 稳定性专项验收 · 2026-12-02

[PR #8](https://github.com/RootTuring0524/DriveMind/pull/8) 已合并，受审 484b69ec2318af6b187cf28d80fbc22e3c499f49，合并 b19f0f89ea826baa760b22fa398541a3fce52f81，树一致。独立CI 46804684182 / PR CI 46804724231 success；合并后 [46805539380](https://github.com/RootTuring0524/DriveMind/actions/runs/46805539380) 核验时 completed/success。旧实现复现、两项确定性回归、修复后450专项/1760全量/500探针零失败及真实TCP关闭通过；详见 [验收](WS_STABILITY_ACCEPTANCE.md)。原阻塞 [resolved](../../requests/resolved/S1-A-WS-TEARDOWN.md)，Vite ECONNRESET 单独观察。C 须同步包含 PR #8 的最新集成分支并确认CI success，预计189 Pytest、6浏览器、25 Mock评测；真实结果待验。A/B停止独立开发，Step 2 未授权。


## C 最终三方联调正式验收 · 2026-12-02

PR #9 已合并，受审 f800c3861b75c2d02947ef7097ca3172ca6076d7、合并 58f701b9333f6f9b707be9cf15407667f7ad5679，树完全一致。分支CI 46808662418、PR CI 46808696396 success；合并后CI 46810952127 核验 in_progress/pending。189 Pytest、6浏览器、25/25 Mock、90 API复测；冻结47文件无差异。C最终专项获批，三方停止开发。见 [C验收](C_FINAL_ACCEPTANCE.md)、[总体阶段意见](ACCEPTANCE.md)、[冻结方案](FREEZE_PLAN.md)。总体批准与main合并/Tag仍待负责人，Step 2 未授权。
