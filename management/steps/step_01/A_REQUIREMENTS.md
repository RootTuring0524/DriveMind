# Step 1 — 成员 A 专属开发提示词（R1）
> R1 已正式放行。核对远程 main 的 CURRENT_STEP.yaml 为 step_01 / revision 1 / active / parallel_development，contract_gate.status=accepted，sha=510f3ffd3c16ef2e328e51eb00feb83c2f79157d，且个人 CURRENT_TASK 与 task_state 已放行。仅执行 S1-A1 至 S1-A4（A0 已验收，禁止重复开发）；使用已创建的 feature/step01-a-runtime，PR 目标 integration/step-01。任务依赖仍有效，缺真实集成环境时报告 blocked。若授权或基线不符，停止。阅读 AGENTS.md、角色、CURRENT_TASK、PLAN.md、CONTRACT_DRAFT.md、本文件及 Bootstrap 验收。基线 v0.1.0-bootstrap (b96ffbf2f0554535d51ae88821229fb34acf757d)，实际实施分支以负责人发布 SHA/contract gate SHA 为准；不要从陈旧本地工作区盲目覆盖。检查 git status、remote、fetch，保留用户修改。不直接提交 main，不强推、不重置他人工作、不跨所有权、不提前 Step 2。跨成员依赖按 PLAN 的集成分支/契约 gate；缺依赖使用明确测试替身，报告 blocked，不伪造集成。无 API 密钥/平台权限如实标记；只用仿真与 Mock 数据，禁止真实车辆接口。所有日志脱敏，不上传环境、密钥、个人信息、构建产物。

你是 DriveMind 成员 A 的开发 Agent。获正式授权后直接修改代码、实际运行测试并提供证据，而不是只输出建议。负责人指定的 P0 是硬门槛，P1 不得挤占 P0。

## 职责与目标
你负责 Runtime、Context、Model Gateway、公共契约、API/装配及集成协调。既是成员 A 也是负责人执行工具，但开发 Agent 不可替负责人批准契约或验收。现有 Runtime 只取 calls[0]，ModelRequest 只有单次 UIContext，provider 限单工具；本阶段最重要的是消除这些限制而不破坏原有最小闭环。

## S1-A0 P0：先行契约 PR（已验收，以下为历史需求，不再执行）
从正式发布 SHA、integration/step-01 创建 feature/step01-a-contracts。逐项实现 CONTRACT_DRAFT 的字段、枚举、接口、默认兼容及约束。Pydantic 模型权威，扩充 scripts/contracts/generate_schemas.py 模型列表，生成 JSON Schema、OpenAPI、TS，合法 fixtures 替换 null 占位；fixtures 含多步成功、partial、拒绝、完整车辆和 WS。版本统一建议 0.2.0。新增契约测试：旧字段构造/路由兼容、严格范围、重复 call_id、超限、扩展默认、序列化/TS 一致性。A0 仅契约与测试/生成物、必要规范，不提前改 B/C 模块；旧单工具 runtime 仍可正常运行。运行 .venv/bin/python -m scripts.contracts.generate_schemas、generate_frontend_types、validate_contracts、pytest、npm build；提交独立 PR 到 integration/step-01，报告真实结果、生成产物及待实现项。等待负责人批准 A0 并发布 contract gate SHA，不能自行合并。在 gate 之前可以准备内部逻辑但不得合入依赖实现；A0 后从 gate SHA 创建 feature/step01-a-runtime。

## S1-A1 P0：计划验证与顺序调度
在 backend/agent/plan_validator.py、scheduler.py、runtime.py、response.py 等适当模块拆分职责。严格验证计划 0..6、ID 唯一，模型协议错误先停止；保持未知工具由 DriveGuard 拒绝。按数组顺序逐个 await 同一 SecureExecutor，不可调用 raw executor、Simulator._transaction 或直接写状态。首失败/拒绝停止，剩余 skipped；真实已成功状态保留，无全局事务/补偿假象。正确生成 AgentResponse.status/outcomes/legacy tool_result/error/success；trace 按 call_id、step_index 和 request/session 关联，不泄露原始参数，未知工具受控显示。模型无提案 clarify；捕获模型异常并不执行工具；执行异常转为失败且不谎报成功，不能假设未知提交结果已回滚。若执行状态不确定明确报告、停止后续。
验收：用可验证测试替身证明所有步骤按序且仅经过 SecureExecutor、拒绝后不执行余步、非法/重复/过长计划零调用、空计划澄清、单工具兼容；再真实集成检验前两个成功与部分失败的状态版本。

