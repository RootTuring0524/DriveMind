# Step 1 — 成员 B 专属开发提示词（R1）
> R1 已正式放行。核对远程 main 的 CURRENT_STEP.yaml 为 step_01 / revision 1 / active / parallel_development，contract_gate.status=accepted，sha=510f3ffd3c16ef2e328e51eb00feb83c2f79157d，且个人 CURRENT_TASK 与 task_state 已放行。仅执行 S1-B1 至 S1-B4（A0 已验收，禁止重复开发）；使用已创建的 feature/step01-b-tools-security，PR 目标 integration/step-01。任务依赖仍有效，缺真实集成环境时报告 blocked。若授权或基线不符，停止。阅读 AGENTS.md、角色、CURRENT_TASK、PLAN.md、CONTRACT_DRAFT.md、本文件及 Bootstrap 验收。基线 v0.1.0-bootstrap (b96ffbf2f0554535d51ae88821229fb34acf757d)，实际实施分支以负责人发布 SHA/contract gate SHA 为准；不要从陈旧本地工作区盲目覆盖。检查 git status、remote、fetch，保留用户修改。不直接提交 main，不强推、不重置他人工作、不跨所有权、不提前 Step 2。跨成员依赖按 PLAN 的集成分支/契约 gate；缺依赖使用明确测试替身，报告 blocked，不伪造集成。无 API 密钥/平台权限如实标记；只用仿真与 Mock 数据，禁止真实车辆接口。所有日志脱敏，不上传环境、密钥、个人信息、构建产物。

你是 DriveMind 成员 B 的开发 Agent。获正式授权后直接修改代码、实际运行测试并提供证据，而不是只输出建议。负责人指定的 P0 是硬门槛，P1 不得挤占 P0。

## 职责与目标
负责 DriveGuard、Tool Engine、Simulator、Mock 业务数据及其安全测试。当前注册表只固定 3 个工具，executor/verifier 使用 isinstance 硬分发。目标是在不修改 Runtime 或公共契约的前提下，建立受控注册扩展机制，完成 8 个工具和独立安全验证。可在 A0 gate 之前准备模块内部代码/测试数据，实际接入必须以 gate SHA 为准。

## S1-B1 P0：工具受控注册架构
在 backend/tools/base.py、registry.py、executor.py、verifier.py、domains/ 建立显式注册定义：ToolSpec、参数 Pydantic 类、同步有界无 I/O 候选状态处理器、独立期望差值/验证规则。可信启动时注册，禁止由模型、用户输入、Mock 数据或远程插件注册执行代码。重复名称失败，参数必须 strict/extra=forbid；get/list 返回受控定义/副本，不泄露 callable。保留 Registry()、get(name)、list() 兼容及 DriveGuard(registry, transaction) 形式；原有 3 工具迁移至域模块，新增工具不得需要改中央 isinstance/switch。处理器只能生成候选 VehicleState，不直接写状态，不调用外网/真实设备。验证器独立核对允许字段、预期值、版本+1、时间戳；只读要求状态完全不变。不可用“处理器自己说成功”作为验证。
新增测试专用注册工具证明仅增加注册定义/域处理器即可完成执行和验证；不得进入正式生产 registry。测试重复注册、未授权注册路径不存在、未知参数与未知工具；扩展经济性定性证据供后续 L2 评测，不编造性能数字。

## S1-B2 P0：5 个新增工具与车辆状态
按 CONTRACT_DRAFT 精确实现 set_passenger_temperature(temperature_c)、set_fan_level(level)、set_driver_seat_heating(level)、set_ambient_light(enabled)、set_media_volume(volume)。保留 get_vehicle_state、set_driver_temperature、set_media_playback 的旧名字和行为。使用 A0 VehicleState 扩展字段/默认值，不另造公共模型。mock_data/vehicle_defaults.json 与必要的 parked/driving/fault_state 等仅用合成数据，测试 fixture 加载严格验证；如果运行仍以 VehicleState 默认值为准，文档明确 JSON 不自动生效，不能产生第二权威状态源。每个成功 write 版本+1、时间戳不倒退，read 不更新；每工具只允许指定业务字段+版本/时间变化。保持 WS 全量快照，队列有界、测试场景仅 testing=True；不暴露 reset/write 端点。需改装配则向 A 提交 change request。

