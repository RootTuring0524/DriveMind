# Step 1 — 核心模块扩展与三人并行基础（R1 已批准）

**状态：R1 已发布；S1-A0 已验收，A1–A4、B1–B4、C1–C4 已获实施授权。** 负责人批准 PR #4 与契约冻结。以 CURRENT_STEP.yaml、task_state.yaml 和个人 CURRENT_TASK 为实际授权依据。所有目标、测试数量和指标均为计划，不是已实现或赛事官方分数。

## 1. 基线与问题

- 稳定 Tag：v0.1.0-bootstrap；Commit：b96ffbf2f0554535d51ae88821229fb34acf757d；[main CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46622035804) success。
- 基础代码：Pydantic 14 个公共模型、5 个核心协议；FastAPI 五条 HTTP 路由及 WS；3 个工具；Mock 正则单指令、兼容适配器单工具、Runtime 只执行 calls[0]；ContextManager 仅传递 UIContext；DriveGuard 在 Simulator 锁内校验、验证、提交；Vue 单座舱页面；27 Pytest + 1 Playwright 已通过。来源：contracts/schemas.py、interfaces.py、backend/agent/runtime.py、providers/adapters/、tools/registry.py、security/secure_executor.py、frontend/src/、Bootstrap 验收记录。
- BOOT-RISK-01 真实模型、BOOT-RISK-02 Windows 实机保持待验证，负责人 A 跟踪；不将模拟协议或 PowerShell 解析算作实测。只用 Mock 业务数据，不连接实际车辆。
- 赛事正式评测协议仍以获得的正式材料为准；本规划根据此前确定的 L1（文字/语音、跨域、多轮、界面联动、审计）和 L2（上下文稳态、工具选择、快出、扩域、UI 指代）目标制定内部工程门槛。安全为项目增强点，不替代规定功能。

## 2. 本阶段 P0 目标与边界

建立 **有序多工具计划 + 基础温度指代记忆 + 可扩展工具/策略注册 + 模块化座舱 + 可复跑评测**。用真实本地后端验证：
1. “将主驾驶空调调到26度，并播放媒体”：两项按顺序执行，独立安全判定，状态/版本及 WS 更新正确。
2. “将主驾驶空调调到25度”→同会话“再低两度”：实际 23°C；独立会话无依据必须澄清。
3. “将主驾驶空调调到26度，并将副驾驶空调调到100度，并播放媒体”：第一步可成功，第二步拒绝，第三步不执行；明确部分成功而非全部成功或全局回滚。
4. 8 项固定验收工具覆盖车辆查询及空调、座椅、媒体、灯光四个控制域，另有测试专用注册扩展证明不改中央类型分发。
5. 安全不退化：统一 SecureExecutor、静止条件、类型/范围、拒绝未注册工具、结果验证、并发版本、无越权；禁止模型/前端直接写状态。
6. 可观测 UI 展示逐步实际结果、拒绝、跳过、追踪和当前状态，显示真实模式及连接情况。
7. 至少 24 个独立 JSONL 评测样例（非官方数据），具备机器可读断言与报告；保留所有原有回归，并新增各项测试。

P1 可选：真实兼容模型验证、Windows 实机验证（缺环境记录阻塞；遗留事项不撤销）；UI 基础选择语义用于温度指代；额外重连压力/恢复测试。基础断线提示与重连权威状态同步仍为 C1 P0。P0 与安全不减项。无须实现所有高级模块。

明确延期：语音完整 ASR/TTS、导航/充电/车窗、全部域、完整多轮指代、DAG 并发与补偿、Fast Path 生产切换/性能对比、上下文压缩、语义检索、全量注入检测、确认令牌执行、多用户身份认证、SQLite 持久化、官方评测适配与最终打包。后续 Step 2–6 按实际成果动态规划；比赛初次提交期限为 12 月 6 日（外部期限，不作为 Step 开发日程锁）。优先做到必测功能，若时间不足缩减 P1、及时上报，不降低安全/P0门槛或伪造数据。

## 3. 分工与交接

