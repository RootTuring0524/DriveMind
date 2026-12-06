# DriveMind V3.0 — 总控及候选规划
本文件为阶段规划，不是后续阶段的自动授权。
## 已核实源码快照
原私有仓库RootTuring0524/DriveMind，main=c16eaa6d942e1636d961fa1297e904010977d60f；integration/step-02=99033b642e075810f36e3f574a9799646d6ef433；experiment/cockpit-agent-integration=3d98c7d05ec292c721faf33c278ae2a322c2592a。负责人批准从main建立rebuild/v3。
上游 https://github.com/SuperDeMan/cockpit-agent 固定审查SHA 25836a4f3a19526b8dc913dedf4866cbd505079b，Apache-2.0，2730目录树条目。已读runtime/clause_split.py、orchestrator/edge/fast_intent.py、orchestrator/cloud/executor.py和hmi/package.json部分源码。快路径依赖多个runtime模块；执行器依赖protobuf/runtime/observability及同目录模块，不是即插即用。上游React，旧DriveMind Vue。实验分支THIRD_PARTY_NOTICES.md记载仅移植分句模块，不是全面融合。旧评测CLI、服务适配、模拟状态及前端可评估复用。未运行上游或Windows，尚无完整依赖验证。
## 已确认架构方向
优先模块化单体、Python API+单页Web；采用FastAPI/Pydantic模块化单体与Vue 3/TypeScript/Vite，精选移植，十域见REQUIREMENTS.md；具体复用文件及依赖闭包仍需核验。统一会话→快/慢路由→计划校验→确定性执行→业务服务及权威状态→反馈/UI快照→记忆/真实账本。公共接口至少含会话/轮次/query/说话人/UI版本、结构化计划/条件/依赖、工具执行结果/状态、车辆快照/版本、卡片稳定ID与顺序、回复与播报、来源及降级状态、真实模型请求/usage、故障注入/reset。接口具体schema待纵向闭环验证再冻结。避免整体复制大型分布式架构或继承旧契约。
## 分工
ChatGPT总控：需求、决策、仓库审查、任务提示词、预算和验收。
Codex（云端现有订阅）：源码审查、公共基线、核心Agent/路由/规划/记忆/执行、公共接口、总集成。
DSH+DeepSeek Flash 1017：后端工具和十域、高德/天气/ASR/TTS、Mock降级、评测和批量测试。
ZCode+GLM-5.3-Flash：单页UI、地图渲染、麦克风/播报、状态和界面快照、Windows实机联调；GLM-5.4仅经负责人选择攻坚，FlashX仅必要时提速，普通GLM-5.3不作为默认。
后续三分支feature/v3-core、feature/v3-backend、feature/v3-frontend必须基于同一公共SHA；独立文件归属，公共契约由核心负责人维护，不同时改同一文件。先独立提交再逐项集成到rebuild/v3。main仅负责人最终批准后合并。阶段末保留Git SHA、真实测试命令和结果、失败、余项、待决事项、账单检查。以AGENTS.md、REQUIREMENTS.md、BOOTSTRAP_PLAN.md、HANDOVER.md及未来冻结ARCHITECTURE.md、README.md、versions.md、.env.example为共享上下文，避免重复管理文档。
## 阶段顺序
S0需求、仓库、本地目录、重建起点（已确认）。
S1架构：Codex限域验证上游和旧版候选资产，提出融合方案、依赖、最小闭环方案和分工；未确定事项交负责人选择；不开展正式大规模开发。
S2基线：Codex建立最小可运行工程，公共协议与边界、启动及测试入口、真实/Mock配置、交接；实际验证后发布精确SHA，再创建并行分支。
S3并行：Codex核心、DSH后端评测、ZCode前端实机，各自测试与交接，避免重复重构。
S4集成：顺序合并和回归，优先L1/评测入口；额度不足经批准移交同一SHA。
S5验证：Windows干净工作区，真实LLM/高德/天气/ASR/TTS、断网降级、赛事Mock业务+真实LLM、全部M1–6/A1–5真实证据，未知阈值保持未知。
S6交付：ZIP、报告、视频、来源许可证、真实人工审核，排除密钥和大依赖，最终由负责人批准。
## 本地与费用
桌面drivemind下DSH、ZCode、Release、Reference、Materials五个子目录已由负责人确认创建。待S2冻结后，DSH/ZCode各自克隆对应功能分支，Release克隆集成分支用于干净验证，Reference为上游参考，Materials存赛事材料。Codex继续现有云端环境。权限限定工作区，常规测试自动，高风险和额外费用需审批。现有余额优先，不自动充值；分阶段核算，不把五小时额度当固定连续运行时间。运行模型key与开发key分开。
## 待决
具体复用文件与依赖闭包、公共schema、真实ASR/TTS和LLM配置有效性仍需核验；已确认的架构、前端、十域、运行服务、存储、预算不再重复询问。T/T0/T2和具体截止时刻未知；正式联网演示合规性待组委会确认。
## S1 负责人已确认的技术决策（2026-12-05）
- 精选模块移植 + FastAPI/Pydantic 模块化单体，不嵌入完整上游分布式编排器；固定上游SHA，按实际依赖闭包复用并保留许可、来源及测试。
- Vue 3 + TypeScript + Vite 单页，复用经过验证的旧组件。
- 十域：车控、天气、音乐、导航、餐饮、补能、电影票务、停车、行程、车辆手册问答；基础三域为车控、天气、音乐，正式3→10域扩展实验使用Mock业务及相同任务；正常联网按已确认真实服务策略运行，电影票务等不做真实交易。
- 运行模型：DeepSeek Flash；语音：阿里云百炼ASR/TTS；天气及地图：高德。配置与开发模型独立，实际模型名、可用接口及凭证以核验结果为准，不擅自替换供应商。
- 会话及模拟车辆状态：内存；实际评测、请求账本与证据：JSONL，不承诺跨进程会话恢复；不引入SQLite。
- S2真实API探测预算上限20元人民币（不是开发模型充值额度或平台自动硬限额）。先核查可用配置、用最少请求验证，记录调用次数及实际usage；如不能合理估计费用、可能超限、账单无法核对或需新增服务，停止相关付费调用并提交负责人选择。不得自动充值。
- S2、S3已完成初次集成，S4专项已授权；正式评测使用赛事规定Mock业务数据及真实LLM，未知T/T0/T2、截止时刻及正式协议不猜测，正式联网演示许可待组委会核实。

