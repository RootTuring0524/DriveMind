# DriveMind V4 F4 CLOSEOUT — 独立审计发现（按严重度）

- 审计对象：`C:\Users\Root Turing\Desktop\drivemind\v4-f4-closeout-dsh`，分支 `feature/v4-f4-closeout-dsh`
- 审计起点：baseline `a878a2d286e3980b193687fced831326a10026a9`（`Merge reviewed F4 candidates #48 #49 #50…`）
- 审计时间：2026-12-13 18:57–19:17（Asia/Shanghai）。**审计期间工作区被其他协作者持续写入未提交的 final-correction 改动**（19:00–19:15，见 findings #1），因此本报告把“已提交候选 a878a2d”和“工作区 WIP”严格分开陈述；本报告不追逐 19:17 后的继续变化。
- 结论摘要：**已提交候选 a878a2d 在干净树上本地 pytest 全绿（860 passed）；但它不是可放行 CLOSEOUT 状态**：无 CI/PR/SHA 证据、E2E 用例与后端实际行为冲突、DriveJourney 产品入口未接、若干部位产品行为仍坏；而正在补的 final-correction 补丁未提交、无测试、且当前使 2 个既有测试回归。
- 逐项状态见 [backlog-status.csv](backlog-status.csv)，完整矩阵见 [backlog-audit.md](../../../../handover/v4-f4-closeout-dsh/backlog-audit.md)。

---

## 1. 【S0 阻断】final-correction 补丁未提交、审计快照时无测试，并已使既有测试回归

**证据**

- 审计开始（18:57）`git status` 干净；18:58–19:08 期间工作区先后出现 7 个源文件未提交修改：`drivemind/contracts.py`、`drivemind/contracts_v4.py`、`drivemind/scenario_api.py`、`drivemind/core/{confirmations,language,scenarios}.py`、`drivemind/services/vehicle_controls.py`。`git status` 显示这些均为 `M`，且**截至 19:02–19:08 快照没有新增/修改任何测试**（19:15 后才出现新测试文件，见本条末尾状态更新）。
- 干净 `a878a2d` 树（`git archive` 解包）全量 pytest：**860 passed, 1 warning, 208.91s**。
- 同一命令在审计时工作区：**857 passed, 3 failed, 205.47s**。两个行为回归均可归因于未提交改动（同一测试在干净 tree 上通过）：
  - `tests/v3/test_v4_core_orchestration.py::test_proactive_plan_validates_policy_and_commits_once` → `KeyError: 'tasks'`（`tests/v3/test_v4_core_orchestration.py:192`）；
  - `tests/v3/test_f1_final.py::test_snapshot_cursor_isolation_observation_and_checkpoint` → updates 变更序列多出 `scenario` 事件（`tests/v3/test_f1_final.py:194`）。
  - 第三个失败 `test_mock_fuel_landmark_reaches_runtime_end_to_end` 是工作区 `.drivemind` 目录 `PermissionError [WinError 5]` 环境/ACL 问题，非代码回归。
- 未提交改动含新增契约/路由（`drivemind/contracts_v4.py` 的 `JourneyPlanRequest/JourneyStopIntent/JourneyPlanOutcome`，`drivemind/scenario_api.py:126-196` 的 `/api/v4/journeys/plan`、`journeys/change→plan_edit`），这些是 INT-02 之前缺失的产品接线，但**全部无测试、无证据、未提交**。
- 审计结束时（19:08 后）该补丁仍在变化（`scenario_api.py` 新增两处 `plan_edit` 调用）。

**影响**：不能把“final correction 修复了 F4 缺口”写进任何结论；当前工作区不是可提交/可 CI 状态。若直接提交，CI 的 pytest job 会红。

**状态更新（19:11–19:17，审计执行后仍在变化）**