| ID | 责任人 | 内容 | 依赖 |
|---|---|---|---|
| S1-A0 | A | 公共契约、生成产物、稳定工具/状态/结果约定 | 负责人发布 |
| S1-A1 | A | 顺序计划验证、调度、部分失败、追踪 | A0；可用测试替身独立开发 |
| S1-A2 | A | 有界会话记忆、相对温度指代、版本绑定 | A0；B 的 SecureExecutor 版本检查 |
| S1-A3 | A | Mock 与兼容多工具协议、错误/模式、配置 | A0 |
| S1-A4 | A | 装配、API 回归、端到端集成协调、遗留验证 | A1–3、B、C |
| S1-B1 | B | 受控注册、独立处理器/验证器、原有工具迁移 | A0 |
| S1-B2 | B | 五个新增工具与扩展状态、默认/Mock 数据 | A0、B1 |
| S1-B3 | B | 安全策略、状态版本复检、异常/并发/审计边界 | A0、B1–2 |
| S1-B4 | B | 工具、模拟器、安全回归，扩展证明 | B1–3 |
| S1-C1 | C | 模块化座舱和权威状态/重连 | A0；可先用冻结草案的纯测试 fixture |
| S1-C2 | C | 多步结果/追踪、对话、基础 UI 选择 | A0；可先独立 UI 测试 |
| S1-C3 | C | JSONL、runner、评价器、报告与 CLI | A0；可先做 loader 与断言 |
| S1-C4 | C | 实际浏览器 E2E、综合评测、交接 | A/B 实现合入集成分支 |

公共契约详见 [CONTRACT_DRAFT.md](CONTRACT_DRAFT.md)，是本次规划的一部分。A0 是唯一硬性接口门槛，不等待其他完整模块。A0 已冻结。三人使用同一集成发布基线并行；跨模块功能仍须真实集成验收，不得擅改公共契约。

## 4. 分支策略与阶段门控

1. planning/step-01 → main 的规划 PR #3 已经审核合并；本次负责人授权仅开启 A0，B/C 可以阅读需求、检查环境，但暂不实施。
2. 本次正式发布提交更新计划、契约及需求的发布标识、CURRENT_STEP（step_01、revision:1、status:active、next_step.authorized:false）、task_state、A/B/C CURRENT_TASK 及 CURRENT_STATUS。仅 S1-A0 为 ready，其余为 blocked。正式发布提交 SHA 由 Git 读取。
3. 负责人从正式发布 main SHA 创建 integration/step-01。A 从该 SHA 创建 feature/step01-a-contracts，仅提交 A0，PR 指向 integration/step-01。负责人审核字段、fixture、生成文件及基线回归，合并 A0；记录准确 contract gate SHA，通知 B/C。A0 之前不得合入 B/C 跨接口实现。A0 的扩展字段应有合理默认，原后端单工具仍可运行；A0 不单独发布多工具能力。
4. A/B/C 实现分支 feature/step01-a-runtime、feature/step01-b-tools-security、feature/step01-c-ui-benchmark 从 contract gate SHA 创建，已有提前工作分支则安全合入 gate，不强推、不丢未提交修改。三个 PR 指向 integration/step-01 而非 main。B/C 不修改公共文件；A 后续接口变更须提交 change request，经负责人批准后单独契约 PR，三人同步新 gate SHA。
5. 独立开发可用受控测试替身，但最终验收必须用真实集成实现；提交各自报告、PR、代码 SHA、证据。负责人按依赖审查并合入集成分支，必要时通过独立 fix 分支修正；不得将当前分支 CI 通过当成整阶段通过。
6. 负责人在集成分支执行全量回归、审核实际 diff、更新 INTEGRATION/ACCEPTANCE/SUMMARY、task_state。失败留本 Step R2 修正。通过后才开集成 PR → main，合并后检查同一 SHA CI、冻结 v0.2.0-step01（仅建议名，正式验收后确定）。Step 2 不自动授权。
7. 任何成员不得直接向 main 提交、强制覆盖、改他人报告、私自合并或标记验收通过。GitHub 的目录归属是团队规范，不等同于仓库实际 ACL；负责人逐 PR 检查。

## 5. 文件归属（白名单优先）

