# Step 2 R2 · 成员 A 独立开发验收报告

正式授权来自远端 `main` 的 R2。开发分支为 `feature/step02-a-runtime`，审查目标为 `integration/step-02`。两分支发布基线 `10ebcc76e56326a66f1bab4e179c3e7fa229730a`，冻结 0.3.0 来自 `527c6e5e9fd7f8211de95d00c16fc23c4897fafc`。实现复验提交 `ff64a954b92c5a5dc24f3dcdd9e193351301ca7d`。最终交付提交另加本报告、日志和原始测试证据。[集成基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46868962781) · [冻结 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46867999013)

## 交付范围

| 任务 | 独立交付 | 实际依赖 |
| --- | --- | --- |
| S2-A1 | 千问、DeepSeek、Kimi、OpenAI 的固定 HTTPS OpenAI 兼容端点，Function Calling、原消息与工具 schema、多轮反馈、普通对话、超时与 429/5xx 有界重试。账本按物理请求记录 ID、模型、延迟和原始计数，0 原样保留，缺失为 null | 当前没有项目 Key。四种配置均用合成 HTTP 协议验证，尚无商业 provider 的真实回执 |
| S2-A2 | 完整计划校验、按已注册工具与域限制候选、依赖与天气条件、跨轮读取后续执行、拒绝与未知写入终止、地点澄清、预算。车写传给冻结 SecureExecutor，权威车版本从服务端取得。待回执音乐保留 pending | v2 Guard、Registry 及真实车辆/服务端口由 B 合入后接线。现行 v1 Guard 和工具回归通过 |
| S2-A3 | 进程内有界会话，串行同会话请求，近期对话、结构事实、实体、待办、真实前后值、显式角色偏好与 UI 视图/版本验证。相对温度按角色和最近成功目标恢复 | 连续 10 轮和会话隔离在合成 HTTP 环境验证。第 10 轮有 2 次请求，合成响应报告输入 225、输出 0；T0 未确认，真实第 10 轮用量待商业验证 |
| S2-A4 | 同一应用生命周期装配 v2 chat、车况/历史、WS、音乐、语音上传/取消和评测 HTTP；评测 query 调用同一 Runtime，隔离实例支持三类显式故障及独立重置。v2 app 可在 Linux 启动 | 实际 B/C 分支尚无基线后的成果。真实地图、天气、麦克风、音频播放器、评测 CLI、Windows 以及三方 E2E 待接入 |

v2 使用 `backend.main:create_v2_app` 显式启动，现行 `backend.main:app` 和 v1 生成物保持原样。v2 只允许 `base3`、`step2_extension`。dev 选择 Mock 模型与固定业务，contest 选择真实模型与固定业务，live 选择真实模型与授权业务。业务网络和锁内校验由 B 端口负责，A 在运行层另校验模式、授权工具及结果来源。端口缺失时相应 API 返回 503。

默认账本按时间和容量保留计数、工具 schema 和已脱敏消息。原始发送内容只供当轮执行，合成测试可显式导出完整消息和 schema。请求鉴权头不进入账本。

### A/B/C 装配交接

- B 在服务端生命周期通过 `create_app(..., v2=config, v2_ports=port_factory)` 装配。工厂接收现有 v1 Services 和已解析的 v2 Profile，可共享权威模拟器并管理相关资源。传入可信 Registry、按会话/位置绑定的 SecureExecutor、车况读取和更新流，以及音乐端口。A 将版本随请求交给 Guard，B 在事务内复检。
- C 通过 `/ws/v2/events?session_id=<UUID>` 接收该会话 UI、媒体和语音事件。车快照按流与版本同步。语音端口先测量实际音频与权限，再调用 C 的 SpeechService；修改后的转写进入同一 chat。音乐状态取播放器回执，音频资产由受权本地或合成素材端口提供。
- C 的评测适配使用同一 `RuntimeEvaluation` 或 HTTP `/api/v2/evaluation`。由信任的服务端工厂 provision 隔离沙盒，测试请求携带返回的 scope。赛事实例与正常业务分别持有 Context、账本和车状态流。真实 CLI 实现在 C 侧。
- 冻结模型无法为“已有成功且下一动作尚未开始时超过时限”同时表达机器可读 partial 和真实尝试。当前返回可核实的成功前缀和明确的中断说明，真实模型失败仍入 trace。已提交契约变更申请，冻结代码未调整。[变更申请](../../requests/changes/S2-A-RUNTIME-TERMINATION.md)

## 复验

| 检查 | 实测 |
| --- | --- |
| 锁定安装、契约一致性、冻结与归属差异、`git diff --check` | 全部通过 |
| 原冻结 Pytest | 349 项通过 |
| 全量 Pytest | 388 项通过，含新增 39 项 |
| 前端类型检查与生产构建 | 通过 |
| 原有 Chromium | 6/6 通过 |
| Step 1 Mock 数据集 | 25/25 通过，`working_tree_dirty=false` |
| Linux Uvicorn 实际套接字 | v1 健康 0.2.0、v2 普通对话 200、未装配车辆端口返回 503 |
| 商业模型探测 | 退出 2，缺配置，未发送外部 API 请求 |
| Windows 与真实 B/C 接入 | 当前环境和远端代码未满足实测条件 |

首轮 v2 WS 测试使用 TestClient 默认 WS Host，被现有同源校验正确拒绝。将测试 Host 改为本机后，仍有一项用异常文字匹配关闭码的断言失败。最终对 `WebSocketDisconnect.code` 验证 1008，原始失败和成功日志都归档。代码、测试及文档由 AI 辅助实施并以实际执行结果修订，等待负责人代码审查。云 CI 结果，以同一交付 SHA 的 PR checks 为准。[验证证据](../../../reports/tests/A/step02/runtime/README.md) · [第 10 轮合成证据](../../../reports/tests/A/step02/runtime/tenth-turn.synthetic.json) · [Step 1 Mock 原始报告](../../../reports/tests/A/step02/runtime/step01-mock.json)

## 真实验证入口

Linux dev 启动使用 `.venv/bin/python -m uvicorn backend.main:create_v2_app --factory --host 127.0.0.1 --port 8765`。Windows 可由负责人先执行仓库 `scripts/setup.ps1`，再用 `.venv\Scripts\python.exe -m uvicorn backend.main:create_v2_app --factory --host 127.0.0.1 --port 8765`。

商业模型验证需要在安全环境设置 `DRIVEMIND_V2_MODE=contest`（或已获准的 `live`）、`V2_MODEL_PROVIDER=qwen`、`MODEL_NAME`、`MODEL_API_KEY`。`MODEL_BASE_URL` 可省略，指定时只能使用已配置供应商端点。运行 `python -m backend.providers.v2_probe` 进行合成文本连通性验证。商业 Function Calling 与 10 轮正式采样、多域闭环需在 B/C 端口接线后执行。音乐商业曲库授权仍待负责人决定。
