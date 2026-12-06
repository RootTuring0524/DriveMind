# DriveMind V3 代码来源和审核记录

S2 授权基准为 `cfd79aa40b293d2d6d743b5b4b46293315163693`。本轮新增 V3 代码和移植调整由 Codex 完成。负责人实际人工审核待 S2 验收。

| 模块 | 来源与改动 | 理由和取舍 | 人工审核 |
| --- | --- | --- | --- |
| 中文语言判据 | SuperDeMan/cockpit-agent `25836a4f3a19526b8dc913dedf4866cbd505079b`。从 runtime 移植 clause_split、polarity、question_shape、reported_speech、deferred_condition、cntime 到 `drivemind/language/`。添加版权及出处头，包内 import 改为相对路径，保留逻辑。 | 用已测试的标准库判据分流复合、否定、转述和延后。完整上游执行器会引入 protobuf 和独立服务。 | 待审 |
| 状态、工具、会话和计划 | Codex 实现，参考旧 DriveMind Step 2 `99033b642e075810f36e3f574a9799646d6ef433` 的 state_store、scheduling 和 context。事务改为目标会话锁下先暂存后提交，失败影响显式依赖。 | 复用版本及回执语义，减少旧接口适配与全局失败中止。 | 待审 |
| 真实服务与评测 | Codex 实现，参考同一旧提交的 AMap 请求／解码、OpenAI-compatible usage 和 JSONL 评测。新增 DeepSeek 专用配置，区分注入、Mock 和外部请求。高德按明示城市查询。 | 用可控公开协议和同一 Runtime 建立最小闭环。云语音与地图渲染留给后续适配。 | 待审 |
| Vue 页面及结果卡 | Codex 实现，以旧 Step 2 `frontend/src/v2/ResultCard.vue` 的 Vue 单文件结构、来源显示和结果数据驱动卡片为改编依据。复用起点的 Vue/Vite 锁定工具链，按 V3 OpenAPI 生成新契约。 | 保留旧栈的可验证构建，缩小页面状态，避免引入 React HMI 及其 ONNX 资源。 | 待审 |
| Windows 安装与启动 | 延用旧 DriveMind 的 `scripts/setup.ps1` 与锁文件，新增 V3 启动脚本、健康检查和自动开浏览器，Linux 单端口可复现。 | 延续已知依赖版本。Windows 实机结果待验证。 | 待审 |

Cockpit Agent 源码按 Apache-2.0 使用，版权为 Copyright 2026 SuperdeMan。完整许可随代码保存在 [third_party/cockpit-agent/LICENSE](third_party/cockpit-agent/LICENSE)。只移植上述 Python 文件。

PR #21 专项修复由 Codex 实现结构化业务条目、扩展装配和服务端 UI 解析，并同步 CLI 与前端契约。未引入新的第三方源码或依赖。接口人工复验待负责人完成。

## S3 与 S4 已集成版本

上表保留 S2 交接时的状态。S3 和 S4 均有合入记录，S4 另有负责人正式验收记录和实际录音、听音证据。核查时 PR #21–#30 没有 GitHub Reviews 条目。因此将负责人明确批准的设计和实机操作列为人工参与，逐文件人工审阅状态按现有证据保留。AI 自测、自审和 CI 属于工程验证。 [阶段验收](HANDOVER.md) · [Windows 实机](handover/s4-windows.md)

