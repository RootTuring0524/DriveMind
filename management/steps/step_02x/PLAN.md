# DriveMind V2.1 · Step 2X 开源增强实验任务书
2026-12-03 负责人批准：比赛允许基于开源项目进行二次开发（负责人确认，非主办方原文）。批准本路线与独立实验开发，不批准正式 Step 3、冻结契约变更、商业音乐或实验合并。Step 1 冻结及现有 Step 2 授权不变。
## 2026-12-03 执行简化（负责人要求合并技术路线）
只使用本实验分支作为当前统一候选开发工作区；不再要求负责人同时维护两条 Codex 开发任务。已把 PR20 受审 HEAD fd588e95a0f21d2b1dbbe88c3a778401d236724c 的全部业务成果并入实验分支，仍属待审候选，不是正式集成或验收。以此候选直接融合上游已核查可复用的源码，优先删减重复实现、整理统一规划与上下文，而不是新增并行运行框架。原 PR20 和正式 integration/main 保护不变。下文关于实验基线为历史对照，PR20 整改阻塞、正式评分、安全、许可证、真实 API/Windows 验收仍有效。一个任务直接实现、运行、修复、提交；报告合并为必要证据，不要求逐项人工审批。
## 基线与隔离
- 唯一工作分支 `experiment/cockpit-agent-integration`，由已通过集成 CI 47035491693 的 `99033b642e075810f36e3f574a9799646d6ef433` 创建；PR #20 保持独立，受审 HEAD fd588e95a0f21d2b1dbbe88c3a778401d236724c 尚待整改，不作为已验收基线。
- 上游 https://github.com/SuperdeMan/cockpit-agent 固定 SHA `25836a4f3a19526b8dc913dedf4866cbd505079b`，Apache-2.0 LICENSE blob c25e51b4831a3c3771e264082499feedef28dc4b；源树 2465 blobs。不得将其 README 的自述或计划当作本项目测试证据。逐文件确认依赖、版权、第三方数据/模型/资产许可。
- 主线 PR20 持续；实验可修改实验分支源码、新增测试及独立依赖方案，禁止直接推送 main/integration/step-02/fix/step02-live-runtime，禁止合并、创建正式 Tag、修改正式任务状态或改冻结契约。实验交付提交到本分支，申请 review；如开 PR 只能 draft 指向 integration/step-02 并标明 EXPERIMENT / DO NOT MERGE，不能代替正式授权。若主线有新的已通过审查基线，记录差异，后续经负责人批准移植；不自行 rebase/force-push。
- main 的 CURRENT_STEP/task_state 为唯一正式状态；当前 Step 2 active，Step 2X 并行实验，不改变已有验收结论。
## 工作包（全部一次性授权，仅实验）
|ID|任务|交付|
|---|---|---|
|S2X-X1|全树源码/许可证审查|源码地图、逐模块运行状态、依赖闭包、许可证及安全风险；优先直接读取候选实现和其测试|
|S2X-X2|逐项评分映射|M1–M6、A1–A5 的代码/接口/实验与未知项；区分 upstream 已实现、未实现、DriveMind 已有、实验实现|
|S2X-X3|兼容性分析|Python 3.12/FastAPI/Pydantic、Vue/TS、Windows；上游 Python/Go/gRPC 与本地适配层、会话、错误、工具、Token、来源映射；不要复制整个框架|
|S2X-X4|裁剪和来源台账|轻量依赖方案与导入闭包；保留原版权/Apache-2.0 LICENSE、适用 NOTICE 与修改声明，逐文件上游路径/SHA/许可证/改动；排除权利不明的模型、数据、音频、图片|
|S2X-X5|实际移植原型|在 experiments/step02x/ 或隔离的 backend/experimental/ 中实现可运行适配器，默认关闭，先修复语义覆盖/座位目标/工具选择，再试 Fast/Deep、上下文预算、词法/可选混合检索、只读确定性计算；以已有 Runtime/DriveGuard 为唯一执行入口|
|S2X-X6|同条件对照|固定基线、相同模型/数据/配置；新增留出、安全负向及实际性能实验，基线/增强逐项比较；真实调用/Token/耗时/失败完整保存|
|S2X-X7|开源/安全/部署审查|许可证与来源清单、依赖清单、Windows兼容性、200MB包体测量或明确估算、密钥扫描、无真实车控/支付/外发通信|
|S2X-X8|正式迁移候选|按得分收益/风险/工作量选择 adopt/adapt/reject；文件级变更、集成顺序、A/B/C职责、回退策略、Step3/4候选任务书，需负责人另行批准|
## 候选上游实现（存在性核对，尚未逐文件审查）
- edge: orchestrator/edge/fast_intent.py, nlu.py, scope_gate.py, capabilities.py；runtime/clause_split.py, polarity.py, question_shape.py, anaphora.py, slot_fidelity.py。重点多意图、条件、否定、歧义和覆盖率；不复制 VAL 执行链。
- cloud: orchestrator/cloud/planning.py, models.py, context.py, context_view.py, skills.py, exemplars.py, route_hints.py, executor.py, loop.py, retry_policy.py, verify.py。上游有独立步骤继续及降级策略，与本项目冻结停止规则和禁止隐式降级不同，只适配兼容部分，不引入其副作用执行器。
- memory/runtime: memory/revision.py, weighting.py, store.py, runtime/context_access.py, context_snapshot.py, memory_read.py, memory_projection.py, session_facts.py, selected_place.py, operation_gate.py。优先轻量逻辑，保持 role/session/TTL、权威状态和成功事实/失败意图的区分。上游文档明示某些 v2 能力尚未落地，不能误报。
- skills/ 与 registry/：词法、中文 bigram、知识注入、可选向量召回；确定性工具候选、选择理由和预算证据。保持强制安全规则和必要工具 Schema 完整。默认不依赖 Redis、PostgreSQL、pgvector、NATS、Docker、Go、外部 embedding 或模型权重；如有实际收益可提出独立可选依赖，不自动购买服务。
- 不移植 HMI/Android、支付、真实 CAN/OEM、声纹身份授权、主动隐私采集、商业音乐/真实票务或通信。保留 DriveMind Vue、现有模型适配器、高德、百炼、仿真、评测。
## 原型实施规则
1. 先读取 main 正式状态、AGENTS、评分矩阵、现有契约与 PR20 评论/报告（只读）；记录独立工作区与基线。
2. 固定上游 SHA，读取候选源码及测试，建立 imports/依赖闭包，挑选可执行的最小代码；可直接复用、移植或改写，逐文件记录来源。先检查上游安装脚本/构建逻辑，不执行未经审查的脚本，不将凭据给第三方代码。优先纯函数和可单元测试模块。
3. 基线与增强使用同一公开 HTTP/CLI Runtime；不得伪造报告、隐藏模型调用、删除断言、修改原评测数据/fixture/判定或针对原句硬编码。实验开关默认关闭。即使开关开启，所有写入统一走 schema、Registry、DriveGuard、权威 simulator、stream/version 绑定、原子执行；只读模型提案，无真实车辆控制。拒绝/失败后保持冻结 ExecutionReport 停止语义；未知写入不得重试。独立失败恢复只能在隔离的无副作用研究夹具中探索，不更改真实执行及报告；提交契约变更候选，等待批准。
4. 上游 fast path 与 deep path 共享可信上下文。混合/否定/条件/歧义语句不得被快捷正则吞掉，必须全部规划或澄清；不把路线起点当 GPS；失败新目标不得复用旧座位。只有确定单意图与满足权限、参数、安全前置条件时才允许零调用快路由。禁止为追求 benchmark 提分降低安全。
5. dev：Mock/固定业务且不外网；contest：真实 DeepSeek 与固定业务；live：真实获准高德/百炼/LLM+仿真。现有个人环境变量直接读取，不输出或提交；实验默认先用无密钥 Mock，真实调用仅现有获准供应商/额度、次数有限、明确超时；代理不绕过出站策略、不降低 TLS/SSRF。可选 embedding 仅在现有权限明确且隔离统计后实测，无权限用本地词法，不能隐式改变模型。零 LLM 样本必须真实0模型调用，另列 embedding/其它网络调用；快路由不要依赖网络。
## 评测与采用门槛
- 原集成基线已有 581 Pytest、17 Chromium、3 编解码、Step1 Mock 25/25、base3 dev 7/16；PR20 独立报告为590/19、真实 contest 8/16（较早 SHA），仅作为历史参考，不能当成实验基线实测。对实际固定基线重测，记录 commit/dataset/fixture hash、provider/model、参数、调用次数、input/output token、unknown、平均/p50/p95 延迟、失败/安全。实验与基线在相同配置下完整 base3 16项，必要时预算内重复对照、独立留出。
- M1 12（自然语言/三域/隐式）、M2 12（多工具/条件）、M3 10（10轮）、M4 8（同页/WS/卡片）、M5 6（TTS/口语）、M6 12（真实 messages/token/versions）；A1 8（30轮，6起≤T、15/30均值差≤15%、末10题≥80%）、A2 8（50命令≥90%、代码计算、故障≥60%）、A3 8（平均≤1s/0LLM、后续记忆≥8/10）、A4 8（3→10平均input增幅≤50%或≤T2且正确率不降）、A5 8（页面引用≥8/10）。T/T0/T2与官方未知口径不自设。未授权的十域正式开发、契约变更、Windows物理设备验收标 NOT_RUN/待决，只允许独立无副作用原型/设计。评分矩阵不是已得分。
- 全量现有回归、冻结16个文件与 gate 527c6e5e9fd7f8211de95d00c16fc23c4897fafc 字节/生成一致、类型检查/构建、Step1 25/25、真实语音不以合成 WAV 冒充实机、权限/失败/跨会话/重放/复合句负向。不得因实验导致已通过基线退化。依赖与 Windows/ZIP ≤200MB 交付可行性须评估。无实测不报通过。优先保留安全和可交付性；无改善或依赖成本高则拒绝引入。
## 证据与结束
reports/tests/step02x/：README.md、upstream_inventory.md、license_inventory.md、dependency_graph.md、score_mapping.md、port_manifest.md、benchmark_baseline.jsonl、benchmark_experiment.jsonl、holdout 与安全测试、日志、migration_proposal.md。完整原始结果脱敏；报告区分 PASS/FAIL/BLOCKED/NOT_RUN。为真实供应商失败记录网络/额度/权限；其他可执行任务继续。附第三方 LICENSE/NOTICE 与变更说明（实际引入时），更新 versions.md 或实验来源记录。提交最终业务 SHA 与证据 SHA、CI、剩余缺口、adopt/adapt/reject。
负责人审查通过后才可选择性引入正式分支。Step2 冻结、Step3正式授权、契约变更、商业音乐继续独立审批；不承诺16/16或100分。