## S3 状态
S2已验收合并，集成CI通过。S3已授权；以S3_TASKS.md为当前任务清单。20元仅为此前探测预算，不是批量付费测试授权。

## S4 状态
## S4 负责人已确认决策（D-005—D-008）
- D-005：保留阿里云百炼 Paraformer（paraformer-realtime-v2），实现真实供应商 WebSocket 协议；保留 CosyVoice（cosyvoice-v3-flash），修正为官方支持的实际合成协议；具体参数、音色、地域及账户可用性必须验证，不自动改模型。
- D-006：浏览器优先生成合法 WAV（16kHz、单声道、PCM16），FFmpeg 仅可选格式兼容，不作为必装项或打包大型二进制。
- D-007：此前未使用的真实服务最小探测预算20元，追加后续真实模型批量评测预算20元；总计40元（两阶段分别记账、非平台硬限额，非开发模型费用）。仅 DSH 负责本轮最小探测、ZCode 负责后续经协调的少量浏览器探测；同一预算不得重复分配。先确认价格、请求数及账单可核验，无法合理控制或可能超限即停止相关付费请求，负责人选择。批量评测待专项合并、最小探测通过后再运行，不能自动充值。
- D-008：按授权顺序完成 PR #22、#23、#24 及回归修复 PR #25、#26 的合并和逐次 CI；最终源码 4fe4ad8f300da4387e40a6a18f0f089a128d43f0，集成 CI 47537146454 通过；原 main 不变。现在授权 S4 专项开发，未经批准不自行合并专项 PR 或进入 S5。
- 正常产品默认 all10 与 live，保留显式 dev 和 contest、base3 对照配置。live 优先高德真实餐饮 POI（不虚构价格、评分、距离等缺失信息）及加油站，补齐现有充电站；接口失败明确降级，contest 的业务保持 Mock（真实 LLM），音乐仍 Mock，无真实交易。真实联网演示合规性待组委会核实。
以 S4_TASKS.md 为当前任务，不提前进入S5。

## S5 当前状态（覆盖此前S4阶段限制）
S4已验收，冻结源码 8a5d0d94bd1d6f2050bc41e8a794225e29b8018c，CI 47596527020通过。负责人已批准S5，按 S5_TASKS.md 三分支任务执行，今日优先评测与交付准备；S6正式交付仍需后续授权，main保持不变。