- 19:15 起出现新的未提交测试 `tests/v3/test_f4_closeout_core.py`（7 tests，覆盖慢路径座舱确认/相对值/车窗驻车/行程创建修改取消/模拟驱动/derived facts）；审计运行该文件：**7 passed**。但测试为刚写入，未提交、未评审断言强度，也未进入全量回归。
- 19:17 复核两个此前失败的回归：`test_v4_core_orchestration.py::test_proactive_plan_validates_policy_and_commits_once` 已通过；`test_f1_final.py::test_snapshot_cursor_isolation_observation_and_checkpoint` **仍失败**（`tests/v3/test_f1_final.py:194`，updates 多出 `scenario` 变更）。全量套件未在最新工作区重跑。
- 该期间又修改了 `drivemind/core/state.py`、`drivemind/services/journey.py`、`frontend/src/v3/contracts.ts`。

**建议动作**：把补丁拆成可审查的小提交；为每个行为补测试（相对温度/风量、seeded telemetry、derived facts、journeys API、cabin confirmation）；先本地全量 pytest 变绿再推 CI；清理两个既有测试的语义冲突或修正补丁根因。

---

## 2. 【S0 阻断】合并候选的 E2E 用例与后端实际行为冲突，CI 必红

**证据**

- CI 会跑 E2E：`.github/workflows/ci.yml:27`（`npm --prefix frontend run test:e2e`）。
- `frontend/tests/v3/f4-integration.spec.ts:75-80` 用真实后端断言：点击“副驾温度升高一度”后状态应为“待澄清”、回复含“请明确要操作的功能”。
- 但合并候选 `a878a2d` 已包含 DSH 车控 fast path + Codex `registry.fast_matches` 修复；审计实测产品 turn（dev/all10，`/api/v3/turn`）：`副驾温度调到24度` → `fast/success`；按钮实际发送的正是 `副驾温度调到N度`（`frontend/src/v3/components/VehiclePanel.vue:76,206-207`）。同时 pytest `tests/v3/test_f4_services_integration.py:98-100` 也断言 `path=="fast" && status=="success"`。
- 另一条 stub 用例把“服务端澄清”写死为预期回复：`frontend/tests/v3/v4-cockpit.spec.ts:259-277`（stub 下不会失败，但语义已过时，会掩盖真实故障）。

**影响**：a878a2d 的 E2E 在真实后端用例上失败；ZCode F4 报告的“48/48”是在修复前/另一分支状态，不能代表合并候选。

**建议动作**：把 `f4-integration.spec.ts` 的 cabin 用例改为断言真实执行结果（success + 车辆字段变化），保留对“不匹配短语→澄清”的负例；`v4-cockpit.spec.ts` 的 stub 回复同步更新。

---

## 3. 【S0 阻断】最终候选 a878a2d 没有任何 PR/CI/SHA 证据归档

**证据**

- 全仓 grep `a878a2d` = **0 处**引用（handover/management/reports 均无）。
- `management/final_v4/task_state.yaml:13-16` 的放行门槛要求 `management_commit_ci: required_success`；F1/F2 的 CI 号只存在于更早 SHA（`management/final_v4/ACCEPTANCE.md:5`：49075099763/49075104629/49075540575；`handover/f2-zcode/F2-REPORT.md:3`：49076149231）。
- F4 交接只说“最新 HEAD/PR/CI：见最终交接消息和 PR”（`handover/f4-services-completion.md:8,126`），仓库内无最终 PR 号/CI run/结果。
- 唯一归档的 F4 CI 是**失败**的初始构建：`handover/v4-f4-core/README.md:3`（Push CI 49086030778、PR CI 49085997809 失败于前端构建）。
- 可按 `a878a2d` 复现的只有代码本身；没有“该 SHA 的 CI 已通过”的任何可验证记录。

**影响**：CLOSEOUT 的工程门槛（ENG-03/06/07、ACCEPTANCE G1 的“候选/合并后 CI 均需实际通过”）无法判定为满足；也无法排除合并候选仍带构建/E2E 问题（见 #2）。

**建议动作**：在最终候选 SHA 上重跑 CI 并归档 run id/结果到 `handover/v4-f4-closeout-dsh/`；同时记录 PR 号与合并方式；E2E 修正后（#2）再跑。

---

## 4. 【S0 阻断】唯一权威状态文件停留在 F2/F3 启动前，与实际严重不一致

**证据**

