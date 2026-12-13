# DriveMind V4 F4 CLOSEOUT — 独立审计发现（按严重度）

- 审计对象：`C:\Users\Root Turing\Desktop\drivemind\v4-f4-closeout-dsh`，分支 `feature/v4-f4-closeout-dsh`
- 首次审计：baseline `a878a2d286e3980b193687fced831326a10026a9`，2026-12-13 18:57–19:17
- **增量复审计（本版）**：候选 `e522d47dfec0e4bac553efedc4238bf194662efb`（`F4 closeout: connect cabin confirmation, journey product API, telemetry simulation, derived facts`，父 `a878a2d`），2026-12-13 19:37–19:52，**只复核自首次审计以来变化的范围**（cabin 慢确认/相对值/多字段/字段权限、`/journeys/*`、simulation drive/fault、derived facts、seeded cockpit telemetry、前端 E2E 断言、新增测试）。
- **最终修正复审计**：代码提交 `23e0e83e12e001d99a284a1955806395ea35c843`（`F4 closeout: fix journey stops evidence 500; archive final offline evidence`，父 e522d47），2026-12-13 19:50–20:05，只复核 stops 500 修复、新增测试与归档证据（`tests/v3/test_f4_closeout_core.py` 12 tests、A4 manifest、ci-evidence、README/closeout-report）。审计收尾时仓库 HEAD/`origin/feature/v4-f4-closeout-dsh` 前进到 `56bd16c7ae1cdfa054a99736bc6785f157cc824b`（`F4 closeout: bind A4 evidence manifest to final code commit`）——仅 2 个报告文件（manifest.json/closeout-report.md）且 `git diff 23e0e83..HEAD -- drivemind tests frontend` 为空，代码行为与 23e0e83 相同；manifest 的 `code_commit` 值为 23e0e83，5 文件哈希经审计复算一致。
- 复审计/最终修正时工作区状态（均非本次审计修改）：e522d47 之后由其他协作者写入的 2 个 seed 测试、A4 证据/CI 证据/README，已在 **23e0e83** 归档提交；A4 `manifest.json` 绑定与 `closeout-report.md` 小改已在 **56bd16c** 提交（manifest `code_commit=23e0e83`，哈希经审计复算与证据一致）。审计收尾时工作区**只剩本审计的 3 个报告文件被修改**。**审计者自身未改任何源码或测试。**
- 逐项状态见 [backlog-status.csv](backlog-status.csv)（首轮 39 个受影响 ID + 本轮 stops 修复涉及 5 个 ID 更新），完整矩阵见 [backlog-audit.md](../../../../handover/v4-f4-closeout-dsh/backlog-audit.md)（末尾有复审计 addendum）。

**复审计结论摘要**：e522d47 把首轮的全部 S0 产品断点修成了可运行路径——cabin 慢确认/相对值/多字段/字段权限、行程创建/修改/重算/取消、模拟驱动/驻车/故障、seded cockpit 遥测与 derived facts 均有实现且审计复跑通过；本地全量 pytest 为 **867 passed + 1 个仅由工作区 `.drivemind` ACL 引起的环境失败**（代码层面绿；负责人镜像树报告 868 passed），契约检查通过。**最终修正 23e0e83 又修复了 stops 500**：带 stops 的 `/journeys/plan` 不再 500——短停留可 `planned`，长停留/多站因路线证据到期降级为 **honest `unknown`**（保留 stops 预览、不选路、不伪造），新增测试通过（审计全量复跑：**871 passed + 1 个同一 ACL 环境失败**，collected 872，与负责人 872 passed 一致）。**仍不能放行 CLOSEOUT 的剩余阻断**：①管理状态文件仍停留在 F2/F3 且 205 项全 pending；②真实服务/语音/Windows 验收仍 blocked；③`ci-evidence.md` 声称 run `49104744477`/`49104692013`（e522d47）success 含 E2E，但在审计环境离线**无法独立核验外链**，且 23e0e83/56bd16c 尚无独立 CI 记录，需负责人/总控确认；A4 证据 manifest 已在 `56bd16c` 提交并绑定 `code_commit=23e0e83`，5 文件哈希经审计复算一致。

