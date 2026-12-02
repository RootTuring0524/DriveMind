# 当前任务 — C

Step 1 R1：A/B 已合入 integration/step-01，PR #7/#8 已合并，A+B 专项验收通过，B3 交接完成，WebSocket 已知取消竞争修复验收通过。负责人仅授权 [C 最终三方集成任务](../../steps/step_01/C_INTEGRATION_TASK.md)。先核对远程授权、最新集成CI success 及 PR #8 合并 b19f0f89ea826baa760b22fa398541a3fce52f81 为当前集成分支祖先；安全同步原 feature/step01-c-ui-benchmark，保留收尾提交 f03b7d11307e37b2c440fdb515b7454009ec3ded；全量回归（预计189项，以实际为准）、6项浏览器（4真实+2 fixture）和25条内部Mock评测。必要修正仅在 C 所辖范围，真实后端问题提单。提交原分支及面向 integration/step-01 的 PR，等待负责人验收，不自行合并、不进入 Step 2。

[C原需求](../../steps/step_01/C_REQUIREMENTS.md) · [A+B专项验收](../../steps/step_01/A_AB_INTEGRATION_ACCEPTANCE.md)

[WebSocket专项验收](../../steps/step_01/WS_STABILITY_ACCEPTANCE.md) · [已关闭阻塞](../../requests/resolved/S1-A-WS-TEARDOWN.md)