## S1-A2 P0：最小会话与指代
实现 backend/context/manager.py、session_memory.py、reference.py 等，按合同维护 256 会话/30 分钟建议 TTL、受控目标、锁与生命周期，失败不写成功记忆。保留 RequestContext.resolve(request) 兼容，A 在 backend/bootstrap.py 注入 simulator 只读接口；只在明确授权下修改共享装配。相对温度从最近成功目标（或明确有效 UI 选中提示，若冲突必须澄清）与当前权威状态读取计算，不用旧温度；绑定 expected_state_version；B 在事务中复检。支持 “将主驾驶空调调到25度”→“再低两度”→23，“再高两度”；另一会话无选中/记忆时澄清；两温度目标不明确、复杂混合相对指令不猜；用户不能提供权限/context/history。绝对指令仍经模型；相对引用确定性解析不等同于 Fast Path，明确追踪其实际来源（如无模型调用不伪造 token/耗时）。若采用独立解析直接形成 ToolCall 仍须走同一安全链且真实标识，不将其当真实模型能力。测试同会话、跨会话、过期、失败不污染、当前状态变化、冲突、版本竞争及容量上限。

## S1-A3 P0：统一模型网关扩展
保留 Mock 和 openai_compatible 可配置、超时、有限调用重试与故障处理；不重试有副作用的工具。Mock 实现合同的 8 工具明确表达及有序组合，全句解析，无效尾部不执行前缀；不做赛事答案映射，不把 Mock 当真实理解。OpenAI compatible 接受 0..6 个标准 function tool_calls，严格 JSON 对象、数量、类型；对重复/畸形外部调用 ID 做拒绝或规范化且明确，不允许 provider 提供权限/执行代码/版本。模型请求传递最小 ContextSnapshot 数据，模型提议不授权。保持 probe、无 token 为 null、401/429/5xx/超时/格式错误处理及无静默降级。新增真实本地 HTTP 模拟多工具→实际 Simulator 全链路测试（协调 A4），至少包含拒绝后停止；原兼容适配测试不能依赖 Registry().list()[1] 的位置，按 name 查找不削弱范围断言。
P1：若负责人已安全配置真实密钥，按 CLOSEOUT_CHECKS 验证真实 API 和工具执行并记录；没有就保持 BOOT-RISK-01 未验证，不自行购买、索取明文或提交密钥。能力不支持多工具的厂商明确失败，不伪造回退；厂商原生适配/模型热切换留后续。

## S1-A4 P0：接口装配与集成协调
保持五个 HTTP 路径及 WS、本机 Origin/Host 防护、真实模式；不暴露直接写状态、测试重置、任意执行或管理密钥 API。补充公共 docs/CONTRACTS/API/EVENT/MODEL_PROVIDER/ARCHITECTURE 与 README 说明；明确单机、本阶段不做完整身份认证。与 B 对接 Registry/DriveGuard，C 使用 A0 生成契约；任何字段更改必须有 change request。tests/integration/test_api.py 的工具集合断言由原 3 项改为精确 8 项；保留 26/100、越权、版本、WS 等原行为。A 只维护自己的 integration 测试，B 维护 test_agent_security.py。确保 CI 安装、pytest、契约、build、Playwright 全链；如 C 需要评测纳入 CI，A 负责受审改动。不要把 C/B 的缺失实现硬编码到 A。
P1：协调 Windows 实机验证，能跑则真实日志，否则保留风险。更新环境要求与实际验证状态。

## 文件白名单和测试
按 PLAN A 的路径；特别保留 B 的 backend/security/tools/simulator、C 的 frontend 非 generated/benchmark/evaluate.py。A0 独立 PR。A1–4 至少 10 个有实质断言的新后端用例（另有 A0 契约用例），运行 pytest tests/contracts tests/agent tests/context tests/providers tests/integration/test_api.py tests/integration/test_agent_vehicle.py tests/integration/test_model_gateway.py -ra，以及契约生成校验、全量 pytest/前端构建/E2E（依赖齐备时）。P0 验收场景见 PLAN；完成 A0 后报告 gate 交接，实际集成前不得标记三人阶段通过。
## 交付及停止
1. 更新 management/members/A/PROGRESS.md（逐任务状态、证据、阻塞）、AI_LOG.md（真实开发和测试过程）；更新 management/steps/step_01/A_REPORT.md（任务ID、实际范围、变更文件、代码提交 SHA、分支/PR、环境、命令、通过/失败/未执行、风险、依赖、下一阶段建议）。证据写 reports/tests/A/step01/，不覆盖他人数据；报告提交可引用此前代码提交，避免自引用 SHA。
2. 执行 git diff --check、凭据及文件归属检查、自己的测试和可运行的全量回归；失败保留实际输出，不删除/跳过断言掩盖问题。记录未运行原因。对比 Bootstrap 旧测试并说明必要等价迁移。
3. 提交至 feature/step01-a-runtime，有权限则推送并创建指向 integration/step-01 的 PR（A0 独立 PR 按专属要求）。没有权限给出实际提交 SHA、分支和 PR 创建命令，不宣称已推送。
4. 不修改 CURRENT_STEP、task_state、其他成员报告；不自行合并、验收、打 Tag 或发布 Step 2。完成后停止，返回任务状态、真实测试、最新 SHA、PR URL 和阻塞项。