---

## 1. 【已解决·残留 S2】final-correction 已由 e522d47 + 23e0e83 提交并通过本地验证；残留工作树收口与最终 CI 归档

**首次审计时的问题**：a878a2d 之后的工作区 WIP 未提交、无测试、使 2 个既有测试回归。

**复审计现状（当前真相）**

- `e522d47` 已提交（作者 `DSH Closeout <dsh-closeout@local>`，2026-12-13 19:36:14 +0800），包含 11 个源码/契约文件、前端生成类型、前端 E2E 断言、`tests/v3/test_f4_closeout_core.py`（8 tests）与 API 交接文档。
- 审计在 e522d47 上复跑全量 pytest：**867 passed, 1 failed, 1 warning, 106.75s**（868 collected）。唯一失败 `tests/v3/test_backend_s5_mock_business.py::test_mock_fuel_landmark_reaches_runtime_end_to_end` 是工作区 `.drivemind` 目录 `PermissionError [WinError 5]` 的环境/ACL 问题（同一测试在可写干净树中通过；详见 #11），不判为代码回归。负责人镜像树结果为 **868 passed**，与审计 868 collected 一致。
- **最终修正 `23e0e83`**：加入 stops 证据修复 + 归档证据，`tests/v3/test_f4_closeout_core.py` 增至 **12 tests**（含 stops 不 500、confirmation revision 重校验、seed enroll/restore 等）；审计全量复跑 **871 passed, 1 failed（同一 ACL 环境）, 1 warning, 196.56s**（collected 872），closeout 文件 12 passed；与负责人镜像树 872 passed 一致。仓库/远端 HEAD 均为 23e0e83。
- 契约检查 `python scripts/generate-v3-contract.py --check`：**exit 0**（审计复跑）。
- 残留：
  - 23e0e83 自身的 **CI run/日志**尚无独立归档（ci-evidence 只覆盖 e522d47，见 #3/#9）。
  - A4 `manifest.json` 绑定与 `closeout-report.md` 小改已由 `56bd16c` 提交（manifest `code_commit=23e0e83`、哈希经审计核对一致）；审计收尾时工作区仅剩本审计的 3 个报告文件被修改，无需再收口他人未提交项。
  - 首次审计观察到的另一个回归 `test_f1_final.py::test_snapshot_cursor_isolation_observation_and_checkpoint` 在 e522d47/23e0e83 上均已通过。

**建议动作**：提交 manifest/closeout-report 收尾改动（或明确排除）；触发并在最终 SHA 上归档 CI（pytest + contracts + build + E2E）run id/日志。

---

## 2. 【已解决·残留 S2】前端 E2E cabin 断言已改为真实执行，静态一致；运行时待 CI 确认

**复审计现状（当前真相）**

- `frontend/tests/v3/f4-integration.spec.ts:75-83` 已改为：点击“副驾温度升高一度”→ 期望 exchange 出现 `副驾温度 25°C`，且 `turn-status` 计数为 0（不再期望“待澄清”）。
- 审计用真实产品 turn（dev/all10，ASGI）验证该按钮实际发送的短语 `副驾温度调到25度`：**path=fast, status=success, reply="座舱空调（模拟车辆）：副驾温度 25°C。"**，与 E2E 断言文本完全一致。
- 首轮审计指出的“E2E 与后端行为冲突、CI 必红”在 e522d47 上已消除。
- 残留：E2E 在本地无法运行（负责人报告 Playwright loader 在本 DSH shell 报 duplicate @playwright/test；审计环境无 `frontend/node_modules` 且禁止联网安装）。已在 `23e0e83` 归档的 `reports/evaluation/v4/f4-closeout-dsh/ci-evidence.md` 与 `handover/v4-f4-closeout-dsh/README.md` 声称 e522d47 的 GitHub Actions **E2E success**（run 49104744477 / 49104692013）；审计环境离线无法独立核验外链。`v4-cockpit.spec.ts` 中 stub 的旧 clarify 语义仍在（stub 用例不受影响，但语义已过时）。