- `management/final_v4/task_state.yaml:2` `stage: F2_F3_authorized_pending_release_gate`；`:9` `formal_feature_branches: pending_management_ci_and_creation`；`:30-235` 205 项全部 `status: pending`。
- 实际 Git 历史已合并 F2/F3（`67373fb`，4 父合并）和 F4 三候选（`a878a2d`）；分支/候选 commit 都存在。
- `management/final_v4/BACKLOG.md:1-8`、`TEAM.md:1`、`DECISIONS.md:1`、`REQUIREMENTS.md:1`、`ACCEPTANCE.md:1`、`progress/F1_ACCEPTED.md:1-4` 顶部仍写“Current authority — F2/F3（conditional activation）”；F4 授权/CLOSEOUT/AC 未写入权威文件。
- `management/final_v4/ACCEPTANCE.md:5-12` 只有 G1（F1）实际门槛与 G2–G5“后续”，**没有 F4 CLOSEOUT 的验收门槛定义**。

**影响**：ENG-03“唯一需求与任务状态”未落实；任何“F4 已验收/已关闭”的说法缺少权威依据；ENG-04/ENG-05 只能 partial。

**建议动作**：由总控在本分支建立 F4 CLOSEOUT 权威段（状态、候选 SHA、CI、证据、未完成项、责任人），并同步 `task_state.yaml` 的 205 项状态；本审计不修改该文件。

---

## 5. 【S0 阻断】DriveJourney（INT-02）在产品中不可达：适配器是死代码，`/journeys/change` 只登记意图

**证据**

- 干净 `a878a2d` 树中 `drivemind/services/journey_adapter.py` 的 `plan_intent/plan_edit` **无任何生产调用点**（grep `drivemind/**` 排除自身 = 0）；`journey_adapter.py`/`journey.py:217-520` 只在测试与 `business_facts` 的只读事实构造中使用。
- `/api/v4/journeys/change` 提交版本只有 `return await hub.change_journey(command, token)`（`drivemind/scenario_api.py:111-113`）；`ScenarioHub.change_journey` 只做 `stage_journey_edit`（`drivemind/core/scenarios.py:263-268`），不解析目的地、不重算、不发布新 plan。
- 因此：用户无法创建行程；也无法让“修改目的地”真正重算。ZCode 的 F4 UI 只能如实显示“修改已记录，等待重新核验”（`handover/f4-zcode/F4-REPORT.md:30,62`）。
- 审计时工作区 WIP 正在补 `/api/v4/journeys/plan` 与 `plan_edit` 接线（工作区 `drivemind/scenario_api.py:126-196`），但未提交、未测试（见 #1）。

**影响**：MAP-06/07、TRIP-04/05、NEW-10..13 只能 partial；“核心行业创新—能源感知出行”在产品层尚未闭环。

**建议动作**：把行程创建/重算入口与测试提交（含 live 下拒绝 mock route 的断言），并在 E2E 里走一次“创建→修改→重算”真实链路；无真实 provider 时保持 unknown 而非假 plan。

---

## 6. 【S1 高】座舱 UI 部分短语在合并候选上直接失败，与“全部控件真实执行”的报告声明不符

**证据**（审计对 20 条 UI 实际短语做产品 turn，dev/all10）

- 成功：`副驾温度调到24度`、`打开空调`、`关闭空调`、`风量调到60%`、`主驾座椅加热调到2档`、`副驾座椅通风调到1档`、`氛围灯亮度调到55%`（fast/success）。
- 失败：
  - `切换内循环` / `切换外循环` / `循环设为自动` → `slow/clarify`（“请明确要操作的功能、城市或参数”）。UI 发送的是“切换外循环/切换内循环/循环设为自动”（`frontend/src/v3/components/VehiclePanel.vue:198-200`），而解析器只接受“切换到/调成/设为/打开/开启”（`drivemind/services/vehicle_controls.py:335`）。
  - `氛围灯颜色调为橙色` / `氛围灯颜色调为蓝色` → `slow/clarify`。UI 预设短语为“氛围灯颜色调为X色”（`VehiclePanel.vue:89-92,242`），解析器动词集合不含“调为/颜色调为”（`vehicle_controls.py:354-357`）。
  - `主驾车窗调到30%` / `关闭主驾车窗` / `左后车窗调到20%` → `fast/failed: 需要已核验的驻车状态`。车窗工具声明 `parked_only`（`vehicle_controls.py:451-455`），但新开产品会话没有 parked telemetry 基准（提交版本无初始遥测；初始 motion 未知），所以按钮在任何普通会话中必然失败。
