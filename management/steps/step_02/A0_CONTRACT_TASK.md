# S2-A0 R1 · 公共契约升级专项任务（正式授权）

2026-12-02 负责人已明确授权 S2-A0 公共契约专项；PR #12 合并提交 272ded547e60ed1a9b20c240f46a020679a900e5，同 SHA main CI 46845461211 completed/success。仅 A0 ready/authorized=true，其余13项 blocked/authorized=false。候选契约0.3.0尚未冻结，当前0.2.0和 Step1 Tag 不变。音乐授权 pending_decision；contest 固定 Mock 业务/真实模型；真实模型/Windows遗留不关闭。负责人以本次管理发布 SHA 建立 integration/step-02、feature/step02-a-contracts；禁止创建其他开发分支或提前放行。A0通过独立验收、PR及集成CI后仍需负责人明确批准并行开发。

## 1. 执行基线与范围
先 git fetch origin，读远端 main 的 AGENTS.md、CURRENT_STEP.yaml、task_state.yaml、A ROLE/CURRENT_TASK、docs/MASTER_SPEC.md、V2_MASTER_PLAN、ARCHITECTURE、V2_CONTRACT_PROPOSAL、LIVE_SERVICE_SPEC、SCORING_MATRIX、UX_SPEECH_SPEC、ROADMAP_V2、Step2 PLAN/A/B/C_REQUIREMENTS/ACCEPTANCE/INTEGRATION。核对分支 feature/step02-a-contracts 与 integration/step-02 的管理发布基线和CI；保留本地改动，不强推/硬重置。仅 S2-A0，PR base integration/step-02。其他文档的早期“Step2未授权”是规划历史，不改变本次限定授权。

## 2. 必须完成的契约设计与交接
- 先审实际 0.2.0 schemas/interfaces/enums/errors/version、生成器、fixtures、API/WS与测试。提交 v1/v2 兼容矩阵、命名/版本策略、错误码及迁移设计；候选0.3.0。旧v1八工具、参数/权限/状态、首失败跳过、相对温度与WS/旧客户端完全兼容，保持旧模型的严格未知字段拒绝。v2应独立类型或明确兼容隔离，不直接破坏现有导入、响应、健康接口或生成TS。尚未真实装配的v2路由标记提案/未实现，不注册虚假成功HTTP。
- ToolSpec、ToolCall、Plan：稳定工具/域ID，严格参数/结果schema、side_effect、服务端权限、唯一call_id/依赖、类型化条件、有界步骤/调用预算；禁止循环、未知/前向非法依赖、任意表达式eval、模型自授权/伪造状态版本。定义D01–D10及base3/expanded10注册边界，不写实际工具。
- Typed ToolResult：车状态及非车天气、POI、路线、歌曲、通用列表等；来源/provider/采集时间/fixture/cache/稳定实体ID/错误；不要求只读服务伪造VehicleState。Outcome明确 attempted/succeeded/failed/denied/条件假跳过/依赖失败跳过，区分实际结果与计划；正常无工具成功/澄清/partial；先前提交保留，禁止DENY绕过或未知写入盲重试。
- Context/UI：会话、角色及事实来源、实体/任务/操作前后状态/偏好/预算、服务端结果集ID/view/revision/可见排序及属性；过期/伪造引用须验证，UI不授予权限。模型账本逐调用真实messages/tools、call_id、attempt与success、模型/耗时/usage，轮次累加与完整性；未知null不等于0，真实0仅实际无模型调用；不采集真实私密数据或Key。
- Mode/Service/Speech/Evaluation协议：live/contest/dev服务端配置、独立domain_profile；contest固定业务Mock+真实LLM，dev双Mock，live授权业务+真实LLM；禁止隐式降级。服务端授权/白名单/锁外网络；音频限长/转写取消/TTS回执、媒体/UI事件与车版本分离。评测同Runtime的query/session/reset、实际有序调用、reply、input_tokens/llm_calls/usage_complete/trace/latency、隔离工具失败/模型超时/报错；明确计划/跳过分列、live禁注入。只定义schema/Protocol/受控fixture，不实现Runtime、服务、语音、评测或网络。
- A唯一维护Pydantic、JSON Schema、OpenAPI、TS；确定可生成候选接口文档与实际运行OpenAPI的区分；B/C交接文档给出字段类型、严格校验、错误/状态转换、不变量、例子、版本和消费方式。T/T0/T2未确认，仅配置/unknown；音乐授权保持待决，不作真实接入。

## 3. 文件白名单
contracts/**、scripts/contracts/**、frontend/src/types/generated/**、tests/contracts/**；A0契约文档（docs/CONTRACTS.md、docs/API_SPEC.md、docs/EVENT_SPEC.md、docs/V2_CONTRACT_PROPOSAL.md、management/steps/step_02/CONTRACT_DRAFT.md）、本任务交接报告 management/steps/step_02/A0_REPORT.md、个人 PROGRESS.md/AI_LOG.md、reports/tests/A/step02/a0/**。只允许为契约生成/兼容所需的最小 A 侧 glue，若确需 backend/api、bootstrap、配置/锁/CI、共享测试或其他未列路径修改，先提交唯一变更申请并等待负责人批准。不得改B/C业务源代码、原Step1评测数据/断言、正式task_state/CURRENT_STEP/CURRENT_TASK/验收记录、旧Tag或版本发布。

## 4. 验收证据
保留原189项Pytest、6项浏览器及25/25 Step1内部Mock核心行为。新增契约测试覆盖无工具、真/假条件、非法依赖/重复ID/类型/未知字段、部分成功/拒绝/跳过、非车typed结果、数据来源、unknown/0用量及重试聚合、过期/伪造UI、模式/故障隔离、语音与WS、v1兼容及生成一致；测试只证明契约层行为，不冒充尚未实现的运行能力。新fixture分别标明候选与现行。至少给出每类正反例及实际覆盖，不以数量替代语义。

命令按实际仓库：sh scripts/setup.sh 或 Windows setup.ps1；python -m scripts.contracts.generate_schemas；python -m scripts.contracts.generate_frontend_types；python -m scripts.contracts.validate_contracts；python -m pytest -q；npm --prefix frontend run build；npm --prefix frontend run test:e2e（安装Chromium后）；python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output <仓库外证据路径>；git diff --check。保留真实命令/退出码/原始日志、环境、SHA、生成一致性、失败及限制，记录原189/6/25回归，不弱化原断言。真实模型/Windows实机未在本任务执行，遗留保留。CI需成功，未跑明确标记。

## 5. 提交与停止
A0_REPORT.md列改动清单、契约版本/兼容矩阵、B/C消费交接、原始测试证据、风险及未实现事项；更新A个人日志。提交获准分支并创建 PR（非main）到 integration/step-02，说明仅契约专项、候选版本尚未验收；不自行合并/打Tag/更新正式状态或开始其他任务。负责人复核最新SHA、CI与接口后决定是否冻结及另行授权 A1–4/B1–5/C1–4。