**建议动作**：由有联网权限者核对 run 结论，并把 23e0e83 的最终 CI run 结论写入交接；顺手把 stub 用例的旧 clarify 语义改成 success 语义。

---

## 3. 【S0→S2（收尾更新）】CI 证据文件已归档，但外链无法离线核验且最终代码提交 23e0e83 尚无独立 CI 记录

**复审计现状（当前真相）**

- 候选链：`56bd16c`（当前 HEAD/origin，仅证据 manifest/报告绑定）← `23e0e83`（代码修复 + 归档证据，审计行为验证对象）← `e522d47` ← `a878a2d`；PR #51 draft → `candidate/v4-f4-final`。
- `23e0e83` 已归档 `reports/evaluation/v4/f4-closeout-dsh/ci-evidence.md` 与 `handover/v4-f4-closeout-dsh/README.md`，声称 e522d47 的 GitHub Actions run `49104744477` / `49104692013` 为 **success**（pytest、contract check、frontend build、Chromium E2E）；`ci-evidence.md` 明确“本地 Playwright 无法启动，本地不宣称为通过，GitHub Actions 在干净环境实际通过”，并说明最终修正提交会重新触发同一 workflow、最终以回复中的实际 SHA/run id/conclusion 为准。
- 审计环境离线（禁止联网），**无法独立核验 GitHub run/结论**；`23e0e83`/`56bd16c` 均在 e522d47 的 CI 之后新增（前者代码修复，后者仅证据绑定），尚无这两个 SHA 的独立 CI 记录归档。
- 首轮“完全没有 CI/PR 证据”已变为“有已归档的 CI 声明 + PR #51”。

**影响**：ENG-06/07 仍只能 partial，直到 23e0e83（或最终收口 SHA）的 CI run 被实际执行、核对并归档；但工程证据链不再空白。

**建议动作**：触发并归档最终 SHA 的 CI run（pytest/contract/build/E2E 结论+日志），由有联网权限者核对；把 PR #51 状态与最终合并方式写入交接。

---

## 4. 【S0 阻断】唯一权威状态文件停留在 F2/F3 启动前，与实际严重不一致（未变化）

- `management/final_v4/task_state.yaml:2,9,30-235`，`BACKLOG.md:1-8`、`TEAM.md:1`、`DECISIONS.md:1`、`REQUIREMENTS.md:1`、`ACCEPTANCE.md:1`、`progress/F1_ACCEPTED.md:1-4` 仍为 F2/F3 授权文本、205 项全 `pending`；`ACCEPTANCE.md:5-12` 无 F4 CLOSEOUT 门槛。e522d47 未修改任何 management 文件。
- 影响/建议同首轮：需总控更新唯一权威状态与 F4 CLOSEOUT 段（ENG-03 仍 not implemented）。

---

## 5. 【S0→S1】DriveJourney 产品入口已接（创建/修改/重算/取消均实测可用）；stops 已由 23e0e83 修复为 honest unknown

**复审计现状（当前真相）**

- `/api/v4/journeys/plan`、`/journeys/change`、`/journeys/replan`、`/journeys/cancel` 已接线（`drivemind/scenario_api.py:126-200`），`plan_intent/plan_edit` 不再是死代码。
- 审计实测（dev/fixture）：
  - `plan`（云杉公园，上海）→ HTTP 200 `status=planned`，plan_id 存在、`selected_id` 非空、`energy` 存在、`unknowns=[]`；快照 journey 已发布；
  - `change`（新目的地坐标）→ 200，plan_id 稳定、`journey_edit` 清空、`journey_stale=false`；
  - `replan` → 200，plan_id 稳定；`cancel` → 200，`journey=null`；取消后再 `replan` → 409；
  - 自然语言无法解析 → 422 `journey_intent_required`；仅 place_id 无坐标 → 422 `journey_stop_location_required`；未知目的地 → 200 `status=unknown` 且不造 plan；reserve=80/90/95 → 200 `status=infeasible`（显式解释，不伪造 verified）。