| 阶段与模块 | 来源与实际贡献 | 理由与取舍 | 已记录的人工参与 |
| --- | --- | --- | --- |
| S3 核心语言、会话、执行与账本 | Codex 在 S2 语言判据和运行时之上实现按说话人召回、已提交操作恢复、动态工具目录和模型请求记录，并编写独立回归。 | 保留单一模拟状态和顺序执行，选用近期记录和按需召回；放弃增加向量检索、平行运行时和按评测句分流。 | 负责人批准公共接口选择，已集成；未见逐文件人工审阅记录。 [PR #22](https://github.com/RootTuring0524/DriveMind/pull/22) · [核心交接](handover/core.md) |
| S3 业务服务与评测 | DSH 负责七个扩展域、基础工具扩展、原创建模数据、高德适配、语音初版和评测入口/自测数据。继续使用公共 Registry、ToolContext 和 JSONL 账本。 | 使用结构化结果和统一工具协议，放弃另建后端及真实交易；内部替身数据和正式口径独立记录。语音初始协议在 S4 替换。 | 已集成，交接所记 AI 辅助审查与测试不能证明人工逐文件审阅。 [PR #23](https://github.com/RootTuring0524/DriveMind/pull/23) · [后端交接](handover/backend.md) |
| S3 前端、界面快照与集成回归 | ZCode 用既有 Vue/Vite 和生成契约开发座舱、状态、地图、音频及顺序快照。集成补齐工具集合、隔离夹具并区分真实 dev 降级与模拟旧接口 404。 | 由后端权威状态驱动 UI、由实际 DOM 顺序描述可见项；沿用现有页面和协议，保留重复注册保护及各项断言。 | 负责人授权集成，ZCode 自测有记录，缺少逐文件人工审阅记录。 [PR #24](https://github.com/RootTuring0524/DriveMind/pull/24) · [PR #25](https://github.com/RootTuring0524/DriveMind/pull/25) · [PR #26](https://github.com/RootTuring0524/DriveMind/pull/26) · [前端交接](handover/frontend.md) |
| S4 公共配置、地图代理与生成契约 | Codex 调整 live/all10 默认值、模式超时、DeepSeek thinking 及账本、可信 CA 配置和 Windows UTF-8/CRLF 兼容，保持现有代理上游和工具协议。 | 统一配置入口与 TLS 证书校验；保留 dev CI、contest、base3 及固定地图白名单。放弃通用转发和关闭校验。 | 负责人确认 D-009–D-012，S4 整机验收通过；未见逐文件人工审阅记录。 [PR #27](https://github.com/RootTuring0524/DriveMind/pull/27) · [S4 核心交接](handover/s4-core.md) |
| S4 真实语音及业务适配 | DSH 依据高德与百炼官方协议接入 live 餐饮、加油站和 Paraformer/CosyVoice WebSocket，修复 WAV 容器及请求预算；使用已有 websockets 与标准库。 | 替换旧的兼容 HTTP 语音协议；缺失字段保留未知，FFmpeg 可选，固定数据供 contest/dev。 | Windows 报告记录负责人亲自录音、试听及停止播报。历史 DSH 协议替身和探测是工程证据，未核实逐文件人工审阅。 [PR #29](https://github.com/RootTuring0524/DriveMind/pull/29) · [S4 后端交接](handover/s4-backend.md) |
| S4 浏览器录音、地图与 Windows 验收 | ZCode 实现 16kHz 单声道 PCM16 WAV 和地图覆盖物回归，维护语音降级及 22 项 E2E；验收报告归档脱敏截图和实测结果。 | 优先标准 WAV，FFmpeg 留给可选兼容；放弃改变 SDK 版本或转发非必要遥测。 | 负责人亲自操作浏览器并确认录音、云播报可听可停，报告保留音质观察。实机验收已批准，未见逐文件人工审阅记录。 [PR #28](https://github.com/RootTuring0524/DriveMind/pull/28) · [PR #30](https://github.com/RootTuring0524/DriveMind/pull/30) · [S4 前端交接](handover/s4-frontend.md) |

## S5 核心回归

| 模块 | 来源与实际贡献 | 理由与取舍 | 人工审核 |
| --- | --- | --- | --- |
| 本地条件规划与车控 | Codex 在 S4 核心基线上阻断未解析条件从句的无条件执行，并按 S5-C01 让缺少请求措辞的车控问句先澄清。 | 条件作用域无法确定时先澄清，沿用既有类型化天气条件和执行器。保留模型规划。 | 负责人选择 S5-C01；本轮代码和测试由 Codex 完成，待负责人审核。 |
| 历史召回与界面指代 | Codex 修复历史数值以已提交操作为准、座位描述误判为发言人，以及句中最近条目被误解为选中条目。 | 复用已持久记录的事务结果、稳定 ID 与可见项顺序，无新增状态源或契约。 | 待负责人审核。 |
| 上下文、账本和目录验证 | Codex 静态审查并执行离线回归，核对目录过滤前后消息、模型尝试、原始 usage 与缺值语义。 | 保留 3 条近期与最多 3 条召回的边界，实际 Token 由真实评测报告；不为未知阈值改动策略。 | 离线 CI 属于机器验证，待负责人复核。 |
| 真实评测、前端验收与材料 | 分别由 DSH、ZCode 并行负责，S5 核心分支未产生其真实结果或验收结论。 | 各方按真实证据独立交付，负责人保留最终提交选择。 | 待各方交接及负责人核验。 |

S5 核心复现、验证和待决事项见 [S5 核心交接](handover/s5-core.md)。

### S5 最后一轮核心专项（D-013 至 D-015）

| 模块 | 来源与实际贡献 | 理由与取舍 | 人工审核 |
| --- | --- | --- | --- |
| S5 路由与工具语义 | Codex 从 DSH PR #33 候选 `56f16e02966dcb0c6db378dacac72e409f508945` 的 cases 与模型账本复现问题。补齐音乐偏好及复合语句路由，并在规划元数据区分影院场次、影片目录和直接导航。 | 保留未知子句的全目录兜底及单次扩展重规划，沿用 DSH 的业务工具。电影与导航只改规划提示，避免把冻结用例写进执行逻辑。 | 负责人确认专项范围，代码由 Codex 验证，待负责人审核。 |
| S5 模拟位置、车内噪声与历史回答 | Codex 复用 DSH 的 `DEFAULT_CITY`、现有餐饮与音量工具和已成功查询账本。区分纯回答、澄清和列表播报，完整显示继续使用原结果。 | contest 才提供模拟当前位置，live 缺位置时询问。噪声须有播放或音量语境；同说话人最近一次成功的天气查询优先。放弃更改评测预期或额外业务状态。 | D-013–D-015 由负责人在 PR #31 确认；专项实现待人工审核。 |

[核心专项证据与复测说明](handover/s5-core.md) · [DSH 冻结基线 PR #33](https://github.com/RootTuring0524/DriveMind/pull/33)

## S5 业务服务、评测与验收补充（合并双方来源记录）

| 模块 | 来源与实际贡献 | 理由与取舍 | 人工参与及证据边界 |
| --- | --- | --- | --- |
| S5 Mock 业务与评测 | DSH PR #33：冻结数据集与原始证据、统计口径、预算守卫、地标城市解析及14城自造数据覆盖；影片工具业务定义。 | 保留失败、未知用量与基线，Mock 明确标注；不把内部数据冒充官方或真实服务。 | 负责人授权评测与D-013–D-015，AI测试/CI不是逐文件人工审核。见 handover/s5-evaluation.md。 |
| S5 界面验收及交付准备 | ZCode PR #32：实际浏览器验收、A5逐例摘要、截图、播报扫描及本地报告/视频/打包素材。 | 保留首次失败与重跑，区分组件级与端到端证据、优化前与复测结果。 | 负责人试听与付费协调见 handover/s5-acceptance.md；逐文件人工审阅仍待核实。 |
| S5 最终集成 | 总控合并两方来源记录、统一 mock_current_city() 读取及其离线回归；归档已批准的三项策略与证据差异。 | 只处理集成边界，不改变冻结评测或增加业务功能。 | 负责人明确批准顺序合并和最小冲突处理；不等于逐文件人工审核。 |

负责人已确认的参与：批准各阶段和关键决策、逐次集成授权；本地配置凭据（不入库）；S4 Windows 报告记录亲自录音与试听云播报；S5 前端报告记录浏览器播报试听及暂停并发付费指示。上述实机事项依据对应验收报告，不虚构额外人工审阅。S5 最终报告、交付材料及各待审条目仍由负责人复核。

## S6 交付许可复核

Codex 对照固定上游 `25836a4f3a19526b8dc913dedf4866cbd505079b` 核查六个移植文件。除版权/SPDX/来源标头及相对导入外内容一致。上游根目录的 Apache-2.0 LICENSE 与随包文本字节一致，根目录无 NOTICE 条目。依赖通过各自锁定发行件安装并随安装保留自身许可。此复核只覆盖来源、打包与可重现验证；S4 已记录的负责人实机操作仍是历史人工证据，S6 人工逐文件审核待负责人确认。 [审查与保留清单](handover/s6-delivery-audit.md)

## S6 双模式座舱

Codex 基于 `083a93d977ca7918078a2e012e172c9872ad8586` 实现座舱模式选择、健康探测和本机双进程启动。复用仓库原有的依赖安装、Uvicorn 应用工厂、Vue 座舱和 HTTPX，Windows/Linux 包装脚本共用 Python 标准库启动器。每个进程持有自己的运行时及账本，浏览器通过回环顶层导航交换界面来源。曾考虑会话级修改全局模式与跨端代理，现有地图、语音和规划器在工厂初始化时绑定配置，这些方案会增加共享状态或转发边界。新增部分未引入第三方源码或依赖。Codex 已完成自动回归，专项 Windows 新目录实机验收及负责人审查待记录。 [专项交接](handover/s6-dual-mode.md)
