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

## PR #14 第一轮审查修复 · 2026-12-02

审查提交 `f41fc5226b1c2c5a38094c7de9ffb2ef4a0f36b6`，本轮干净验证的实现提交 `15d3b7cf5dea726488b3ab6a8e172026cfc85e96`。远端 A1–A4 仍为授权待验收，集成基线为 `10ebcc76e56326a66f1bab4e179c3e7fa229730a`，冻结门为 `527c6e5e9fd7f8211de95d00c16fc23c4897fafc`。继续使用 feature/step02-a-runtime 和 PR #14。[PR #14](https://github.com/RootTuring0524/DriveMind/pull/14)

### 车辆与历史值

- 合成对照探针重现旧绝对写入通道。缺少读取端口时旧调度提交一次 `expected_vehicle=None`，合成车辆版本由 0 变为 1。修复后统一要求所有 `VEHICLE_WRITE` 从可信端口取得完整、校验通过的权威快照，再附 `stream_id+version` 提交。缺失、异常或无效快照按冻结状态版本拒绝，执行器调用和写入均为零。游标获取超时且调用尚未发出时记录请求预算中断。读操作和音乐仍保留原协议。
- A 调度先绑定，B SecureExecutor 仍在事务锁内复检流、版本、权限、运动状态和结果。B 的未合并 PR #15 中可见锁内游标比较。A 分支使用独立替身验证版本竞争、流变更和提交后回执丢失。返回错误流或版本、写入后连接中断时仅记录一次物理尝试，标为 `write_outcome_unknown`，不重试、不进入可信历史。A 的验证没有将替身当作真实 B 联调。[B 的 PR #15](https://github.com/RootTuring0524/DriveMind/pull/15)
- 只在 Guard 回执后的可信历史页与该操作 ID、工具和快照一致时入库。模型最多看到最近六条当前角色的可还原设置，包含来源、call ID、流 ID、字段、时间以及前后值和版本。常见恢复指令按同会话、同角色已验证的操作确定原值，通过原有冻结工具和相同 Guard 入口执行。找不到证据、过期、有多个可能目标时澄清。流变化或当前目标值已变化时零提交。主副驾历史、其他会话、连续十轮后保留的版本与温度均有专项断言。冻结工具无法还原的能力不由本轮新增。

### 中断与 C 专项

| 场景 | 冻结机器可读语义及 C 验证重点 |
| --- | --- |
| 成功后时限或累计步数/调用预算耗尽 | 返回真实结果前缀。无已失败或拒绝的工具时，冻结 `ChatResponse` 只能保留前缀的 `success` / `error=null`，回复明确任务中断。评测最终 request trace 为 `budget_exceeded` |
| 成功后发生模型超时、供应商错误或限额 | 同上，评测 request trace 保留 `model_timeout`、`model_error`、`quota_exceeded` 或实际网关代码。仅记录已发出模型调用，失败尝试保留原始用量 |
| 已成功后收到非法后续计划 | 同上，评测 request trace 为 `invalid_plan`。非法计划没有工具调用或伪造失败结果 |
| 真实工具已失败或被拒绝 | 沿用冻结 `failed` 或 `partial` 与工具 error，未执行步骤按冻结依赖状态表示。如果仅总结后续中断，在回复和 request trace 说明，同时保留原工具错误 |
| 首次前置失败、无已报告工具结果 | 保留对应的请求错误 `failed` / `error`。地点只读澄清按冻结 `clarify` 表达 |

A 用内部中断原因将历史任务记录为未完成，沿用冻结历史字段 `failed`。评测 `actual_calls` 仍由真实 `attempted=true` 结局派生。C 联调专项须证明 UI 与评测仅对实际工具标记执行，普通 chat 能展示中断提醒，评测消费最终 request trace，且不会把成功前缀当作全任务完成。标准 chat 的独立机器可读中断字段继续等待负责人处理原变更申请。[S2-A-RUNTIME-TERMINATION](../../requests/changes/S2-A-RUNTIME-TERMINATION.md)

### API 权限交接