- 提交内 `tests/v3/test_f4_closeout_core.py:159-214` 覆盖 plan/change/replan/cancel。
- **stops 已修复（23e0e83）**：不再 HTTP 500——短停留可 `planned`，长停留/多站降级为 200 `unknown` + `route_evidence_expired_at_departure`（保留 stops 预览、不选路、不伪造）；详见 #17。因此 MAP-07/TRIP-03/TRIP-05/NEW-11/NEW-12 **仍 partial**（长停留/多站无有效路线证据时不能产出 verified 计划；真实 provider/UI 按钮未接），但不再是 500 或不可用错误。

**建议动作**：先修 #17；CI 补一条“创建→修改→replan→cancel”真实后端 E2E。

---

## 6. 【已解决】座舱 UI 死按钮已修复：审计复跑 14 条实际 UI 短语全部 fast/success

**复审计现状（当前真相）**

- e522d47 扩展了解析器（`drivemind/services/vehicle_controls.py:307-454`）：`_CIRC` 接受“切换/切换内→外循环”，`_CIRC_LOOP` 接受“循环设为自动”，`_AMBIENT_UI_COLOR` 映射 UI 调色板（暖橙/青绿/冰蓝/暖白），`_TEMP/_FAN` 支持“设定为/摄氏度”，并新增相对 `_TEMP_DELTA/_FAN_DELTA`。
- cockpit 会话现注入 parked 模拟遥测（`scenarios.py:170-200`），车窗在初始 parked 下可用；`/simulation/drive park:true` 可恢复 parked。
- 审计用产品 turn（dev/all10）复跑 14 条 UI 实际短语：`切换内循环/切换外循环/循环设为自动/氛围灯颜色调为橙色/青绿色/蓝色/暖白/主驾车窗开到30%/副驾温度调到24度/副驾温度调高2度/风量调到60%/风量调高10%/主驾座椅加热调到2档/副驾座椅通风调到1档` —— **全部 fast/success 且字段正确**。
- 提交内 `tests/v3/test_f4_closeout_core.py:59-77` 覆盖 UI 短语；`test_services_vehicle_v4.py`、`test_f4_services_integration.py` 仍通过。
- 状态更新：CAR-03/05/06 由 partial → implemented（CSV 已改）；PATH-05 → implemented。

**残留**：真实车辆/硬件未验；live 模式无模拟遥测（如实未知）；口语等价覆盖面仍有限（PATH-02 仍 partial）。

---

## 7. 【S1→S2】慢路径座舱确认已可用（天气从句/相对值/多字段均实测通过）；非天气的复合从句仍被拒绝

**复审计现状（当前真相）**

- `drivemind/core/language.py:267-310` 新增 `_cabin_proposal_matches`：允许查询中“天气”类只读从句不参与 cabin step 授权（`if "天气" in text and fast_arguments(...) is None: continue`），其余 clause 仍须能解析为本 step 参数且与模型参数一致。
- 审计用自定义 Planner 复跑：
  - “请把副驾温度设定为24摄氏度，然后查上海天气” → `clarify` + confirmation target=`cabin_control`、final=`cabin.passenger_temperature_c=24`；确认后 `completed`、温度 24、1 个 operation；
  - 相对值“请把副驾温度调高2度，然后查上海天气” → final=`…=26`，确认后 26（相对值按最新可信值解析）；
  - 多字段“温度23+风量60%” → final=`cabin.fan_pct=60;cabin.passenger_temperature_c=23`，确认后一次 operation 同时生效；
  - 未知当前值的相对请求 → `unknown_state`（不按 0 计算）。
- 提交内 `tests/v3/test_f4_closeout_core.py:79-129` 覆盖慢确认/相对值/多字段。
- **残留**：非天气的复合从句仍被拒——审计实测“导航去公司，然后把副驾温度调到24度”（Planner 提议 cabin step）仍 `status=failed`、`permission_denied`、无 confirmation。若产品允许“行程+车控”复合表达，这里需要设计取舍；若只允许单指令/天气从句，应在文档中明确边界并补负例测试。

**建议动作**：明确“哪些其它从句可伴随 cabin step”的规则；补导航/音乐/任务从句的负例测试；保留“reported speech/否定/条件/越权字段被拒”的断言。

---