- 报告声明冲突：`handover/f4-zcode/F4-REPORT.md:9` 称“全部经同一产品入口提交规范短语…全部可真实执行”，同文件 `:10` 又称 12 条短语走慢路径澄清；实际合并后 fast 路径已生效但仍有上述具体缺口。

**影响**：CAR-03/05/06 交付为 partial；评审/演示时点这些按钮会得到澄清或驻车错误。

**建议动作**：修 `_CIRC`/`_AMBIENT_COLOR` 动词集合与 UI 短语对齐（或改 UI 短语）；为车窗提供“用户显式驻车”或初始模拟驻车状态（并由 SAFE 审查），补产品级测试（直接断言 `path/status/vehicle`）。

---

## 7. 【S1 高】慢路径座舱确认 guard 过严：复合指令必被拒绝，且该路径几乎没有测试

**证据**

- 未提交 WIP 在 `drivemind/core/language.py:270-306` 增加 `_cabin_proposal_matches`：对查询做 clause 切分后，要求**每个 clause** 都能用 `fast_arguments(step.tool, text)` 解析，且解析结果与该 step 的 arguments 完全相等，才允许进入确认。
- 审计用自定义 Planner 提议 `cabin_climate_set`（`passenger_temperature_c=24`），查询为真实复合指令“导航去公司，然后把副驾温度调到24度”：结果 `status=failed`、`outcome=permission_denied`、`confirmation=None`。原因即第一个 clause “导航去公司”解析失败 → guard 直接 False。
- 反过来，能通过 guard 的单 clause 短语早已被更快的 `registry.fast_matches` 命中（`drivemind/core/registry.py:69-73`），因此“模型提议 + 确认”的座舱慢路径只在极窄场景可达。
- WIP 同时改了 `drivemind/core/confirmations.py:34-48`（`cabin_control` target 映射）与 `drivemind/contracts.py` 的 target Literal；**审计在 19:02–19:08 快照未见针对这些新行为的测试**。19:15 后出现未提交的 `tests/v3/test_f4_closeout_core.py::test_slow_cabin_confirmation_and_multi_field`（单条 cabin 指令场景），但审计实测的“复合语句含非 cabin clause → permission_denied”这一场景仍无测试覆盖。

**影响**：INT-01“慢路径模型提议座舱写入需可确认”在真实复合请求下不成立；若按 ZCode 的最初网关（`handover/f2-services-core-requests.md:47-66` CORE-REQ-1/2）验收，会直接判失败。

**建议动作**：明确设计——要么只允许“整句即完整座舱命令”的确认（fast path 已覆盖，WIP 应删除冗余慢路径），要么允许复合语句中“其它 clause 不参与本 step 解析”（当前实现禁止）；补针对复合指令、越权字段、过期、否定/条件、reported speech 的测试并提交。

---

## 8. 【S1 高】A4-expanded 证据无法绑定到候选代码：run_sha 为空、声明基线非候选、F2/F4 数据集 SHA 不一致

**证据**

- `reports/evaluation/v4/a4-expanded-f4/a4-expanded-run.json:26` `declared_baseline_sha = 689ca94…`（F1 管理基线，不是 F4 候选 `67373fb/a878a2d`）；`:27-28` `run_sha=null`，并注明“本轮未调用 git”。
- 同一文件 `:31-33` 记录的用 case 定义数据集 SHA=`a4ad7b72…`；而 `reports/evaluation/v4/a4-expanded-dev/a4-expanded-run.json:31-33` 记录的 SHA=`373e39ee…`。即 F2 dev 与 F4“重跑”使用的是**不同版本**的 24 条用例定义；当前仓库 `evaluation_adapter/a4_expanded_cases.jsonl` 的 SHA=`a4ad7b72…`（= F4 版），F2 dev 版已不在仓库。
- `reports/evaluation/v4/f4-services-report.md:113` 却写“A4-expanded 重新执行结果与 F2 设计一致”。
- 归档的 `a4-expanded-*.jsonl` 是 48 条**结果记录**，不含 24 条 case 定义正文；外部路径 `C:\…\v4-f4-services-dev\evaluation_adapter\…` 指向另一工作树，审计时不可见。