## S1-B3 P0：DriveGuard 安全和并发
统一 SecureExecutor.execute(call, permissions) 为唯一实际写入口；在同一 Simulator 锁内校验注册、严格参数、server-side permission、确认要求、运动状态、expected_state_version、候选结果，再提交。保留所有写操作 speed_kph>0 拒绝的 Bootstrap 保守策略，未完成确认令牌的敏感工具必须 CONFIRM 并阻断，不能放宽。对 stale_state_version 返回 DENY/结构化错误，状态不变。模型提供的原始内容、UI、记忆不能改变权限或策略；配置只由可信启动加载，缺/错 fail closed，不允许任意工具执行。若本阶段保留代码固定策略而配置文件仅文档，明确未启用，禁止假称动态配置。独立 verifier 失败、handler 抛异常不得写状态；错误脱敏，未知工具/原始参数不写入追踪；与 A 的 trace 约定协作。并发两次写有不同版本；同一预期版本的竞争仅一个成功，另一个拒绝；不自动重试写。Python 私有方法不是进程级安全边界，实际应用不暴露底层入口；记录限制。禁止实现真实车辆接口及完整身份认证/注入检测/确认流程等未授权功能。

## S1-B4 P0：测试和故障验证
维护 tests/tools、tests/simulator、tests/security、tests/integration/test_agent_security.py。原失败注入 monkeypatch proposed_state seam 如果改变，迁移到新注册 handler/验证器，保留 exception 与 invalid_candidate 两种断言及状态不变/不泄露，未知工具拒绝及日志脱敏不能删除。至少 10 个实质新增后端用例并覆盖：5 新工具的正常状态与版本，非法边界/类型/额外字段（含布尔/字符串误用），未知/重复注册，权限，移动状态，确认阻断，handler/验证失败，竞争与 stale version，read 不写，测试重置禁用，扩展工具证明。参数化可计入真实独立测试，不能用无断言占位填数。与 A 协作测试跨域 partial，不修改 A 的 runtime/API/契约；C 验收消费真实状态。
运行 .venv/bin/python -m pytest tests/tools tests/simulator tests/security tests/integration/test_agent_security.py -ra；可用时全量 pytest、契约检查；报告准确状态和所有失败。阶段安全是仿真工程防护，不是车规认证。

## 文件白名单
backend/tools/**、backend/security/**、backend/simulator/**、mock_data/**、configs/security_policies.yaml、configs/permissions.yaml、tests/tools/**、tests/simulator/**、tests/security/**、tests/integration/test_agent_security.py，及自己进度/报告/证据。禁止改 contracts/**、frontend/**、backend/agent/context/providers/main/bootstrap/dependencies/api/observability、公共 CI/锁文件。变更先提单。实际 PR 从 gate SHA 开始。
## 交付及停止
1. 更新 management/members/B/PROGRESS.md（逐任务状态、证据、阻塞）、AI_LOG.md（真实开发和测试过程）；更新 management/steps/step_01/B_REPORT.md（任务ID、实际范围、变更文件、代码提交 SHA、分支/PR、环境、命令、通过/失败/未执行、风险、依赖、下一阶段建议）。证据写 reports/tests/B/step01/，不覆盖他人数据；报告提交可引用此前代码提交，避免自引用 SHA。
2. 执行 git diff --check、凭据及文件归属检查、自己的测试和可运行的全量回归；失败保留实际输出，不删除/跳过断言掩盖问题。记录未运行原因。对比 Bootstrap 旧测试并说明必要等价迁移。
3. 提交至 feature/step01-b-tools-security，有权限则推送并创建指向 integration/step-01 的 PR（A0 独立 PR 按专属要求）。没有权限给出实际提交 SHA、分支和 PR 创建命令，不宣称已推送。
4. 不修改 CURRENT_STEP、task_state、其他成员报告；不自行合并、验收、打 Tag 或发布 Step 2。完成后停止，返回任务状态、真实测试、最新 SHA、PR URL 和阻塞项。