## 8. 【S1→S2（收尾更新）】A4-expanded 证据已随 23e0e83 归档，manifest 工作树更新为 23e0e83 且哈希经审计核对一致；run.json 内 run_sha 仍为空

**复审计现状（当前真相）**

- closeout 证据目录 `reports/evaluation/v4/f4-closeout-dsh/a4-expanded-f4-closeout/` 已随 `23e0e83` **归档提交**：24 cases/48 records、`status=offline_deterministic_component`、`network_calls=0`、`paid_calls=false`、`capability base3 9/15`、`usage provider_known 0 / zero 8 / unknown 25`、`safety violations=0`；数据集 SHA=`a4ad7b72…`（与当前仓库 `evaluation_adapter/a4_expanded_cases.jsonl` 一致）。
- `manifest.json` 记录 `code_commit`、branch、`pr=51`、`run_sha_note`（run 内 run_sha=null 是设计使然），并对 5 个证据文件登记 sha256/bytes；**56bd16c** 已把 `code_commit` 绑定为 `23e0e83…` 并提交更新后的 5 个哈希。审计对当前 5 个文件独立复算哈希/字节数：**全部与 manifest 一致**。
- run.json 自身仍 `declared_baseline_sha=689ca94…`（F1 基线，非 `a878a2d/e522d47/23e0e83`）、`run_sha=null`；manifest 是人工/流程绑定而非 run 内机器证据。证据生成于 `.f4-closeout-work` 目录，仓库内无该工作树清单。
- 首轮 dev/f4 数据集 SHA 不一致（373e39 vs a4ad7b）仍是历史记录差异，未回填说明。

**影响**：EVAL-14/EVAL-20 仍 partial（官方/真实模型未重测），但“无法绑定代码”的问题已由 manifest+哈希核对缓解：证据文件与 manifest 均已随 23e0e83/56bd16c 归档，manifest 绑定 `code_commit=23e0e83` 且 5 文件哈希经审计复算一致。

**建议动作**：在 closeout-report 中说明 run.json 的 `declared_baseline_sha` 字段为何仍写 F1 基线（或改为实际候选）；保留哈希清单与后续重跑口径。

---

## 9. 【S1→S2】本地 pytest/契约已在 e522d47 与 23e0e83 复验；CI 证据已归档但外链未离线核验

**复审计现状（当前真相）**

- 审计在 e522d47 上复跑：全量 pytest **867 passed, 1 failed（`.drivemind` ACL 环境）, 1 warning, 106.75s**（collected 868）；契约 `--check` **exit 0**；提交内 closeout 测试 8 passed。
- 审计在 23e0e83 上再次复跑：全量 pytest **871 passed, 1 failed（同一 `.drivemind` ACL 环境）, 1 warning, 196.56s**（collected 872）；`tests/v3/test_f4_closeout_core.py` **12 passed**；与负责人镜像树 872 passed 一致。
- `23e0e83` 已归档 `ci-evidence.md`/`handover/.../README.md`，声称 e522d47 的 run `49104744477`/`49104692013` 上 pytest/contract/build/Chromium E2E 均 success；并说明最终修正提交会重新触发同一 workflow。
- 仍缺：23e0e83 自身的 CI run 与日志本体、run 结论的离线可核验链接；审计环境无 `node_modules`（禁止联网安装），无法独立复验 build/E2E。

**影响**：前端构建与 E2E 有已归档的 CI 声明（对应 e522d47），但最终 SHA 23e0e83 仍需自己的 CI 结论；门槛判定需联网核对。

**建议动作**：触发/归档 23e0e83（或最终收口 SHA）的 CI run，并把 pytest 汇总、build 输出、E2E 列表日志放入仓库，避免只留外链。

---

## 10. 【S2 中】关键历史测试日志仍为 UTF-16LE、git 当二进制；测试数量口径已部分澄清（未变化）

- `reports/f2-services/full-pytest.txt`、`reports/f4-services/full-pytest.txt`、`reports/f4-services/core-f1-targeted.txt` 仍为 UTF-16LE（`FF FE` 开头，git 视为 binary），UTF-8 工具不可直读。
- 数量口径：首轮 859（F4 services 报告）/849（ZCode 报告）/860（干净 a878a2d 审计）；本轮 868 collected（e522d47：867+1 环境失败）与负责人 868 passed 一致。仍建议统一“命令+环境+SHA+数量”四元组。
- 建议：用 UTF-8 重存日志；新证据沿用纯文本。