**影响**：EVAL-14/EVAL-20 只能 partial；证据无法证明“跑在哪个代码版本/哪版用例”上，也无法证明与 F2 可比。

**建议动作**：重跑时写入实际 `run_sha`（`git rev-parse HEAD` 或 dirty 标记）、把 case 定义随证据归档、在报告里核对/披露数据集 SHA 变化原因；若规则要求“同一冻结集”，必须回归到同一 SHA。

---

## 9. 【S1 高】“全绿”声明（pytest/E2E/构建/Windows）无原始日志，审计环境不可复跑

**证据**

- `handover/f4-zcode/F4-REPORT.md:45-53` 声称：vue-tsc 零错误、vite build 通过、Chromium E2E 48/48、pytest 849/849、真实后端集成 6/6；目录内只有 2 张截图，没有原始日志或 JSON 报告。
- `reports/evaluation/v4/f4-services-report.md:18` 声称 859 passed；`reports/f4-services/full-pytest.txt` 存在，但只覆盖 DSH 服务分支的运行（且为 UTF-16，见 #10），不是合并候选的 CI 运行。
- 审计环境 `frontend/node_modules` 不存在且禁止联网安装，无法本地复跑 typecheck/build/E2E；只能依赖 CI，而候选 CI 从未归档（#3）。

**影响**：构建与 E2E 门槛实际处于“不可验证”状态；结合 #2，大概率 CI 红。

**建议动作**：在最终候选 SHA 上跑 CI 并归档完整日志/报告（含 E2E list 输出与截图目录）；把 `handover/f4-zcode/` 缺的日志补入。

---

## 10. 【S2 中】关键测试日志为 UTF-16LE、被 git 当二进制；并通过数量口径不一致

**证据**

- `reports/f2-services/full-pytest.txt`、`reports/f4-services/full-pytest.txt`、`reports/f4-services/core-f1-targeted.txt` 首字节均为 `FF FE`（UTF-16LE），`git diff --stat` 显示为 `Bin`。UTF-8 工具/CI/审计脚本不能直接读取。
- F4 报告声称 859 passed（`reports/evaluation/v4/f4-services-report.md:18`）；审计在干净 `a878a2d` 上跑出 **860 passed**（208.91s）。差 1 条未被解释/归档。另 F4-ZCode 报告称 849（`F4-REPORT.md:52`），三方数字口径不一致。

**影响**：证据可读性/可审计性差；测试数量口径不一致会削弱可信度。

**建议动作**：用 `Out-File -Encoding utf8`（或 Python 写 UTF-8）重存日志；在报告中统一“命令 + 环境变量 + SHA + 数量”的四元组。

---

## 11. 【S2 中】Windows/DEP 实际验证（doctor/一键启动/中文路径/端口/断网/重启）无日志归档，且工作区存在 ACL 限制

**证据**

- `handover/f4-zcode/F4-REPORT.md:32-43` 的 Windows 表格声称 doctor exit 0、中文+空格路径 UTF-8 读写、端口冲突文案、一键启动+浏览器连接、断网运行、多次起停均通过；无对应日志/命令输出归档（`handover/f4-zcode/` 只有报告与 2 张任务中心截图）。
- 审计在同一 Windows 机器上跑 pytest 时，工作区 `.drivemind` 目录触发 `PermissionError [WinError 5]`，导致 1 个测试失败；F2/F4 报告所描述的“改用可写镜像树跑全量测试”（`handover/f4-services-completion.md:64`、`reports/evaluation/v4/f4-services-report.md:10`）正是绕过该 ACL 的做法。这说明**交付路径的真实 Windows 行为仍需实测证据**，镜像树通过不能替代。

**影响**：DEP-04/05/07/10、EVAL-15 只能 partial；Windows 干净目录验收（G5）无证据。

**建议动作**：在干净目录/干净机上按 DEP 项逐条执行并归档命令+输出+截图+退出码；修复或明确记录 `.drivemind` 目录权限问题（属于真实产品可用性）。

