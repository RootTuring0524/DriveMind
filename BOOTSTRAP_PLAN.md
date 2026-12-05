# DriveMind V3.0 — 总控及候选规划
本文件为阶段规划，不是后续阶段的自动授权。
## 已核实源码快照
原私有仓库RootTuring0524/DriveMind，main=c16eaa6d942e1636d961fa1297e904010977d60f；integration/step-02=99033b642e075810f36e3f574a9799646d6ef433；experiment/cockpit-agent-integration=3d98c7d05ec292c721faf33c278ae2a322c2592a。负责人批准从main建立rebuild/v3。
上游 https://github.com/SuperDeMan/cockpit-agent 固定审查SHA 25836a4f3a19526b8dc913dedf4866cbd505079b，Apache-2.0，2730目录树条目。已读runtime/clause_split.py、orchestrator/edge/fast_intent.py、orchestrator/cloud/executor.py和hmi/package.json部分源码。快路径依赖多个runtime模块；执行器依赖protobuf/runtime/observability及同目录模块，不是即插即用。上游React，旧DriveMind Vue。实验分支THIRD_PARTY_NOTICES.md记载仅移植分句模块，不是全面融合。旧评测CLI、服务适配、模拟状态及前端可评估复用。未运行上游或Windows，尚无完整依赖验证。
## 候选架构
优先模块化单体、Python API+单页Web；具体前后端框架、复用范围、依赖闭包和十域清单需源码审查与负责人选择。统一会话→快/慢路由→计划校验→确定性执行→业务服务及权威状态→反馈/UI快照→记忆/真实账本。公共接口至少含会话/轮次/query/说话人/UI版本、结构化计划/条件/依赖、工具执行结果/状态、车辆快照/版本、卡片稳定ID与顺序、回复与播报、来源及降级状态、真实模型请求/usage、故障注入/reset。接口具体schema待纵向闭环验证再冻结。避免整体复制大型分布式架构或继承旧契约。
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
具体架构、复用文件、前端框架、十域名单、真实ASR/TTS和LLM配置有效性由审查验证后呈报。T/T0/T2和具体截止时刻未知；正式联网演示合规性待组委会确认。