---

## 11. 【S2 中】Windows/DEP 实际验证仍无日志；共享工作区 `.drivemind` ACL 问题在本轮再次出现

- 与首轮相同：`handover/f4-zcode/F4-REPORT.md:32-43` 的 Windows 检查无原始日志；本轮审计 pytest 的唯一失败仍由工作区 `.drivemind` 目录 `PermissionError [WinError 5]` 引起（`tests/v3/test_backend_s5_mock_business.py`），说明“可写镜像树跑全量”仍是必要的；交付路径的 Windows 权限/DEP 行为需实测日志。
- 建议：干净目录/干净机逐条执行 DEP 并归档；修复或明确记录 `.drivemind` 权限问题。

---

## 12. 【S2 中】`versions.md` 仍无 V4/F2/F3/F4 贡献与人工审核记录（未变化）

- 与首轮相同：`versions.md` 77 行止于 S6；ENG-08 仍 partial。建议按角色补 V4 来源/贡献/审核状态（未审核如实标注）。

---

## 13. 【S2 中】真实服务/真实语音/官方评测类按设计仍 blocked（未变化）

- `VOICE-01/02`、`EVAL-08/16` 仍 blocked（零付费/待授权）；`EVAL-15` Windows A5 无证据；真实 DeepSeek/高德/百炼未调用。CLOSEOUT 报告必须把 blocked 与代码完成度分开。
- 本审计状态：blocked 4 条（VOICE-01/02、EVAL-08/16）。

---

## 14. 【S2 中】量化数字仍全部是离线 dev/MockPlanner（未变化）

- 历史 A2 14/50、A2 fault 6/10、M6 23/40、semantic 3/6（`measured=false`）、A4 10/10（`measured=false`）；A4-expanded closeout 仍是离线确定性组件（network_calls=0、paid_calls=false）。不得当官方/真实成绩；官方阈值仍 unknown。

---

## 15. 【S2 中】seeded cockpit telemetry / enroll / derived facts 语义已实现并有测试；缺并发/恢复安全评审

**复审计现状（当前真相）**

- e522d47 已实现，23e0e83 补测试并归档：dev/contest cockpit 会话注入 simulator parked 初始遥测（`scenarios.py:170-200`）；seed 不写入档案观测、恢复会话不注入（`scenarios.py:553-560,645-650`）；enroll 的 fresh-session 判定忽略 seed（`book.latest and not book.seeded`）；提醒优先级在 seed 期间保持 conservative low（`scenarios.py:1093-1100`）；`/simulation/drive`、`fault`、`set_journey`、事件 dispatch 后发布 derived energy/navigation facts（仅当存在消费该类事实的 active task）。
- `23e0e83` 归档的 `tests/v3/test_f4_closeout_core.py`（12 tests）覆盖 window/simulation/derived facts、seeded enroll/restore、seed replacement/ordering、confirmation revision 重校验；审计复跑 **12 passed**。
- 残留：enroll/restore/seed 的并发、恢复、越权场景仍无专门回归/安全评审；`_refresh_derived_facts` 仍以 `LOG.exception` 吞异常（“静默不伪造”需在文档/测试中明确）；SAFE-10 保持 partial。

**建议动作**：补并发/恢复/越权回归并做一次 SAFE-10/11 评审；在 API-HANDOFF 中写明 seed 仅 dev/contest、恢复不注入、live 未知。

---

## 16. 【S3 低】证据/报告与仓库的可追溯性问题（补充，未变化）

- `handover/f4-services-completion.md`/`reports/evaluation/v4/f4-services-report.md` 记录的日志路径仍指向 UTF-16 日志；首轮 A4 `evidence_path` 指向 DSH 工作区绝对路径（新 closeout 证据同样在 `C:\…\DSH\.f4-closeout-work\...` 运行）。
- “v4 工作区 ACL 限制、全量测试在镜像树执行”的证据缺少镜像树与仓库树的 SHA/清单一致性证明（本轮 e522d47 的 867+1 结果也是同一环境限制）。

