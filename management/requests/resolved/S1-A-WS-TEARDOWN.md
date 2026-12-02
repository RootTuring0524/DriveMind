# S1-A-WS-TEARDOWN — WebSocket 退出偶发取消异常

状态：open；归属：A（API/测试）；发现日期 2026-12-02。负责人后续决定是否授权修正，不授权 C 修改后端。

- [失败 CI 46798555180](https://github.com/RootTuring0524/DriveMind/actions/runs/46798555180)，合并 SHA 804f0d18d15a154af8aa75aba830d309b55e844e，job 143178740521，Pytest 173 passed / 1 failed / 1 warning，后续检查 skipped。
- 失败用例 tests/integration/test_api.py::test_relative_command_updates_real_simulator_and_websocket（driver_temperature_c，25→23），第122行 websocket_connect 上下文退出，Starlette testclient.py:124 __exit__ → concurrent/futures/_base.py:447 CancelledError。原始日志保留于 GitHub。无业务断言失败报告，不能因此断定生产无问题或确定根因。
- A 之前已有相似偶发退出异常，8轮56次隔离复测与双CI均成功仍未消除风险。本次复现表明需要独立调查生命周期/断开与任务取消，不把退出异常和浏览器关闭时 Vite ECONNRESET 自动视为同一原因。
- C 最终联调授权仍有效，但执行前需最新集成CI success；不通过即停止，不修改 A/B 代码。此问题在 Step 1 总验收前必须修正验证或经负责人基于证据明确接受剩余风险；禁止删除、跳过、吞掉不明取消异常或弱化断言。A 侧修正须另行获负责人授权、保留真实安全和状态断言及首次失败证据。


## 负责人审批及关闭（2026-12-02）

状态：resolved，原 open 内容仅为历史记录。负责人批准 PR #8 专项验收，受审 484b69ec2318af6b187cf28d80fbc22e3c499f49，合并 b19f0f89ea826baa760b22fa398541a3fce52f81；双CI success。原异常自然复现2/500，旧实现两项可控回归失败；修复后450次专项、1760次全量、500次探针均无失败，真实TCP关闭验证通过。详见 [专项验收](../../steps/step_01/WS_STABILITY_ACCEPTANCE.md)。保留原失败及证据，Vite ECONNRESET 作为独立观察事项，不能宣称根因已证实；若已知异常复现重新提单。C 最终联调与 Step 1 总验收仍待完成。