---

## 12. 【S2 中】`versions.md` 没有 V4/F2/F3/F4 的贡献与人工审核记录

**证据**

- `versions.md` 共 77 行，最后内容为 S6 交付复核；无 V4（F1/F2/F3/F4）模块来源、人工贡献、逐文件审核记录（全文仅 3 处匹配 “V4/决赛” 等词，均为历史/背景句）。
- ENG-08 要求 `versions.md` 反映真实人工贡献与审核（`management/final_v4/BACKLOG.md:214`）；O-CLOSE 决策也要求补 V4 记录。

**影响**：ENG-08 partial；交付材料（报告/答辩/决赛审核）缺少“谁做了什么、何时审核”的权威记录。

**建议动作**：按 F1–F4 三个角色补 `versions.md` 行：来源、实际贡献、理由、人工审核状态（含“未审核”如实标注）。

---

## 13. 【S2 中】真实服务/真实语音/官方评测类条目按设计仍 blocked，必须继续如实标“未验收”

**证据**

- `VOICE-01/02`（真实 ASR/TTS 最终验收）在权威需求中标注“F5 另行授权”（`management/final_v4/REQUIREMENTS.md:15`），F4 报告本身也写明费用=0、真实调用未做（`handover/f4-zcode/F4-REPORT.md:5,43`）。
- `EVAL-08`（M5 语音）、`EVAL-16`（真实服务恢复）同为“待授权”；`EVAL-15` Windows A5 无证据。
- 真实 DeepSeek/高德/百炼调用在 F2/F3/F4 授权文本中一律禁止（`management/final_v4/DECISIONS.md:2`）。

**影响**：这些是外部授权边界，不是代码缺口；但 CLOSEOUT 报告不得把它们写成“已通过”或从分母里剔除。本审计状态：blocked 4 条（VOICE-01/02、EVAL-08/16）。

**建议动作**：在 CLOSEOUT 结论里单列“待授权清单/责任方/解锁条件”，不与代码完成度混算。

---

## 14. 【S2 中】现有量化数字全部是离线 dev/MockPlanner，不得当作官方/真实成绩

**证据**

- `handover/v4-core-round2/metrics/comparison.json`：A2 14/50、A2 fault 6/10、A4 10/10（`metrics-a4.json` `measured=false`）、M6 23/40、semantic 3/6（`metrics-semantic.json` `measured=false`）。
- A3 12/12 零模型调用与 22/22 本地断言来自 `metrics-a3.json`（离线 dev）；A4-expanded F4 `status=offline_deterministic_component`、`network_calls=0`、`paid_calls=false`（`a4-expanded-run.json:1-20` 附近字段）。
- `reports/evaluation/v4/f4-services-report.md:6` 自己也声明“全部为离线确定性验证”。

**影响**：若在 CLOSEOUT/汇报材料中把这些数字与官方 M1–M6/A1–A5 阈值并排，容易被误读为成绩；A4 “3→10 域增幅≤50% 或≤T2”无法由离线合成数字判定。

**建议动作**：报告统一标注“dev/MockPlanner/离线组件自测，非官方口径”；官方阈值/窗口仍按 `unknown` 处理（与 `a4-expanded-run.json` 的 `official_thresholds` 字段保持一致）。

---

## 15. 【S2 中】WIP 引入了安全/状态语义变化（初始遥测、enroll 前置条件、事实自动发布），无测试与安全评审

**证据**（工作区未提交 diff，审计时点 19:02–19:08）

- `drivemind/core/scenarios.py` 在 `_create_session` 中为 dev/contest 会话自动注入一条模拟 telemetry（`seeded` 标志），并允许第一个客户端事件替换它（`book.seeded`/`SchemaEvent` 顺序校验分支）；恢复会话改用 `_create_session(seed_telemetry=False)`。
- `enroll` 的“新空会话”检查从 `book.latest` 放宽为 `book.latest and not book.seeded`（同文件），改变了 MEM-03/04 与 SAFE-10 的语义边界。
- `scenarios.py` 在 `set_journey`/事件 dispatch/observe 后调用 `_refresh_derived_facts` 自动发布 energy/navigation 业务事实；异常被 `LOG.exception` 吞掉（只记录不抛出）。
- 这些变化**没有对应测试**，也没有 SAFE-10/SAFE-11 所需的越权/并发/恢复回归。（19:15 后新增的 `tests/v3/test_f4_closeout_core.py` 覆盖了相对调节/车窗驻车/行程 API/derived facts 的部分行为，但未覆盖 enroll 前置条件放宽、恢复会话、并发/顺序/越权语义。）