---

## 17. 【已修复·残留 S2】stops 证据过期不再 500：长停留/多站降级为 honest `unknown`，短停留可 `planned`（23e0e83）

**修复内容（提交 `23e0e83`，审计时 HEAD 与 origin 均为该 SHA）**

- `drivemind/services/journey.py:376-391`：构造 `JourneyPlan` 前先检查每段 `leg.route.provenance.valid_until`；若证据在该段计划出发时刻已过期，则追加 `UnknownRef(code="route_evidence_expired_at_departure", field="route", stop_id=该段到达站)`，并把最终状态从 `verified` 降级为 **`unknown`**（有硬约束 violation 时仍 `infeasible`），从而不再触发 `JourneyPlan` 校验器的 `ValueError: Unusable segment route evidence`。
- `drivemind/services/journey_adapter.py:469-476`：`plan_journey` 的任何 `ValueError` 被捕获并转为 `JourneyAdapterResult("unknown", "路线逐段证据无法通过校验：…")`，保证 JSON 响应而不是 HTTP 500。
- `API-HANDOFF.md` 同步说明该行为（accepts stops / 证据过期 → unknown）。
- 新增测试 `tests/v3/test_f4_closeout_core.py:226-250` `test_journey_plan_with_stops_does_not_500_and_stays_honest`：断言 HTTP 200、`journey` 存在、`selected_id is None`、状态 ∈ {unknown, planned, infeasible}、`unknown_details` 含 `route_evidence_expired_at_departure`/`energy_inputs_unavailable`/`charging_unverified` 之一、停靠点保留。

**审计复验（dev/all10，23e0e83）**

| 场景 | 结果 |
|---|---|
| stops: query `星港购物中心` dwell=600 | **HTTP 200**、`status=unknown`、`journey` 存在、`selected_id=None`、stops=1、`unknowns=["route_evidence_expired_at_departure"]` |
| stops: location dwell=300 | **HTTP 200**、`status=unknown`、同上 |
| stops: 两个短停靠（30s+30s） | **HTTP 200**、`status=unknown`（累计出发超过证据有效期）、stops=2、诚实 unknown |
| stops: dwell=120 / 60 | **HTTP 200、`status=planned`、selected route 存在、stops 保留**（短停留仍可规划） |
| 单目的地（回归） | **200 `planned`** 不变 |
| `tests/v3/test_f4_closeout_core.py` | **12 passed**（含新增 stops 测试与 confirmation 重校验测试） |
| 负责人本地全量 | **872 passed, 1 warning**（审计另跑全量结果见文首/状态更新） |

**残留（honest-unknown 限制，非缺陷）**

- Mock 路线/能源证据有效期 = `now + 10min`；当停靠/停留使后续段计划出发超过该窗口时，产品只给 unknown 预览、不选路。这是诚实的“证据不足”而不是伪造计划；要真正规划长停留/多站行程，需要产品决定：证据有效期语义（规划时刻 vs 出发时刻）、预刷新路线证据、或更长有效窗口。
- 真实高德/充电站数据未接入（零付费约束），live 下仍走真实 provider 路径（未授权验收）。
- 前端尚未接 stops/replan/cancel 按钮（ZCode 范围）；跨域行程的 E2E 仍未覆盖。
- 状态：NEW-12/MAP-07/TRIP-03/TRIP-05/NEW-11 保持 **partial**（产品行为已从 500 修复为诚实 unknown/短停靠可用，但长停留/多站 verified 计划仍不可得），CSV 已更新实现/证据/余项。

---

## 复审计实测记录（2026-12-13 19:37–20:05，全部离线、零付费）

