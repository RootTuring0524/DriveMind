# Step 1 R1 — WebSocket 稳定性专项正式验收（2026-12-02）

负责人明确批准专项修复验收通过，[PR #8](https://github.com/RootTuring0524/DriveMind/pull/8) 已实际合并至 integration/step-01。原 S1-A-WS-TEARDOWN 关闭并归档；不等同于 Step 1 总验收。

- 基线 `1375c55cfd457f4769f1d08f6db9f372b4b0bc79`；实现 `d167ddfd366d174662a5af7cfd16f527e814c374`；最终受审 `484b69ec2318af6b187cf28d80fbc22e3c499f49`；合并 `b19f0f89ea826baa760b22fa398541a3fce52f81`。受审树与合并树完全一致（8461a8f398131bb8dc8c16684365c22259a534a4）。14 个新增或修改文件、无删除，业务修复仅 backend/main.py，新增测试在 tests/integration/test_api.py；A 报告及原始证据齐全，冻结契约、DriveGuard、B/C 源码、CI及依赖锁未修改。
- 原失败 [CI 46798555180](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180) 保留：173 passed / 1 failed，WebSocket 上下文退出 CancelledError。旧实现正常装配 500 次中复现2次，另2项可控注销竞争测试在旧代码均失败。证据支持 asyncio gather 与宿主取消时序竞争、注销等待锁期间可能被中断；不是仅靠重跑。
- 修复采用 AnyIO task group 管理连接收发，退出等待子任务结束，仅订阅注销使用短范围取消保护；其他未知异常不吞掉。两项确定性回归通过、原业务断言保留。
- [50轮专项](https://github.com/RootTuring0524/DriveMind/blob/484b69ec2318af6b187cf28d80fbc22e3c499f49/reports/tests/A/step01/websocket-stability/pytest-websocket-50.log)：9项×50=450次，0失败；[10轮全量](https://github.com/RootTuring0524/DriveMind/blob/484b69ec2318af6b187cf28d80fbc22e3c499f49/reports/tests/A/step01/websocket-stability/pytest-full-10.log)：176项×10=1760次，0失败；[修复后探针](https://github.com/RootTuring0524/DriveMind/blob/484b69ec2318af6b187cf28d80fbc22e3c499f49/reports/tests/A/step01/websocket-stability/post-fix-probes.log)：500次，0客户端错误、0未标记ASGI取消、0订阅泄漏，2次正常宿主scope取消；真实Uvicorn断开1000和带连接关闭1012均完成。契约、构建、原有Chromium回归1项通过。
- [独立CI 46804684182](https://github.com/RootTuring0524/DriveMind/actions/runs/46804684182) 与 [PR CI 46804724231](https://github.com/RootTuring0524/DriveMind/actions/runs/46804724231) 均 success；合并前 clean。[合并后 CI 46805539380](https://github.com/RootTuring0524/DriveMind/actions/runs/46805539380) 核验时 completed/success，最终状态以实际记录为准。审查基于远程源码、测试断言、原始日志及CI，未独立重跑。

结论：已知 WebSocket 退出取消竞争及资源清理缺口有针对性修复和复现/回归证据，批准关闭该阻塞。此前 Vite ECONNRESET 本轮未复现，但根因及其与本异常关联未证实，仍作为独立观察事项。后续三方联调继续观察；若复现须记录并重新提单。C 以包含 PR #8 的最新集成基线、CI success 为开工门槛，严格执行 [C最终任务](C_INTEGRATION_TASK.md)，全量预计189项（176+13，以实际为准）、6浏览器（4真实+2 fixture）、25条内部Mock评测。A/B停止独立开发，真实模型、Windows实机及官方协议等遗留仍保留；Step 2 未授权。