**影响**：为修 CAR-15/CAR-05（初始状态/车窗）引入的状态注入会改变会话初始状态、档案登记与事实时序；若不经测试直接进 CI，可能出现“新会话不再空”的回归（审计的 2 个失败正与场景变更有关）。

**建议动作**：把 seeded telemetry 设计写成契约级变更（谁触发、dev/contest/live 边界、恢复/撤销语义）；补 enroll/恢复/并发/顺序测试；`_refresh_derived_facts` 的异常处理需明确“绝不静默伪造事实”。

---

## 16. 【S3 低】证据/报告与仓库的可追溯性问题（补充）

- `handover/f4-services-completion.md`/`reports/evaluation/v4/f4-services-report.md` 记录日志路径指向 `reports/f4-services/*`（存在但 UTF-16，见 #10）、`reports/f4-services/first-failure-*.txt`（存在但与 `git diff --stat` 显示为二进制/不可读）；`handover/v4-f4-core/logs/initial-build.txt` 为失败构建原始日志（已正确保留）。
- A4-expanded F4 的 `evidence_path` 指向 `C:\Users\Root Turing\Desktop\drivemind\DSH\.f4-a4-evidence\*`（DSH 工作区绝对路径，非本仓库路径），换机/归档后不可解析。
- `reports/evaluation/v4/f4-services-report.md:10` 与 `handover/f4-services-completion.md:64` 都记录了“v4 工作区 ACL 限制、全量测试在 DSH 可写镜像执行”，但未归档镜像树的 SHA/清单差异核验；这使 859 passed 与仓库树之间缺少“同代码”证明。

**影响**：可审计性不足，但不改变功能状态判断（已并入 #8/#9/#10 处理建议）。

---

## 复现命令（审计实际执行，离线零费用）

```powershell
# 干净基线全量（本审计结果：860 passed）
git archive --format=tar --output=$env:TEMP\head.tar a878a2d
tar -xf $env:TEMP\head.tar -C $env:TEMP\headtree
$env:PYTHONPATH=$env:TEMP\headtree; $env:PYTHONDONTWRITEBYTECODE='1'
$env:TEMP=$env:TEMP; $env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
python -m pytest -q -p no:cacheprovider            # 860 passed, 1 warning, 208.91s

# 工作区（含未提交 WIP）：857 passed, 3 failed（2 行为回归 + 1 .drivemind ACL）
python -m pytest -q -p no:cacheprovider
python -m pytest tests/v3/test_f4_services_integration.py tests/v3/test_f4_remaining_services.py -q  # 10 passed
```

## 放行前必须成立的 6 个条件（建议作为 CLOSEOUT 门槛）

1. 有且只有一个候选 SHA；工作区干净；该 SHA 的 PR/CI（pytest + contracts --check + frontend build + E2E）实际通过并归档 run id 与日志。
2. E2E 用例与后端实际行为一致（#2），前端 typecheck/build/E2E 三件套在最终 SHA 上通过。
3. INT-02 行程创建/修改/重算产品链路可用并有测试；无真实 provider 时保持 unknown（#5）。
4. 座舱 UI 每个按钮都有真实产品 turn 测试覆盖并通过；无“点击即失败/澄清”的死按钮（#6）。
5. final-correction 行为（相对调节、seeded telemetry、derived facts、确认映射、journeys API）有测试且全量 pytest 绿（#1/#7/#15）。
6. 权威管理状态（task_state/BACKLOG/TEAM/ACCEPTANCE）更新为 F4 CLOSEOUT，205 项逐项状态与证据引用可追溯；真实服务/语音/Windows 未验收项单列阻塞（#4/#11/#13）。