- HTTP/WS 的本机模拟器默认 grant 只用于直接回环连接的 dev/contest 固定业务模式，现有 Host/Origin 检查仍生效。请求体、客户端角色、权限、转发地址和 UUID 不会授予权限。该本地演示 grant 是模拟器范围的信任边界，不提供多用户身份验证。live 无默认 grant，接线前由 `V2Ports.authorize(HTTPConnection, AccessScope)` 返回服务端认证的 Principal，否则 HTTP 403、WS 1008。HTTP chat 和评测使用同一个经校验的 grant，车辆和音乐读控入口按权限检查。
- `session_id` 是范围标识。授权适配必须验证凭据，并校验来访主体对请求会话、车辆流、播放器、音频资产和沙盒等资源的实际绑定。生产部署不能启用伪造连接来源或替身授权。B 的 Guard 仍复检提交权限及版本，音乐分派/回执仍须核对合法资产及播放器归属、序列和目标。
- C/B 接线分别绑定录音创建、编辑转写、取消、语音播放和回执所属的身份及会话。音乐订阅提交的 player ID、回执 playback ID 与会话都作为请求范围校验。已授权查看会话仍需单独校验具体资源及操作，客户端事件不可自授权。
- 评测由可信工厂发放 scope，`evaluation_query` 与 `evaluation_reset` 权限分开。B/C 接线须使用独立 Guard、模拟器状态流、上下文与账本，隔离业务 fault 只在测试实例，live 不允许注入或重置。测试已有正确 session 和 sandbox ID 但没有 reset 权限的反例。

### 本轮回归