- A：contracts/**（含 fixtures/generated）、scripts/contracts/**、frontend/src/types/generated/**（唯一生成者）、backend/agent/**、context/**、providers/**、api/**、observability/**、bootstrap.py、main.py、dependencies.py、tests/agent/**、context/**、providers/**、contracts/**、integration/test_api.py、integration/test_agent_vehicle.py、integration/test_model_gateway.py；A 负责 docs/**、README、公共运行配置及 CI 的必要集成改动。A0 不改 B/C 源码。版本号统一由 A 更新；A 修改生成 TS 不等于拥有前端。
- B：backend/security/**、tools/**、simulator/**、mock_data/**、configs/security_policies.yaml、configs/permissions.yaml、tests/security/**、tools/**、simulator/**、tests/integration/test_agent_security.py。现有失败注入测试由 B 等价迁移到新的处理器 seam（保留两类故障断言）。不修改 backend/bootstrap.py；如需装配改动，向 A 提交明确接口请求。
- C：frontend/**（排除 src/types/generated/**）、benchmark/**、scripts/evaluate.py、configs/benchmark.yaml、tests/e2e/**、evaluation_adapter/README.md（仅记录内部 adapter 与官方规范待确认）；不修改 backend、contracts、公共 CI，不实现伪官方 adapter。
- 每人另可修改 management/members/自己的 PROGRESS.md、AI_LOG.md、management/steps/step_01/自己的 REPORT.md、reports/tests/自己的目录；C 可写 reports/benchmark/{raw,metrics,charts}/ 下 step01 子路径；B 可写 reports/security/ 下 step01 子路径。个人报告不修改正式验收状态。
- requests/blockers/、requests/changes/ 允许每人以 S1-成员-任务ID 唯一命名新增；不覆盖他人记录。新路径、依赖锁、CI、共享配置及 conftest.py 的修改须先请负责人审批，指定唯一修改者。禁止删除原骨架、批量重构或伪造测试日志。

## 6. 集成验收硬门槛（全 P0）

- 所有 Bootstrap 27 项后端和 1 项浏览器原有行为断言继续成立；允许因已批准接口/注册表变化迁移测试断言，不得弱化；记录映射。
- 至少 24 个新增有效后端用例（A、B、C 各自建议分配 A≥10、B≥10、C≥4，原断言迁移不算新增）；新增至少 3 个真实浏览器用例：跨域、部分拒绝、UI/会话/重连中至少一项。测试计数是最低目标，不替代覆盖。
- 基线工具和 5 个新增工具都经真实执行验证，非法参数、权限、运动状态、未知工具、异常/验证失败、版本竞争不改状态。所有实际变更每次版本递增 1，只读不递增；跨域每步独立事务，无虚假全成功/全回滚。
- 多工具计划≤6，唯一 call_id，顺序执行；计划格式错误先拒绝；首个执行失败/拒绝后剩余步骤标记 skipped；并发相对指令的旧版本拒绝；不自动重试写操作。
- 同会话相对温度由最近确认成功的目标与实时状态解析；无依据/冲突澄清；跨会话不借用历史。记忆与 UI 数据不是授权。明确只支持约定 P0 表达，不宣称泛化。
- OpenAI compatible 本地模拟 HTTP 多工具全链路 + 失败场景测试，不能默默降级 Mock；真实厂商验证遗留未关闭时如实记录。
- UI 仅依据 API/WS 真实状态，失败/部分成功/跳过显式显示；用户操作同一聊天安全路径；不得伪造成功或绕过安全。
- 24+ 独立评测样例必须逐条执行，覆盖成功、跨域、指代、拒绝、恢复/异常；核心指定样例必须 100% 通过，全部实际结果含失败均输出，不用估计分数。无真实模型时报告 Mock 指标，不能当作真实模型理解分。
- 命令（Linux 根目录）：sh scripts/setup.sh；.venv/bin/python -m pytest -ra；.venv/bin/python -m scripts.contracts.validate_contracts；npm --prefix frontend run build；npm --prefix frontend run test:e2e（先安装 Chromium）；.venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output reports/benchmark/raw/step01/results.json。Windows 使用 setup.ps1 与 .venv/Scripts/python.exe 等效命令。CI 必须对集成/合并 SHA 通过。
- 真实模型、Windows 按 Bootstrap CLOSEOUT_CHECKS.md 补验；若尚无条件，负责人保留遗留，不影响此次批准的基线范围，但最终交付前必须关闭。
- 安全扫描、git diff --check、依赖锁、无密钥/个人数据/构建产物、所有失败证据、更新报告。没有执行环境的检查必须标记未执行，不得以 fixture 测试替代实际集成。

## 7. 向比赛最终目标的映射
Step 1 直接打通 L1 文字、跨域、多轮基础、界面/审计；为 L2 上下文稳态、工具检索、路径优化及扩域建立可扩展入口；安全有统一强制执行边界。Step 2 优先补足 L1 语音、剩余域、UI 指代和官方可测路径；Step 3 增强 L2、安全与量化对比；其后根据进度集中集成、评测与交付。保持最终 ZIP/报告/演示和官方 adapter 的准备，不在此阶段冒充官方协议。


## 8. A0 正式交接（当前执行授权，优先于上文历史发布步骤）

负责人批准 A0；PR #4 已合入 integration/step-01，冻结契约 0.2.0，gate SHA `510f3ffd3c16ef2e328e51eb00feb83c2f79157d`。三人实施分支从该 SHA 的后继管理同步提交建立，契约及业务代码与 gate 完全一致；准确实施基线 SHA 从远程分支读取。A1–A4、B1–B4、C1–C4 均授权开发，ready 指可开展本成员工作，不取消先后依赖；A4/C4 最终真实集成依赖未齐时必须标 blocked 并提交可验证部分。A1/A3 负责等价迁移 A0 单工具过渡断言；A1 补充结果 ID、成功/安全判定一致性校验及测试（如须修改公共契约先提变更申请）；B3 实现锁内版本复检，C2 使用 generated TS 和受控名称。未获批准不得改冻结契约或直接向 main 提交。Step 2 未授权。
