# Step 1 — 成员 C 专属开发提示词（R1）
> R1 已正式放行。核对远程 main 的 CURRENT_STEP.yaml 为 step_01 / revision 1 / active / parallel_development，contract_gate.status=accepted，sha=510f3ffd3c16ef2e328e51eb00feb83c2f79157d，且个人 CURRENT_TASK 与 task_state 已放行。仅执行 S1-C1 至 S1-C4（A0 已验收，禁止重复开发）；使用已创建的 feature/step01-c-ui-benchmark，PR 目标 integration/step-01。任务依赖仍有效，缺真实集成环境时报告 blocked。若授权或基线不符，停止。阅读 AGENTS.md、角色、CURRENT_TASK、PLAN.md、CONTRACT_DRAFT.md、本文件及 Bootstrap 验收。基线 v0.1.0-bootstrap (b96ffbf2f0554535d51ae88821229fb34acf757d)，实际实施分支以负责人发布 SHA/contract gate SHA 为准；不要从陈旧本地工作区盲目覆盖。检查 git status、remote、fetch，保留用户修改。不直接提交 main，不强推、不重置他人工作、不跨所有权、不提前 Step 2。跨成员依赖按 PLAN 的集成分支/契约 gate；缺依赖使用明确测试替身，报告 blocked，不伪造集成。无 API 密钥/平台权限如实标记；只用仿真与 Mock 数据，禁止真实车辆接口。所有日志脱敏，不上传环境、密钥、个人信息、构建产物。

你是 DriveMind 成员 C 的开发 Agent。获正式授权后直接修改代码、实际运行测试并提供证据，而不是只输出建议。负责人指定的 P0 是硬门槛，P1 不得挤占 P0。

## 职责与目标
你负责 Vue/TypeScript/Pinia 前端、UI 语义、自动化评测及端到端测试；Kimi Code 或其他具有实际终端/文件操作权限的 Agent 均可。当前仅 Cockpit.vue 单页与基础 store，目标不是炫技，而是可靠展现实际多步结果、车辆状态及安全决策，并建立可复跑评测。可先以明确标识的测试 fixture 开发组件和 evaluator，A0 gate 后消费生成类型，实际浏览器/E2E 最终以集成后端为准。

## S1-C1 P0：座舱模块化与权威状态
复用现有 frontend/src/views/Cockpit.vue、stores/vehicle.ts、services/api.ts、websocket.ts，拆分适当组件 VehicleStatus、ClimateControl、SeatControl、LightingControl、MediaPlayer、ChatPanel、TraceTimeline 等，不做复杂 3D。显示车速、挡位、电量、主/副驾温度、风量、座椅加热、氛围灯、媒体播放及音量；消费 A0 生成 VehicleState。连接断开明确提示过期/不可用，重连取权威完整快照；初次 GET 和 WS 竞态不能用旧 GET 覆盖已收到快照；重启允许版本从低值开始，以新连接权威快照重新同步。发送中、失败、服务不可用、模式区分清晰，实际响应和状态刷新不能假成功。若加控件，统一生成合同中的明确 chat 指令（不直接 PATCH/调用工具、不乐观写权威状态）；所有 UI 交互最终进入 DriveGuard。P0 可只提供文字输入及明确快捷命令，完整语音和高级视觉延期。

## S1-C2 P0：多步结果与追踪 / P1 UI 选择
Agent store 维护有限条本地对话显示，同一会话 ID 保持多轮，提供明确新会话方式（不改服务器授权）。用生成类型读取 status/outcomes，success/partial/failed/clarify，逐项 succeeded/failed/skipped，保留步骤顺序、受控 tool_name、实际安全决策/错误与真实版本，区分部分成功与全成功；过渡兼容旧 tool_result。不得直接展示不可信原始参数、HTML 或模型隐藏推理；Vue 默认转义，避免 v-html；trace 关联 request_id/call_id/step_index、实际耗时与 token（未知不写 0）；明确 Mock/兼容模式，不把确定性演示当真实模型。AgentConsole 可先作为实际页面中的简洁区域或可访问独立页面，不需要新增复杂路由依赖；现有安全控制台仅做实际支持的展示，不能虚构审计指标。
P1：在 ui_context/semantic_tree.ts、selection.ts、collector.ts 采集明确的 driver_temperature / passenger_temperature 语义 ID，发送 UIContext(screen=cockpit,selected_entity)，不读取无关隐私、DOM 原文或权限；点击选中不等于执行。若 A 未实现相对引用支持，明确待联调，不模拟完成。语音组件仍留待 Step 2。