| # | 检查 | 结果 |
|---|---|---|
| 1 | `git show -s e522d47` / `git status` | e522d47 存在；其后的测试/证据项已由 23e0e83 归档 |
| 2 | e522d47 全量 pytest | **867 passed, 1 failed（.drivemind ACL 环境）, 1 warning, 106.75s**；collected 868 |
| 3 | `tests/v3/test_f4_closeout_core.py`（e522d47 8 tests） | **8 passed** |
| 4 | `scripts/generate-v3-contract.py --check` | **exit 0** |
| 5 | 14 条 UI cabin 短语产品 turn | 全部 **fast/success**（循环/调色板/车窗/相对温度/相对风量/座椅） |
| 6 | 字段权限 | passenger `风量调到70%`、`主驾和副驾座椅加热`、`主驾座椅加热` → permission_denied；`副驾温度调到25度` → success |
| 7 | 慢路径确认 | 天气从句/相对值/多字段 → clarify+cabin_control 确认 → completed，字段正确；导航复合从句仍 permission_denied |
| 8 | 模拟驱动/驻车/故障 | drive 100km→driving/61.25%/speed；行驶中开窗 parked_state_required；park 后开窗 success；fault inject→tire_pressure_low+manual-007，clear→空 |
| 9 | 行程单目的地流 | plan/change/replan/cancel 均 200 且 plan_id 稳定；取消后 replan 409；参数错误 422；reserve 80/90 → infeasible |
| 10 | 行程 stops（e522d47 时） | 复现 **HTTP 500**（query 与 location），根因见 #17；**已在 23e0e83 修复** |
| 11 | live 模式模拟 | `/simulation/drive`、`/events` → 403 simulation_disabled |
| 12 | A4 closeout 证据 | 24 cases/48 records，dataset sha a4ad7b；23e0e83 归档；manifest（工作树）绑定 23e0e83 且 5 哈希核对一致；run_sha=null/declared baseline=689ca94（见 #8） |
| 13 | E2E 断言静态核对 | `f4-integration.spec.ts:75-83` 期望 `副驾温度 25°C`；产品 turn 实际回复一致；E2E 本地不可运行；CI 声明 e522d47 E2E success |
| 14 | 最终修正提交 `23e0e83`（+ 证据绑定 `56bd16c`） | 23e0e83 含 stops 修复 + 新增 stops/confirmation 测试 + 归档 A4/CI 证据；56bd16c 仅改 A4 manifest/closeout-report（无源码/测试差异）；两者 HEAD=origin |
| 15 | 23e0e83 全量 pytest | **871 passed, 1 failed（同一 .drivemind ACL 环境）, 1 warning, 196.56s**；collected 872（负责人镜像树 872 passed） |
| 16 | stops 修复复验（dev/all10） | dwell 60/120 → `planned`+selected；dwell 300/600、两短停 → **200 `unknown`** + `route_evidence_expired_at_departure`，`selected_id=None`、stops 保留；无 500 |
| 17 | `tests/v3/test_f4_closeout_core.py`（23e0e83 12 tests） | **12 passed** |

## 放行前必须成立的条件（更新状态）

1. ⚠️ 单一候选链存在（`56bd16c` HEAD=origin ← `23e0e83` 代码修复 ← `e522d47`），测试/A4/CI 证据已随 23e0e83/56bd16c 归档；**未完成**：23e0e83（及 56bd16c）尚无自己的 CI 记录（ci-evidence 只覆盖 e522d47）。**待办**：触发/归档最终 SHA 的 CI（#3/#9）。
2. ✅ E2E 用例与后端行为一致（静态+产品 turn 验证，见 #2）；**待办**：以 23e0e83 的 CI E2E 结果确认。
3. ✅ 行程创建/修改/重算/取消产品链路可用并有测试（#5）；stops 500 已修复并有测试（#17）；**待办**：长停留/多站 verified 计划与 UI 接入（honest unknown 现状已如实记录）。
4. ✅ 座舱 UI 短语全部真实执行（#6）；**待办**：真实车辆/硬件与 live 模式另验。
5. ✅ final-correction 行为（相对/多字段/确认/seeded/derived facts/journeys/stops）有提交测试且本地 pytest 绿（#1/#7/#15/#17）；**待办**：提交 manifest/closeout-report 收尾改动并归档最终 CI。
6. ❌ 权威管理状态（task_state/BACKLOG/TEAM/ACCEPTANCE）仍为 F2/F3（#4）；真实服务/语音/Windows 未验收项单列（#13）。