新增 **40 项** 安全、历史、中断和接线反例，三模块专项 **68 项**，全量 Pytest **428 项**（包含上轮 388 项）。冻结合约生成一致性、冻结门字节差异、归属范围、`git diff --check`、前端类型检查和生产构建均通过。旧 Chromium **6/6**、Step 1 Mock **25/25**，评测写在仓库外，原始报告记录 `working_tree_dirty=false`。本轮保留旧缺口探针、各轮定向结果和完整回归日志。第十轮账本仍使用合成 HTTP，不作为商业用量实测。[本轮证据](../../../reports/tests/A/step02/runtime-review/README.md) · [第十轮合成账本](../../../reports/tests/A/step02/runtime-review/tenth-turn.synthetic.json) · [PR 最新 CI](https://github.com/RootTuring0524/DriveMind/pull/14/checks)

当前环境仍缺 DriveMind 商业模型 Key、Windows、真实地图与语音服务。B/C 三方实际装配、C 的中断显示专项和商业音乐授权仍待后续。冻结契约、B/C 文件、共享锁与 CI、正式状态均保持原样。

## Step 2 R2 · A+B 接口专项修复 · 2026-12-02

远端 main 为 `cea578be8f2d2d603f40f6f94669a3050854687d`。正式状态将 S2-AB-01、S2-AB-02 记为待修，Step 2 最终验收仍待进行。PR #15 已合入 `integration/step-02` 的 `80212a73f44cddc9dc3ed7945d3b49690b087133`，该合并提交 CI 成功。本轮从这个集成基线建立 `feature/step02-a-integration-fixes`，独立验证实现提交 `9767e4b67890d266bb4480ad7c135f67447b31a2`。[PR #15](https://github.com/RootTuring0524/DriveMind/pull/15) · [集成基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46884906990)

| 专项 | 修复及实测 |
| --- | --- |
| S2-AB-01 车辆历史 | API 在保留车况读权限及前置游标检查后，仅映射 B 明确提供的 `history_cursor_expired` 和 `vehicle_stream_changed` 为 HTTP 409 及冻结错误体。真实 Simulator 经 257 次 B Guard 提交淘汰最早游标，验证保留页仍可读。使用可重置测试 Simulator 验证读快照之前换流，以及读到旧快照后、进真实历史方法前换流。无权限时零快照读取，未知异常和其他业务异常保持 HTTP 500 |
| S2-AB-02 音乐错误回执 | A 先校验独立会话与当前 WebSocket 所绑定的播放器，再由 B MusicService 核对当前命令、目标、时间窗及递增序号。A 比较 B 规范化回执与客户端回执的全部非错误字段，包括 session、player、command、playback、track、sequence、status、timestamp 和 position。广播 B 的权威媒体状态。合法错误回执仍走该连接，原始错误文本不进入广播或音乐状态接口 |
| 播放器生命周期 | WebSocket 连接拥有一次播放器绑定，已有绑定时其他连接不得确认或夺取。A 支持直接使用 B 的 bind/unbind，也支持成对接线。服务未具备释放能力时拒绝绑定。正常断开或策略关闭均释放本连接拥有的播放器，B 撤销待处理命令和资产授权。重连可绑定新播放器；C 应在重连后重新选择曲目 |

在合并基线用 B 的 `reports/tests/B/step02/ab-smoke.py` 实际复现两个原发现。新增严格断言在基线上另确认了流切换窗的 HTTP 500，共 3 项预期失败，已有的前置换流路径通过。修复后，A 新增测试复用原 Harness、Runtime、Guard、Simulator 和 MusicService。音频使用 B 的合成 WAV，原 smoke 仍通过实际 Chromium 的受信任加载与播放事件驱动回执，B 原件保持原样。

| 验证 | 结果 |
| --- | --- |
| A/A+B 接口专项 | 42 项通过，其中新增 23 项 |
| 全量 Pytest | 544 项通过 |
| B 原 A+B smoke | 6 组运行，0 个 A 接口遗留发现 |
| 锁定安装、契约一致性、冻结字节与归属检查、`git diff --check` | 通过 |
| 前端类型检查、生产构建及旧 Chromium | 通过，浏览器 6/6 |
| Step 1 Mock | 25/25，原始报告 `working_tree_dirty=false` |

[原始失败、命令与通过证据](../../../reports/tests/A/step02/ab-interface-fixes/README.md) · [Mock 原始报告](../../../reports/tests/A/step02/ab-interface-fixes/step01-mock.json)

本轮为 A+B 专项验证。真实商业模型、真实高德、Windows 与 C 正式接线仍留待最终验收，商业音乐授权仍待负责人决定。冻结合约、B/C 归属内容、共享 CI 及锁文件、正式验收状态保持原样。

## 2026-12-03 · A4 正式装配与非阻塞三方联调

按负责人授权从 `4614f440dfb41bbfaaf526dc67be2023bbb9dd4f` 建立 `feature/step02-final-integration`。核对 PR #14–#17 均已合入 `integration/step-02`，基线 CI 47022992193 成功。干净工作区验证的实现提交为 `6eb3006196b8fdc0a65c3e34280cbe87655feece`。[基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/47022992193)

| 交付 | 改动及边界 |
| --- | --- |
| 统一入口与身份 | `python -m backend.step02` 提供正式同源前端、HTTP 和 WS。服务器根据操作员或只读观察员凭据签发独立登录、绑定标签页 UUID；请求中的角色、转发头和裸 UUID 不授予权限。V2 车写仍经原 DriveGuard 和 Simulator 版本锁。dev 固定 Mock；contest 连接配置的模型、保持固定行业业务；live 启用已授权高德和明确配置的语音。回环工作台保留原入口。 |
| 三方装配 | 把 C 工作台原有 A/B 端口组装提取到 `backend/assembly_v2.py`，正式主机与原评测入口复用。正式非 live 评测要求身份绑定的沙盒，隔离重置、Context、账本和车况。live 禁止该入口及 旧版 v1 入口。真实服务端换流和两种分辨率经生产构建、真实套接字和 Chromium 检查。 |
| 语音 | C 服务只接受可信 Runtime 发出并登记的播报。编辑转写消费本会话的有效录音权限；新增获准二进制取音频入口、严格的参数形状、会话校验、断线取消和注销释放。C 原 ASR/TTS Provider 保留，浏览器从主机取得明确模式。新增字段、事件及错误枚举为零。 |
| 高德与音乐 | B 高德 Web 服务由正式 live 主机传入白名单授权与 Web Key。A4 的同源代理只发官方样式、矢量底图固定 HTTPS 请求，校验 DNS 公网地址并固定连接，拦截重定向、危险参数、脚本类型和密钥反射。C 地图沿用原 JS SDK 适配。真实地理编码、路线与天气的 wire 请求由替身检查，商业音乐授权待决；固定模式使用原合成音乐及实际回执。 |
| 跨归属说明 | 修改 C 语音、座舱与其 Playwright 接线以绑定同一个可信主机。共享装配重用 B 地图/音乐/车辆业务，原 B 工具、Guard、Simulator、依赖锁及 CI 配置保持原样。 |

实际执行 581 项 Pytest、16 项 Chromium、35 项 A4+A/B 定向回归、Step 1 Mock 25/25、冻结及构建检查。补跑此前 GitHub 环境缺工具的 WAV、WebM、Ogg 三项，均实际通过。Linux 正式 CLI 完成启动、身份拒绝、授权、生产页面和有序退出。base3 dev 为 7/16，原 16 项数据和 9 项失败保留。[原始日志](../../../reports/tests/A/step02/final-integration/README.md)

**NOT_RUN**：真实模型 benchmark/真实 Token，真实高德 JS 底图及线上接口，Windows 实际录音、播报和打断，真实云 ASR/TTS。代理实际 SDK 参数兼容性需用授权真实域名和 Key 验证。当前认证用于单进程、单车集中验收，运行实例重启后登录和会话失效。共享部署的持久身份与多车授权有独立部署要求。[集中验收手册](C_ACCEPTANCE_RUNBOOK.md)