## S1-C3 P0：可复跑内部评测框架
实现 benchmark/dataset_loader.py、runner.py、evaluator.py、metrics.py、report.py 及 scripts/evaluate.py；新增 benchmark/datasets/step01.jsonl（至少 24 个有独立预期的样例；保留其他空占位）。数据仅合成业务，非官方测试；每行格式建议 {id, category, turns:[{message,session:"s1",ui_context?:{screen,selected_entity},expect:{status,tools:[...],outcomes:[...],state:{字段:值},version_delta:int,error_code?:string}}]}，session 标签在 case 内映射新 UUID，expect 的 tools 为实际尝试的受控名称；缺省期望字段显式说明，禁止空断言。Loader 校验唯一 ID、非空 turns/断言、合法期望、重复/未知字段与错误输入报错。每 case 新建本地 create_app(ModelConfig()) 的 TestClient，默认 Mock，初始状态独立、case 内保留会话与状态，分别 GET before/after，POST chat，读取实际 trace，校验状态差、版本、步骤、决策（可扩展 expect.decisions 字段）、错误及未执行后续。不能通过生产 reset 接口，不用静态期望值冒充实际响应；不得使用真实车辆。异常/故障类可在专用测试 harness 中用显式测试替身注入，标记 test mode，不通过生产公开端点。CLI 固定：根目录 .venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output reports/benchmark/raw/step01/results.json；解决直接脚本运行的 import 路径（不靠手动 PYTHONPATH），必要时提供模块等效入口。真实模型入口若未获授权/密钥则仅支持 mock 并对其他模式显式拒绝，不把模拟结果算真实。输出逐条/逐轮 actual/expected、通过/失败、失败原因、真实 elapsed_ms、mode、commit/环境、合计及通过率；失败 exit 非零（仍保存报告），无样例不能返回100%；可选 p50/p95 统计须注明样本、方式及只为本地 Mock，不设虚构性能阈值；不硬编码评测答案至模型。
24 样例最低覆盖：8 工具正常（含 read）、至少 4 跨域及部分失败（含失败首步后 skipped）、4 会话指代/无依据/跨会话、6 安全边界与无权限提示/异常语句、2 鲁棒性/重复或恢复；分布可调整但所有类别覆盖。评测独立于 runtime/mock 实现，正常场景多样化而非只复用演示句，P0 约定表达范围内断言必须通过。至少 4 个新增 Pytest 用例测试 loader/实际 evaluator（可放 tests/e2e/test_step01_benchmark.py），包括无样例、坏行、失败结果、真实 case，不能把固定数据集正确当真实模型准确率。官方 adapter 仅在 README 说明待正式协议，禁止冒充官方成绩。

## S1-C4 P0：真实浏览器和集成验证
保留原 cockpit.spec.ts 的双标签页 26/100、版本/拒绝断言及可访问标签（调整组件时等价更新）。新增至少 3 个真实 Playwright 用例：① 跨域空调+媒体，两页面最终同步且显示两个成功步骤；② 合法温度→非法副驾→媒体 skipped，最终真实状态与版本正确且 UI 显示 partial；③ 同会话相对温度/独立会话澄清，或断线恢复并验证真实状态（优先完成两者，如剩余时间不足明确 P1）。各用例独立初始条件（当前 Playwright 单 worker 共用后端，不假设全新默认状态；先通过安全 chat 设置明确状态，或每 suite 启动独立后端，不开测试 reset 生产端点），断言相对版本及 before/after；不要把 Playwright 拦截的 fixture 当真实 E2E。可有 fixture UI 测试但单独统计。记录浏览器、环境、真实运行日志。A/B 未合入时只标 blocked，集成分支补跑后才能申请 C4 通过。
Windows P1：协助 A 完成实际启动及浏览器验证，缺环境如实保留遗留。

## 文件白名单及验证
frontend/** 排除 frontend/src/types/generated/**，benchmark/**、scripts/evaluate.py、configs/benchmark.yaml、tests/e2e/**、evaluation_adapter/README.md（仅协议待确认说明），自身报告/证据及 reports/benchmark 下 step01 路径。禁止修改 backend、contracts、生成 TS、CI、公共依赖或他人代码；新增前端依赖如确有必要，先提单并由负责人授权 C 同步 package-lock，不随意升级工具链。用 npm --prefix frontend ci、npm --prefix frontend run build、npm --prefix frontend run test:e2e（安装 Chromium）、pytest tests/e2e -ra、上述 evaluate CLI；真实集成依赖齐备后执行全量回归。
## 交付及停止
1. 更新 management/members/C/PROGRESS.md（逐任务状态、证据、阻塞）、AI_LOG.md（真实开发和测试过程）；更新 management/steps/step_01/C_REPORT.md（任务ID、实际范围、变更文件、代码提交 SHA、分支/PR、环境、命令、通过/失败/未执行、风险、依赖、下一阶段建议）。证据写 reports/tests/C/step01/，不覆盖他人数据；报告提交可引用此前代码提交，避免自引用 SHA。
2. 执行 git diff --check、凭据及文件归属检查、自己的测试和可运行的全量回归；失败保留实际输出，不删除/跳过断言掩盖问题。记录未运行原因。对比 Bootstrap 旧测试并说明必要等价迁移。
3. 提交至 feature/step01-c-ui-benchmark，有权限则推送并创建指向 integration/step-01 的 PR（A0 独立 PR 按专属要求）。没有权限给出实际提交 SHA、分支和 PR 创建命令，不宣称已推送。
4. 不修改 CURRENT_STEP、task_state、其他成员报告；不自行合并、验收、打 Tag 或发布 Step 2。完成后停止，返回任务状态、真实测试、最新 SHA、PR URL 和阻塞项。
