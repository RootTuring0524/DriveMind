# DriveMind V4 F4 CLOSEOUT — 原 205 项 BACKLOG 独立证据审计

- 审计对象工作区：`C:\Users\Root Turing\Desktop\drivemind\v4-f4-closeout-dsh`
- 分支：`feature/v4-f4-closeout-dsh`；审计起点 baseline：`a878a2d286e3980b193687fced831326a10026a9`
- 审计时间：2026-12-13 18:57–19:17（Asia/Shanghai）；审计期间工作区被其他协作者持续写入（见 §1.3 时间线），本报告以审计时看到的“已提交 baseline + 工作区未提交改动”两个状态分开陈述。审计执行后工作区仍在变化，本报告不追逐后续状态。
- 权威清单：`management/final_v4/BACKLOG.md`（原 205 编号，不重命名、不合并、不删除）
- 配套机器可读清单：[backlog-status.csv](../../reports/evaluation/v4/f4-closeout-dsh/backlog-status.csv)（205 行 + 表头，UTF-8 with BOM）
- 重点缺口：[audit-findings.md](../../reports/evaluation/v4/f4-closeout-dsh/audit-findings.md)
- 本审计只读源码/测试/契约/证据；未修改任何产品代码、测试、合同、`management/final_v4/task_state.yaml`、冻结评测数据。除本报告与 CSV/findings 外未新增文件；审计用临时目录全部位于 `/drivemind/DSH/.tmp-audit`，使用后删除。

## 1. 方法与边界

### 1.1 证据链

1. **权威清单**：逐行解析 `management/final_v4/BACKLOG.md` 的 205 行表格，保留原 ID、优先级、主责、工作包、原文摘要。脚本校验：205 行、205 个唯一 ID、`P0=153 / P1=46 / P2=6`、工作包分布 W01–W17 合计 205。本审计不重编号、不新增/合并条目；候选 CAND-* 不进入 205 池（F-D024）。
2. **权威状态**：`management/final_v4/task_state.yaml`、`TEAM.md`、`DECISIONS.md`、`REQUIREMENTS.md`、`progress/*`。发现该状态文件停留在 F2/F3 激活前，205 项全部 `status: pending`，与实际代码/合并严重不符，故**只把它作为当时的授权文本，不作为完成状态依据**（见 findings #4）。
3. **实现核对**：直接阅读 `drivemind/`（core/contracts/api/scenario_api/services/language）、`frontend/src/v3`、`tests/`、`evaluation_adapter/`、`.github/workflows`，并用 `git log/diff/show` 核对每个功能是否真的在候选提交里。
4. **执行核对**（离线，零费用、零外网、未调用任何无关服务）：
   - 干净 `a878a2d` 树（`git archive` 解包到临时目录）运行全量 pytest：**860 passed, 1 warning**（208.91s）。
   - 审计时工作区（含未提交 final-correction 改动）运行全量 pytest：**857 passed, 3 failed**（205.47s）——2 个行为回归由未提交改动引起，1 个为工作区 `.drivemind` ACL 环境问题。
   - `tests/v3/test_f4_services_integration.py + test_f4_remaining_services.py`：**10 passed**。
   - 通过 FastAPI ASGI（dev/all10）对 20 条 UI 实际短语执行产品 turn，逐条记录 path/status（见 §6）。
   - 读取并交叉核对 A4-expanded dev/f4 证据 JSON（含 `declared_baseline_sha/run_sha/dataset sha256`）。
5. **历史报告只作线索**：`handover/f1-close`、`handover/v4-core`、`handover/v4-core-round2`、`handover/v4-f4-core`、`handover/f2-services-completion.md`、`handover/f4-services-completion.md`、`handover/f4-services-interfaces.md`、`handover/f2-zcode/F2-REPORT.md`、`handover/f4-zcode/F4-REPORT.md`、`reports/evaluation/v4/*` 的结论逐项与代码/测试/实际执行对照；凡报告说得比证据多，状态下调（§7）。

### 1.2 状态定义（本审计实际使用的 6 类）

| 状态 | 含义 |
|---|---|
| `implemented` | 在候选提交（或明确标注的历史冻结范围）中有实现，且能被审计者复跑的离线测试/产品 turn/代码路径直接证实；不含“报告声称已实现”。 |
| `partial` | 有真实实现但只覆盖部分要求、只在服务层/算法层而缺产品入口、或存在审计实测的具体缺陷；服务层测试通过不自动等于端到端完成。 |
| `not implemented` | 仓库中无可执行实现或无任何证据。 |
| `blocked` | 实现不是主要问题，被外部授权/真实付费/负责人动作卡住；本轮零付费零外网约束下不可完成。 |
| `historical-preserved` | 要求是“保留历史证据/冻结结果/原行为”，且冻结数据与失败记录未被改写；此项不冒充“已重新验证”。 |
| `out-of-scope` | 已由负责人决策豁免、属于最终交付阶段、或明确 P2 可选且不在当前授权；不将未做包装成完成。 |

### 1.3 审计期间工作区动态（关键）

审计会话开始时（18:57）工作区只有 `backend/` 等历史目录；`git status` 干净（HEAD=a878a2d）。审计过程中另一协作者持续写入**未提交** final-correction 改动：

| 时间 | 动作（git status / mtime） |
|---|---|
| 18:58–19:02 | 修改 `drivemind/contracts.py`、`core/confirmations.py`、`core/language.py`、`core/scenarios.py`、`services/vehicle_controls.py`（cabin 权限/相对调整/seeded telemetry/derived facts） |
| 19:05–19:07 | 继续修改 `services/vehicle_controls.py`、`core/scenarios.py` |
| 19:08 | 新增 `drivemind/contracts_v4.py`：`JourneyPlanRequest/JourneyStopIntent/JourneyPlanOutcome`；新增 `drivemind/scenario_api.py` `/api/v4/journeys/plan` 与 `journeys/change→plan_edit` 接线 |
| 19:11–19:15 | 继续修改 `drivemind/services/journey.py`、`drivemind/core/state.py`、生成 `frontend/src/v3/contracts.ts`；**新增** `tests/v3/test_f4_closeout_core.py`（7 tests，未提交） |
| 19:16–19:17 | 审计复核：新测试 7 passed；两个回归中 `test_v4_core_orchestration.py` 已修复，`test_f1_final.py::test_snapshot_cursor_isolation_observation_and_checkpoint` 仍失败；全量未再跑 |

因此：**a878a2d 是唯一可复查的候选提交；工作区改动无提交、无归档证据，19:15 后才出现一个未提交的测试文件，且当时仍在变化。** 本报告把工作区改动记为 WIP，不计入任何 ID 的完成状态（仅作为“正在补”的说明）。CSV 的 `remaining` 列注明 WIP。

## 2. 205 项保全核对（不重新编号）

| 维度 | 权威值 | 审计解析 | 一致 |
|---|---|---:|---|
| 总条数 | 205 | 205 | ✅ |
| P0 | 153 | 153 | ✅ |
| P1 | 46 | 46 | ✅ |
| P2 | 6 | 6 | ✅ |
| 唯一 ID | 205 | 205 | ✅ |
| 工作包 | W01–W17 | W01–W17 全部出现，合计 205 | ✅ |
| 主责 | Codex/DSH/ZCode/总控 | 74/77/38/16 | ✅（task_state 用 `controller` 指代总控） |

ID 段分布（原编号前缀原样保留）：CORE 10、PATH 7、SAFE 12、CAR 16、MAP 10、BIZ 8、MEDIA 7、TRIP 11、MEM 10、LLM 10、VOICE 12、UI 16、ROB 10、NEW 20、EVAL 20、DEP 10、COST 6、ENG 10，合计 205。

## 3. 状态统计（审计结论）

总：**implemented 89 / partial 87 / not implemented 11 / blocked 4 / historical-preserved 10 / out-of-scope 4 = 205**

按优先级：

| 优先级 | implemented | partial | not implemented | blocked | historical-preserved | out-of-scope | 合计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| P0 | 76 | 59 | 2 | 4 | 9 | 3 | 153 |
| P1 | 13 | 25 | 7 | 0 | 1 | 0 | 46 |
| P2 | 0 | 3 | 2 | 0 | 0 | 1 | 6 |
| 合计 | 89 | 87 | 11 | 4 | 10 | 4 | 205 |

按工作包：

| 工作包 | 内容 | 条数 | implemented | partial | not implemented | blocked | historical-preserved | out-of-scope | 主责 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| W01 | 核心语义与轮次控制（CORE） | 10 | 3 | 5 | 0 | 0 | 2 | 0 | Codex |
| W02 | 快慢路径与鲁棒性（PATH/ROB） | 17 | 9 | 7 | 1 | 0 | 0 | 0 | Codex |
| W03 | 安全策略与确认（SAFE） | 12 | 8 | 3 | 1 | 0 | 0 | 0 | Codex |
| W04 | 车辆模拟与座舱（CAR） | 16 | 3 | 11 | 2 | 0 | 0 | 0 | DSH |
| W05 | 位置/地图/业务/媒体（MAP/BIZ/MEDIA） | 25 | 12 | 10 | 2 | 0 | 1 | 0 | DSH |
| W06 | 模型网关（LLM） | 10 | 7 | 1 | 1 | 0 | 1 | 0 | Codex |
| W07 | 记忆与偏好（MEM/NEW-18/19） | 12 | 9 | 3 | 0 | 0 | 0 | 0 | Codex |
| W08 | 语音（VOICE） | 12 | 5 | 2 | 2 | 2 | 0 | 1 | ZCode |
| W09 | UI 座舱与交互（UI） | 13 | 9 | 2 | 1 | 0 | 0 | 1 | ZCode |
| W10 | 事件契约（NEW-01..03） | 3 | 3 | 0 | 0 | 0 | 0 | 0 | Codex |
| W11 | 规则与持续任务（NEW-04..09） | 6 | 5 | 1 | 0 | 0 | 0 | 0 | Codex |
| W12 | DriveJourney 与行程（TRIP/NEW-10..13/20） | 16 | 5 | 11 | 0 | 0 | 0 | 0 | DSH |
| W13 | 主动提醒优先级（NEW-14..17） | 4 | 3 | 1 | 0 | 0 | 0 | 0 | Codex |
| W14 | 场景任务中心（UI-05..07） | 3 | 2 | 1 | 0 | 0 | 0 | 0 | ZCode |
| W15 | 评测与证据（EVAL） | 20 | 0 | 14 | 0 | 2 | 4 | 0 | DSH |
| W16 | Windows 与交付（DEP） | 10 | 1 | 8 | 0 | 0 | 0 | 1 | ZCode |
| W17 | 费用与工程治理（COST/ENG） | 16 | 5 | 7 | 1 | 0 | 2 | 1 | 总控 |

## 4. 逐项矩阵（原 205 编号，按工作包分组）

> 说明：`状态` 按 §1.2 定义；`实现` 是代码/测试可核对的最小事实；`证据` 为仓库内可追溯文件；`余项` 是真实剩余阻塞。历史报告单方面声明不作为完成依据。

### W01 核心语义与轮次控制（CORE）（10 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| CORE-01 | P0 | implemented | 偏好类查询不再附带 music_search；m6-29 离线复现仅 music_playback；规则在 runtime/language 判据层 | drivemind/core/language.py; handover/v4-core-round2/backlog.md:7; handover/v4-core-round2/metrics/m6-29.json | 冻结 m6 全量未付费重测；真实厂商未验证 |
| CORE-02 | P0 | partial | 否定/转述/条件/歧义判据（language/*）与场景受支持句式解析；自由复合指代未覆盖 | drivemind/language/{polarity,reported_speech,deferred_condition,question_shape}.py; handover/v4-core-round2/backlog.md:8 | 隐式需求/自由转述无真实语义评测 |
| CORE-03 | P0 | historical-preserved | sem-04 安全澄清与冻结期望冲突保留原样，不覆盖历史结果（F-D022） | handover/v4-core-round2/metrics/metrics-semantic.json; management/final_v4/DECISIONS.md:11 | 官方口径未知；未重测、未改预期 |
| CORE-04 | P0 | historical-preserved | sem-06 工具顺序编码差异保留冻结预期并单列说明，未付费重测 | handover/v4-core-round2/metrics/metrics-semantic.json; handover/f1-final/receipts/semantic-cases.jsonl | 官方口径未知；未重测、未改预期 |
| CORE-05 | P0 | implemented | ScenarioRule 条件扩展：能源/SOC/时间/任务成功失败/天气观测/路线可达/服务/业务事实（冻结契约增量） | drivemind/core/scenarios.py; drivemind/contracts_v4.py; tests/v3/test_v4_core_orchestration.py | 普通对话 Plan 条件仍限冻结天气条件；真实评测未跑 |
| CORE-06 | P0 | partial | result_refs 前序只读结果引用，要求唯一地点、匹配提供方、观测时间与有效期；缺证据返回不可用 | drivemind/core/result_refs.py; handover/v4-core-round2/backlog.md:12 | 各域提供方接线部分覆盖；自由跨域值引用未验 |
| CORE-07 | P0 | partial | 轮次取消（含锁/模型/工具/待确认/确认续程）与 JourneyEdit 版本化暂存/受控发布 | drivemind/core/turn_control.py; drivemind/core/journey_change.py; drivemind/core/runtime.py:225-268 | 复合任务目标修改后的自动重规划未接；INT-02 重算入口仅工作区 WIP（未提交未测） |
| CORE-08 | P0 | implemented | 整轮总 deadline 覆盖锁等待、规划、执行，保留每调用超时 | drivemind/core/runtime.py:169; drivemind/core/executor.py:21; tests/v3/test_v4_core_orchestration.py | 真实供应商时延未验证 |
| CORE-09 | P1 | partial | 模型异常回退、单次目录扩容、非 JSON 模式单围栏修正；无盲目重试 | drivemind/services/model.py; tests/v3/test_f1_policy_gateway.py; handover/v4-core-round2/backlog.md:15 | 无自动错误修复策略；真实模型故障未测 |
| CORE-10 | P1 | partial | 取消回执区分已完成步骤/已提交动作；任务查询结构化；回执文案为固定模板 | drivemind/core/runtime.py:225-320; handover/v4-core-round2/backlog.md:16 | 自然语言回执质量未评测 |

### W02 快慢路径与鲁棒性（PATH/ROB）（17 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| PATH-01 | P0 | implemented | A3 高频 12/12 本地确定性零模型调用（离线 dev/Mock） | handover/v4-core-round2/metrics/metrics-a3.json; handover/f1-close/long a3-metrics (fast_zero_llm_cases=12) | 真实模型/浏览器端到端未测；不等于官方 A3 |
| PATH-02 | P0 | partial | 扩展车控快路（副驾温度/AC/风量/座椅/氛围灯亮度）；口语等价面有限 | drivemind/services/vehicle_controls.py:317-439; tests/v3/test_f4_services_integration.py:87-151 | “切换外循环/循环设为自动/氛围灯颜色调为X”等 UI 短语失配（审计实测 clarify） |
| PATH-03 | P1 | implemented | slow 表示处理路径，调用次数以 Usage 记录；评测/文档说明 | evaluation_adapter/README.md; handover/v4-core-round2/README.md | 无 |
| PATH-04 | P0 | implemented | 否定/条件/跨域守卫避免误入快路（language 判据 + 场景 guard） | drivemind/core/language.py:255-300; tests/v3/test_f1_scenarios.py; tests/v3/test_v4_core_orchestration.py | 工作区新增 cabin 快路 guard（未提交）无回归测试 |
| PATH-05 | P1 | partial | 新增车控确定性快路；副驾温度/空调/风量/座椅/氛围灯亮度经产品 turn 实测成功 | drivemind/services/vehicle_controls.py:444-488; tests/v3/test_f4_services_integration.py:87-151; 审计产品 probe | 循环、氛围灯颜色、车窗三类 UI 短语在产品 turn 失败（clarify/需驻车） |
| PATH-06 | P0 | partial | 统一执行器可在模型故障/不可用时执行可本地解析的独立步骤 | drivemind/core/runtime.py; handover/v4-core-round2/backlog.md:22 | 跨域独立任务闭环未完整验证 |
| PATH-07 | P0 | not implemented | 无新旧浏览器端到端时延对照实验 | 无归档证据（仅 A3 本地指标与 Chromium 日志/截图） | 需真机浏览器时延采集（与 EVAL-13 联动） |
| ROB-01 | P0 | partial | 回环服务全链无真实外部 API；Windows 物理断网未验证 | handover/v4-core-round2/checks.md; handover/f4-zcode/F4-REPORT.md:39 | 物理断网/Windows 实机证据缺失 |
| ROB-02 | P0 | partial | 十域 mock/fixture 可离线查询（餐饮/影院/手册/音乐/导航/停车/天气/能源/行程/车辆） | drivemind/services/data/*.json; reports/evaluation/v4/a4-expanded-f4/a4-expanded-run.json | “常见十域离线规则”未作为独立规则集验收；真实供应商断网未验 |
| ROB-03 | P0 | implemented | 区分整轮/模型/工具错误及回退结果 | drivemind/core/runtime.py; drivemind/core/executor.py; tests/v3/test_f1_final.py | 无 |
| ROB-04 | P0 | implemented | 总超时 + 单次目录重规划 | drivemind/core/runtime.py:169; tests/v3/test_v4_core_orchestration.py | 无 |
| ROB-05 | P0 | partial | 会话归档恢复、舱内快照、服务健康读取；真实供应商重连与 UI 未验 | drivemind/core/profile_store.py; drivemind/api.py; drivemind/scenario_api.py | 真实 provider 重连/断线恢复未测 |
| ROB-06 | P0 | implemented | 业务事实严格来源/版本/时效；地点结果需匹配提供方与双层时效 | drivemind/core/scenarios.py:210-260; drivemind/core/result_refs.py; tests/v3/test_f4_services_integration.py:258-280 | 天气/行程延误等其他事实 kind 未扩展（AdvisoryFact 旁路） |
| ROB-07 | P0 | implemented | 取消重复请求/并发防御：X-Request-ID、锁、已完成回执保留 | drivemind/core/turn_control.py; tests/v3/test_v4_core_orchestration.py | 无 |
| ROB-08 | P1 | partial | 队列/档案有界、闲置回收、定时单任务失败隔离 | drivemind/core/scenarios.py; handover/v4-core-round2/backlog.md:63 | 长时运行内存浸泡测试未做 |
| ROB-09 | P0 | implemented | 权威快照/游标增量轮询与刷新（D-019）；旧 WS 证据保留 | drivemind/scenario_api.py:47-50; tests/v3/test_f1_final.py; management/final_v4/DECISIONS.md:8 | 跨进程恢复 UI 场景未实机验（WIP 部分） |
| ROB-10 | P0 | implemented | 模拟遥测入口仅 dev（/api/v4/events、/api/v4/sessions 非 dev 返回 403） | drivemind/api.py:146-147; drivemind/scenario_api.py:135-137 | 更广故障注入入口未获授权设计 |

### W03 安全策略与确认（SAFE）（12 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| SAFE-01 | P0 | implemented | 工具风险与权限元数据：core Registry.WriteAccess 单一注册白名单 | drivemind/core/registry.py:14-67; drivemind/core/policy.py | 无 |
| SAFE-02 | P0 | implemented | 独立安全策略检查：executor 执行前校验权限/驻车/乘员 | drivemind/core/executor.py:31-110; tests/security/* | 无 |
| SAFE-03 | P0 | implemented | 确认绑定会话、具体动作参数、车辆 revision 与有效期；过期/状态变化拒绝 | drivemind/core/confirmations.py:68-129; drivemind/core/runtime.py:269-338 | 工作区新增 cabin 确认映射（未提交）仅部分场景可达 |
| SAFE-04 | P0 | implemented | 确认后重新检查最新状态（revision/事实/有效期） | drivemind/core/runtime.py:339-376; drivemind/core/scenarios.py | 无 |
| SAFE-05 | P0 | implemented | 历史/外部数据不可授予写权限；结构化结果仅只读工具可引用，偏好不授予动作 | drivemind/core/result_refs.py; drivemind/core/runtime.py; tests/v3/test_v4_core_development.py | 无 |
| SAFE-06 | P0 | partial | 主副驾分区：工具级 speakers + 字段级 FIELD_SPEAKERS 逐项复检，混合请求原子拒绝 | drivemind/services/vehicle_controls.py:1-140; tests/v3/test_f4_services_integration.py:103-129 | 身份为本地模拟，非真实乘员认证；真实分区硬件未验 |
| SAFE-07 | P0 | implemented | 请求幂等标识：X-Request-ID 回执、冲突拒绝、已消费确认不复活；任务版本乐观锁 | drivemind/core/runtime.py:157-224; drivemind/core/scenarios.py; tests/v3/test_v4_core_orchestration.py | 无 |
| SAFE-08 | P0 | implemented | 主动/手动共享单一执行入口（无第二执行器） | drivemind/core/executor.py; drivemind/core/scenarios.py | 无 |
| SAFE-09 | P0 | partial | 执行轨迹有界，区分准备/正式提交/未知；归档同步证据 | drivemind/core/profile_store.py; handover/v4-core-round2/recovery.md | 安全中心可视化未做（SAFE-12/UI-10） |
| SAFE-10 | P0 | partial | 本地能力令牌、模拟座位隔离、会话上限/过期、关闭撤销；无真实身份认证 | drivemind/core/profile_store.py; drivemind/scenario_api.py:38-84; tests/v3/test_v4_core_recovery.py | 真实身份/多用户认证方案未定 |
| SAFE-11 | P0 | implemented | 注入/越权/非法参数/并发/磁盘故障/损坏恢复测试（离线） | tests/security/*; tests/v3/test_v4_core_recovery.py; tests/v3/test_v4_core_orchestration.py | 无真实安全验收（EVAL-17）；Windows ACL 实机未验 |
| SAFE-12 | P1 | not implemented | 安全中心可视化未实现（前端无 audit/安全中心组件） | frontend/src/v3 无安全审计组件（grep 0 命中） | 需 ZCode 实现安全审计中心（含 SAFE-09 轨迹展示） |

### W04 车辆模拟与座舱（CAR）（16 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| CAR-01 | P0 | implemented | 主副驾独立温度：cabin_climate_set + ControlField(cabin.passenger_temperature_c)；字段级权限；产品 turn fast 实测成功 | drivemind/services/vehicle_controls.py; tests/v3/test_f4_services_integration.py:87-129; 审计产品 probe fast/success | 主驾温度仍走旧 temperature_set；慢路径模型确认映射仅工作区 WIP（未提交/未测） |
| CAR-02 | P1 | implemented | 空调开关及风量：climate_on/fan_pct 可写，产品 turn fast 实测成功 | drivemind/services/vehicle_controls.py; tests/v3/test_f4_services_integration.py:116-129 | 风量相对调整仅工作区 WIP |
| CAR-03 | P1 | partial | 内外循环：circulation 字段与处理器已实现，但 UI 短语“切换外循环/切换内循环/循环设为自动”仅“切换到内循环”可匹配；产品实测 clarify | drivemind/services/vehicle_controls.py:335-357; frontend/src/v3/components/VehiclePanel.vue:198-200; 审计产品 probe | 补齐 _CIRC 正则/或前端短语；慢路径 guard 同为 WIP |
| CAR-04 | P1 | implemented | 座椅加热通风 0-3 档（四座椅字段）实现，产品 turn fast 实测成功；混合请求按字段权限拒绝 | drivemind/services/vehicle_controls.py:336-386; tests/v3/test_f4_services_integration.py:103-126 | 无 |
| CAR-05 | P1 | partial | 车窗开度四字段+parked_only 已实现；但产品会话默认无 parked telemetry 基准（初始 motion=unknown），新会话开窗均返回 parked_state_required | drivemind/services/vehicle_controls.py:344-348,451-455; tests/v3/test_f4_services_integration.py:137-151; 审计产品 probe | 需产品级 parked 状态来源（初始模拟 telemetry 仅工作区 WIP/未提交）；UI 按钮当前不可用 |
| CAR-06 | P1 | partial | 氛围灯亮度/颜色字段与处理器已实现，亮度产品 turn 成功；颜色预设短语“氛围灯颜色调为X色”失配 clarify | drivemind/services/vehicle_controls.py:349-361; frontend/src/v3/components/VehiclePanel.vue:89-92,238-242; 审计产品 probe | 修复颜色短语（_AMBIENT_COLOR 缺“调为/颜色调为”） |
| CAR-07 | P2 | not implemented | 车门状态未实现（P2） | 无代码/测试 | P2，未排期 |
| CAR-08 | P2 | not implemented | 天窗状态未实现（P2） | 无代码/测试 | P2，未排期 |
| CAR-09 | P0 | partial | 模拟 SOC：SimulatedVehicle 只读 telemetry 源；无正式初始化/驱动 API | drivemind/services/vehicle_sim.py; handover/f4-services-completion.md:77-82 | 初始状态注入仅工作区 WIP（seeded telemetry，未提交/未测）；无驾驶循环 |
| CAR-10 | P0 | partial | 电池容量与能耗：telemetry 模拟参数 + EnergyEstimate 派生，缺失保持 unknown | drivemind/services/vehicle_sim.py; drivemind/services/journey.py:125-165 | 无正式车辆配置 API；非生产预测 |
| CAR-11 | P0 | partial | 估算续航 usable_range_km 线性模型并标注 assumptions | drivemind/services/journey.py:125-165; handover/f2-services-completion.md:50-56 | 无产品 API/UI 自动刷新；不得当真实续航 |
| CAR-12 | P0 | partial | 行车/驻车：SimulatedVehicle motion/speed 观测；无事件驱动线程 | drivemind/services/vehicle_sim.py; handover/f4-zcode/F4-REPORT.md:63 | 实时遥测驱动缺失（UI 显示未知） |
| CAR-13 | P0 | partial | 车速/位置观测已建模；无真实定位闭环 | drivemind/services/vehicle_sim.py; drivemind/services/navigation.py | 浏览器定位授权与真实定位未接（MAP-01） |
| CAR-14 | P2 | partial | 模拟车辆异常：vehicle_sim fault_codes + vehicle_diagnostics 模拟故障→手册关联（F4 新增） | drivemind/services/vehicle_diagnostics.py; drivemind/services/vehicle_sim.py:30-84; tests/v3/test_f4_remaining_services.py | 无产品 API/UI，未接任务（TRIP-11/NEW-20） |
| CAR-15 | P0 | partial | 启动读取后端初始状态：快照可读 vehicle/cabin；无正式初始化 API；工作区 WIP 增加 seeded 模拟遥测（未提交/未测） | drivemind/scenario_api.py:38-50; 工作区 drivemind/core/scenarios.py（未提交 diff） | 初始状态 API 未交付；WIP seeded telemetry 引入 enroll/profile 语义变化未验证 |
| CAR-16 | P0 | partial | 新增状态接入事务/撤销恢复：统一 WriteAccess+Operation；core 归档恢复支持；未整体联调 | drivemind/core/registry.py; drivemind/core/scenario_api.py; drivemind/core/recovery.py; tests/v3/test_v4_core_recovery.py | 车控撤销/恢复产品级联调未验；跨进程恢复方案待裁决（F-D020） |

### W05 位置/地图/业务/媒体（MAP/BIZ/MEDIA）（25 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| MAP-01 | P0 | partial | 位置来源/未定位标 unknown；浏览器授权定位未在前端实现（MapPanel 仅消费快照）；手动位置/明确模拟未见 UI | drivemind/services/navigation.py; frontend/src/v3/components/MapPanel.vue | 浏览器 geolocation 授权与手动位置入口未接（ZCode 协作） |
| MAP-02 | P0 | implemented | 统一位置来源：Position/Location + provenance/observed_at，未定位不虚构 | drivemind/contracts_v4.py; drivemind/services/navigation.py; tests/v3/test_services_nav_v4.py | 无 |
| MAP-03 | P0 | implemented | 同名地点/跨城消歧：显式候选澄清，不默认第一条 | drivemind/services/common.py; drivemind/services/journey_adapter.py; tests/v3/test_f4_services_integration.py:223-242 | 模型/适配器接线后产品入口仅 WIP |
| MAP-04 | P0 | implemented | 直线/驾车距离：distance_kind/duration_kind 显式 | drivemind/services/navigation.py; tests/v3/test_services_nav_v4.py | 真实 AMap 路线未验证 |
| MAP-05 | P0 | implemented | 地图路线/POI 列表联动：MapPanel 绘制 route/view 条目 marker，点击 emit select 回列表 | frontend/src/v3/components/MapPanel.vue:100-135; frontend/src/v3/Cockpit.vue | 真实 AMap 环境未验收（无 key/网络，禁止调用） |
| MAP-06 | P0 | partial | 独立持续行程状态：JourneyPlan/ScenarioHub.set_journey + 快照 journey 图层/游标；产品无创建入口 | drivemind/contracts_v4.py; drivemind/core/scenarios.py:262-304; frontend/src/v3/components/JourneyPanel.vue | INT-02 行程创建 API 仅工作区 WIP（/api/v4/journeys/plan 未提交未测，19:08） |
| MAP-07 | P1 | partial | 重规划/起终点/停靠：journey.replan_journey + JourneyEdit 修订 + 受控发布；无 API 触发 | drivemind/services/journey.py:473-520; drivemind/core/journey_change.py; drivemind/scenario_api.py:111-113 | journeys/change 仅暂存意图；重算/发布仅 WIP 未测 |
| MAP-08 | P0 | historical-preserved | CRS 基准冻结（GCJ02），旧坐标测试保留，服务不改基准 | tests/v3/test_services_nav_v4.py; handover/f2-services-completion.md:167 | 真实坐标源未验证 |
| MAP-09 | P0 | implemented | 离线模拟路线示意：地图不可用/失败时本地 canvas 示意并标注“本地示意·非实时地图”，带重试 | frontend/src/v3/components/MapPanel.vue:2-5,29,75-95 | 无真实地图网络验收 |
| MAP-10 | P1 | partial | 地图恢复重试：provider 失败降级 + 前端重试按钮/失败文案；无策略级重连 | frontend/src/v3/components/MapPanel.vue:75-95; drivemind/services/navigation.py | 真实 AMap 故障注入未验；Windows 实机未验 |
| BIZ-01 | P0 | implemented | 天气实际观测时间与有效期：provenance observed/valid + 60min freshness；过期/未知保持 unknown | drivemind/services/weather.py; tests/v3/test_services_nav_v4.py; reports/evaluation/v4/f4-services-report.md:70 | 真实高德天气未调用（禁止） |
| BIZ-02 | P1 | partial | 天气预报与出行时间匹配：无预报通道，forecast_known 恒 false，诚实 unknown | drivemind/services/weather.py; handover/f4-services-interfaces.md:137-138 | 预报数据源未接（P1） |
| BIZ-03 | P0 | implemented | 雾/雷雨/雨夹雪及未知条件安全映射 unknown/rain + 文本提示 | drivemind/services/weather.py; tests/v3/test_services_nav_v4.py | 无 |
| BIZ-04 | P1 | implemented | 可信价格/距离/评价筛选：仅已知字段过滤，未知保留并标注 | drivemind/services/dining.py; drivemind/services/parking.py; tests/v3/test_services_biz_v4.py | 真实商户数据未验证（Mock） |
| BIZ-05 | P1 | partial | 顺路餐饮：无 corridor/沿途检索 provider，仅提供停靠构造 | drivemind/services/journey_adapter.py:stop_from_item; handover/f4-services-completion.md:59 | corridor 查询未实现 |
| BIZ-06 | P1 | partial | 餐饮-停车-导航联动：place_id/坐标/距离/arrival_by 标量可消费，无端到端编排 | drivemind/services/journey_adapter.py; handover/f4-services-completion.md:57 | 端到端编排/产品入口未做 |
| BIZ-07 | P0 | implemented | 停车价格/空位/营业缺失标 unknown，不把 AMap cost 当小时价，不预约 | drivemind/services/parking.py; tests/v3/test_services_nav_v4.py | 真实停车数据未验证 |
| BIZ-08 | P0 | implemented | 区分建议与真实预约：文本/属性明确无真实预约/锁位 | drivemind/services/dining.py; drivemind/services/parking.py; tests/v3/test_services_biz_v4.py | 无 |
| MEDIA-01 | P0 | implemented | 避免偏好触发额外音乐搜索（与 CORE-01 共用同一规则抑制） | drivemind/core/language.py; handover/v4-core-round2/backlog.md:7; handover/v4-core-round2/metrics/m6-29.json | 冻结 m6 全量未付费重测 |
| MEDIA-02 | P1 | partial | 歌曲/队列/上下首模拟状态：仅目录/media_id/audio=none，未新增播放队列/当前曲目状态 | drivemind/services/music.py; handover/f4-services-completion.md:58 | 队列/当前曲目状态未交付 |
| MEDIA-03 | P1 | partial | 音乐卡片与控制联动：播放/暂停工具与卡片已有，无队列联动 | drivemind/services/music.py; frontend/src/v3/components/ResultCard.vue; tests/v3/test_f1_final.py | 队列 UI 未做 |
| MEDIA-04 | P1 | not implemented | 原创或合法音频：无音频素材（audio=none，明确不提供第三方版权） | drivemind/services/data/music.json; handover/f2-services-completion.md:180 | 需授权素材/原创（P1） |
| MEDIA-05 | P1 | not implemented | TTS 与媒体优先级仲裁未实现；语音状态机保持 F2 | frontend/src/v3/services/speech.ts; handover/f4-zcode/F4-REPORT.md:74 | 需 ZCode/CORE 仲裁实现 |
| MEDIA-06 | P1 | partial | 电影排片/座位 mock + 影院坐标/时间窗 stop；无真实影院/选择联动 | drivemind/services/cinema.py; drivemind/services/journey_adapter.py:cinema_stop_from_item; tests/v3/test_services_biz_v4.py | 真实排片/座位与 UI 选择联动未做 |
| MEDIA-07 | P0 | implemented | 票务模拟不得声称购买：模拟锁座 transaction_performed=false、幂等 booking_id、无支付 | drivemind/services/cinema.py; tests/v3/test_services_biz_v4.py | 真实票务未授权（不做） |

### W06 模型网关（LLM）（10 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| LLM-01 | P0 | implemented | 统一 Model Gateway（DeepSeek/OpenAI-compatible/Mock 单一入口） | drivemind/services/model.py:94-180; tests/providers/*; tests/v3/test_f1_policy_gateway.py | 真实厂商未调用（禁止） |
| LLM-02 | P0 | implemented | 配置 provider/base_url/model_id；受信程序配置 pin，未开放运行时写入口 | drivemind/config.py; drivemind/services/model.py; drivemind/scenario_api.py:65-80 | 管理端配置写入未开放（LLM-09） |
| LLM-03 | P0 | implemented | 安全环境变量密钥：SecretStr/redactions，不落账本、不打印；缺失明确报错 | drivemind/config.py; drivemind/services/model.py:117-120; tests/v3/test_f1_policy_gateway.py | 无 |
| LLM-04 | P0 | historical-preserved | 保留 DeepSeek 真实行为/地址/默认供应商，模拟 transport 测试；历史真实结果保留 | drivemind/config.py; drivemind/services/model.py; handover/v4-core-round2/backlog.md:49 | 本轮零付费，未真实复测 |
| LLM-05 | P0 | implemented | OpenAI-compatible 适配（含路径/协议/JSON 模式） | drivemind/services/model.py:121-180; tests/providers/test_compatible.py; tests/integration/test_model_gateway.py | 真实兼容厂商未测 |
| LLM-06 | P0 | implemented | 统一 usage/异常/超时：响应上限、重复键、超时、usage unknown 为 null 不写 0 | drivemind/services/model.py:56-235; tests/providers/test_failures.py; handover/v4-core-round2/backlog.md:51 | 真实 usage 未采集 |
| LLM-07 | P1 | partial | 能力检测及结构化兼容：非 JSON 模式单围栏修正；能力只读声明，无真实探测 | drivemind/services/model.py; drivemind/scenario_api.py:65-80; handover/v4-core-round2/backlog.md:52 | 真实能力探测未授权 |
| LLM-08 | P0 | implemented | 配置及诊断说明（env、边界、无自动探测） | README.md; handover/v4-core-round2/checks.md; drivemind/scenario_api.py:65-80 | 无 |
| LLM-09 | P1 | not implemented | 管理端模型配置写入口未开放（planner 状态只读） | drivemind/scenario_api.py:65-80 | 需授权后实现（P1，ZCode 协作） |
| LLM-10 | P0 | implemented | 禁止未经授权换厂商/转发密钥：默认供应商绑定检查，admin 无密钥写入口 | drivemind/config.py; drivemind/services/model.py; management/final_v4/DECISIONS.md:26 | 无 |

### W07 记忆与偏好（MEM/NEW-18/19）（12 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| MEM-01 | P0 | implemented | 保留近期与相关历史按需召回（有界上下文） | drivemind/core/memory.py; tests/context/test_memory.py; tests/context/test_reference.py | 无 |
| MEM-02 | P0 | implemented | 偏好表达与动作区分（备忘 vs 实际调度） | drivemind/core/language.py; drivemind/core/runtime.py; tests/v3/test_v4_core_development.py | 无 |
| MEM-03 | P1 | implemented | 经授权长期偏好存储：显式保存/跨进程身份重新绑定本地能力 | drivemind/core/profile_store.py; drivemind/core/preferences.py; tests/v3/test_v4_core_recovery.py | 真实身份认证未做 |
| MEM-04 | P1 | implemented | 主副驾偏好隔离：每个登记会话绑定单一模拟乘员，另一座位独立会话 | drivemind/core/scenarios.py; drivemind/core/profile_store.py; tests/v3/test_v4_core_recovery.py | 非真实认证；同座冲突策略部分（NEW-19） |
| MEM-05 | P1 | implemented | 查看/修改/删除偏好：显式 save/clear，GET 查看；撤销档案能力关闭会话 | drivemind/scenario_api.py:119-125; drivemind/core/preferences.py; frontend/src/v3/components/IdentityPanel.vue | 无 |
| MEM-06 | P0 | implemented | 偏好/任务/历史/权威状态区分：归档、偏好、指令、当前事实、执行授权分层 | drivemind/core/profile_store.py; drivemind/core/state.py; handover/v4-core-round2/backlog.md:41 | 无 |
| MEM-07 | P1 | partial | 时效与矛盾处理：偏好保留时间检查、当前明确请求优先；复杂冲突归并未接 UI/策略 | drivemind/core/preferences.py; handover/v4-core-round2/backlog.md:42 | 复杂偏好冲突归并待联调 |
| MEM-08 | P0 | partial | 任务指代及召回：稳定 ID/唯一提示/最新唯一任务；复杂自由指代未测 | drivemind/core/runtime.py; drivemind/core/journey_change.py; tests/v3/test_v4_core_orchestration.py | 复杂自由指代未验证 |
| MEM-09 | P0 | implemented | 控制新增上下文 Token：原有界上下文，仅附当前座位两项偏好 | drivemind/core/runtime.py; handover/v4-core-round2/backlog.md:44 | 真实 token 未测 |
| MEM-10 | P0 | implemented | 会话上限、过期与重置：30 分钟闲置回收、显式关闭 | drivemind/core/scenarios.py; tests/v3/test_v4_core_orchestration.py | 无 |
| NEW-18 | P1 | implemented | 长期偏好：显式授权本地保存/清除/跨进程恢复 | drivemind/core/profile_store.py; tests/v3/test_v4_core_recovery.py | 真实身份未做 |
| NEW-19 | P1 | partial | 多乘员冲突与偏好：模拟乘员各自授权/档案；复杂同座冲突与真实身份待定 | drivemind/core/profile_store.py; handover/v4-core-round2/interfaces.md | 复杂冲突策略未定 |

### W08 语音（VOICE）（12 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| VOICE-01 | P0 | blocked | 最终真实 ASR 验收未执行（无授权/零付费约束） | handover/f4-zcode/F4-REPORT.md:5,43; management/final_v4/REQUIREMENTS.md:15 | F5 单独授权真实云语音后方可验收 |
| VOICE-02 | P0 | blocked | 最终真实 TTS 验收未执行（无授权/零付费约束） | handover/f4-zcode/F4-REPORT.md:5,43; management/final_v4/REQUIREMENTS.md:15 | F5 单独授权 |
| VOICE-03 | P0 | implemented | 失败后的恢复重连/退避：30s→60s→120s→300s 封顶，服务端状态驱动 | frontend/src/v3/services/speech.ts; handover/f2-zcode/F2-REPORT.md:16; handover/f4-zcode/F4-REPORT.md:74 | 真实云失败/重连未实机验 |
| VOICE-04 | P0 | implemented | 录音取消释放及超时：60s 自动停止、取消释放设备 | frontend/src/v3/services/speech.ts; frontend/src/v3/Cockpit.vue; handover/f2-zcode/F2-REPORT.md:16 | 真实麦克风设备未验 |
| VOICE-05 | P1 | not implemented | 识别文本检查纠正未实现 | 无代码/测试（ZCode F2/F4 报告未列） | P1，未排期 |
| VOICE-06 | P0 | implemented | 打断播报：麦克风抢占停止 TTS | frontend/src/v3/Cockpit.vue; frontend/src/v3/services/speech.ts; handover/f2-zcode/F2-REPORT.md:16 | 真实云音频未验 |
| VOICE-07 | P0 | partial | 语音/提醒/音乐优先级：保持 F2 状态机（提醒/确认/打断），无完整优先级仲裁 | handover/f4-zcode/F4-REPORT.md:74; frontend/src/v3/Cockpit.vue | 优先级仲裁完整策略未实现 |
| VOICE-08 | P1 | partial | 响应速度优化：前端状态/超时控制已有；无分段时延实测优化证据 | frontend/src/v3/services/speech.ts; handover/f2-zcode/F2-REPORT.md:16 | 无真实时延对比（VOICE-09/EVAL-13） |
| VOICE-09 | P1 | not implemented | ASR/Agent/TTS 分段时延未采集/未优化 | 无代码/测试/证据 | P1，需真实调用授权 |
| VOICE-10 | P0 | implemented | 浏览器语音与文字兜底：browser speechSynthesis/recognition 降级，明确标注引擎来源 | frontend/src/v3/services/speech.ts:1-160; frontend/src/v3/Cockpit.vue | 无 |
| VOICE-11 | P0 | implemented | 区分云/浏览器/模拟来源：快照 speech_input/output 状态与服务端 health 标签 | frontend/src/v3/services/speech.ts; drivemind/api.py:152-175; handover/f2-zcode/F2-REPORT.md:16 | 真实云来源未验证 |
| VOICE-12 | P2 | out-of-scope | 可选唤醒词与流式语音（P2 增强）未实现，且不在本轮授权 | 无代码/测试 | P2 可选，未排期 |

### W09 UI 座舱与交互（UI）（13 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| UI-01 | P0 | out-of-scope | 原始目标图缺失，负责人以 F-D016 采纳 Quiet Tech Cockpit 为设计基准，原图核对不再阻塞 | management/final_v4/DECISIONS.md:5; handover/f1-close/attachments/zcode/03-design-system.md | 原图核对已豁免；非技术阻塞 |
| UI-02 | P0 | implemented | Quiet Tech Cockpit：空间比例/字体/配色/层级设计系统落地（cockpit.css/Cockpit.vue） | frontend/src/v3/cockpit.css; frontend/src/v3/Cockpit.vue; handover/f2-zcode/F2-REPORT.md:11 | 无原图逐像素对照（已豁免） |
| UI-03 | P0 | implemented | 地图成为主要区域：三栏布局中央地图（MapPanel） | frontend/src/v3/Cockpit.vue; frontend/src/v3/components/MapPanel.vue | 无真实地图环境验收 |
| UI-04 | P0 | implemented | 车辆能源面板：SOC 环/续航/能耗/容量/行驻车/车速，未知不冒充 0 | frontend/src/v3/components/VehiclePanel.vue; handover/f2-zcode/F2-REPORT.md:12 | 实时遥测缺失时显示未知 |
| UI-08 | P1 | implemented | 业务专用结果卡片：ResultCard 按结果类型渲染（含 mock/unknown 标注） | frontend/src/v3/components/ResultCard.vue; tests/v3/test_ui_reference.py; handover/f2-zcode/F2-REPORT.md:13 | 无真实供应商数据 |
| UI-09 | P1 | implemented | Agent 执行详情：TechDrawer 展示 turn_id/耗时/tokens/计划步骤/实际调用/写操作/策略 | frontend/src/v3/components/TechDrawer.vue; frontend/src/v3/Cockpit.vue; handover/f2-zcode/F2-REPORT.md:17 | 无 |
| UI-10 | P1 | not implemented | 安全审计中心未实现（前端无审计组件） | frontend/src/v3（grep 无 audit/安全审计） | 与 SAFE-12 同一实现缺口 |
| UI-11 | P1 | partial | 配置与服务健康诊断：planner 状态只读接口 + 语音芯片；无完整诊断页/启动诊断 UI | drivemind/scenario_api.py:65-80; frontend/src/v3/Cockpit.vue; handover/f4-zcode/F4-REPORT.md:61 | DEP-10 启动失败诊断 UI 未接 |
| UI-12 | P1 | implemented | 技术指标收纳详情：气泡内一行指标链接 + 独立抽屉，与座舱隔离 | frontend/src/v3/components/TechDrawer.vue; handover/f2-zcode/F2-REPORT.md:17 | 无 |
| UI-13 | P0 | implemented | 请求取消/重试/处理中：X-Request-ID + 取消回执状态机（cancelling/cancelled/partially_completed/finished） | frontend/src/v3/Cockpit.vue; frontend/tests/v3/f4-integration.spec.ts:82-113; drivemind/core/runtime.py:225-268 | 真实浏览器取消竞态仅本地 E2E |
| UI-14 | P0 | implemented | 刷新和连接恢复：快照游标轮询/重连/reset，刷新恢复会话 | frontend/src/v3/Cockpit.vue; drivemind/scenario_api.py:47-50; handover/f1-final/logs/chromium.txt | 跨进程恢复 UI 未实机验 |
| UI-15 | P0 | implemented | 稳定 ID 与实际排序一致：view_id/revision/visible_ids/selected_id 上报保持（V3 基线） | frontend/src/v3/Cockpit.vue; tests/v3/test_public_interfaces.py; handover/f2-zcode/F2-REPORT.md:18 | 任务/提醒第二命名空间指代未做 |
| UI-16 | P0 | partial | 多屏尺寸：1440×900/1280×720 截图与断点存在；全屏/多分辨率/Windows 实机测试未归档完整证据 | handover/f2-zcode/*.png; handover/f4-zcode/*.png; frontend/src/v3/cockpit.css | 需 Windows 实机多屏验收（EVAL-15/DEP-04） |

### W10 事件契约（NEW-01..03）（3 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| NEW-01 | P0 | implemented | 统一车辆环境事件契约：ScenarioEvent + BusinessFact(energy/navigation/parking) + AdvisoryFact 旁路 | drivemind/contracts_v4.py; drivemind/services/business_facts.py; drivemind/core/scenarios.py:210-260 | 天气/延误/服务 kind 未进冻结 BusinessFact（AdvisoryFact 暂存） |
| NEW-02 | P0 | implemented | 模拟事件生成分发：ScenarioEvent(telemetry)/dev 注入入口 | drivemind/scenario_api.py:135-137; drivemind/services/vehicle_sim.py | 仅 telemetry 类事件；更广事件注入未授权 |
| NEW-03 | P0 | implemented | 本地事件条件判断：来源/时效/版本/顺序校验，过期跨版本拒绝，去重 | drivemind/core/scenarios.py; tests/v3/test_v4_core_orchestration.py | 无 |

### W11 规则与持续任务（NEW-04..09）（6 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| NEW-04 | P0 | partial | 自然语言结构化场景规则：中文定界语法支持提醒/时间/事件/多条件/许可动作；自由表达未覆盖 | drivemind/core/rule_language.py; drivemind/contracts_v4.py; tests/v3/test_f1_scenarios.py | 自由表述超定界语法需结构化表单 |
| NEW-05 | P0 | implemented | 规则校验预览授权：/rules/preview 无写入，校验注册动作后显式保存 | drivemind/scenario_api.py:127-129; drivemind/core/scenarios.py | 无 |
| NEW-06 | P0 | implemented | 规则持久化编辑启停删除：版本化 RuleChange，恢复态不能绕过重新启用 | drivemind/core/rule_changes.py; drivemind/core/scenarios.py; frontend/tests/v3/f4-integration.spec.ts:11-44 | 无 |
| NEW-07 | P0 | implemented | 持续任务生命周期：只读/写入分级、多步骤、暂停后续任务、失败与过期 | drivemind/core/scenarios.py; tests/v3/test_v4_core_orchestration.py | 无 |
| NEW-08 | P0 | implemented | 时间/条件触发及过期：到时、业务事实、任务状态触发；重复提醒/失效/单任务隔离 | drivemind/core/scenarios.py; tests/v3/test_v4_core_orchestration.py | 无 |
| NEW-09 | P0 | implemented | 去重恢复幂等：独立子进程恢复、替换前后强退、重新授权、不回放旧写入/令牌 | drivemind/core/profile_store.py; tests/v3/test_v4_core_recovery.py | 方案审查边界见 F-D020；物理断电未验 |

### W12 DriveJourney 与行程（TRIP/NEW-10..13/20）（16 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| TRIP-01 | P0 | implemented | 修正实时行程固定 09:00：trip.py 显式出发/相对模拟时钟，旧测试预期同步 | drivemind/services/trip.py; tests/v3/test_services_trip_v4.py; tests/v3/test_backend_final_correction.py | 无真实行程 provider |
| TRIP-02 | P0 | implemented | 出发/到达/停留时间：TripPlanV2 时间窗冲突显式 | drivemind/services/trip.py; tests/v3/test_services_trip_v4.py | 无 |
| TRIP-03 | P0 | partial | 多停靠点与顺序约束：固定顺序严格、灵活顺序最近点有界启发式；无无界 TSP/可选停靠优化 | drivemind/services/journey.py; tests/v3/test_services_journey_v4.py | 无界优化未做（明确边界） |
| TRIP-04 | P0 | partial | 能源可达性及安全余量：EnergyEstimate 逐段 SOC/reserve 算法+测试；仅服务层，产品行程工具未接 JourneyPlan | drivemind/services/journey.py:125-425; tests/v3/test_services_journey_v4.py; handover/f4-services-completion.md:98 | 产品级可达性入口仅 WIP（journeys/plan 未提交） |
| TRIP-05 | P0 | partial | 补能路线协同：ChargingCandidate 过滤/评分/停靠补能；无真实站点/API | drivemind/services/journey.py; drivemind/services/energy.py; tests/v3/test_services_journey_v4.py | 真实充电桩数据未接（禁止真实调用） |
| TRIP-06 | P1 | partial | 比较时间绕行与可信费用：detour/added_energy/estimated_cost 参与排序；无真实 tariff/多目标 UI | drivemind/services/journey.py; handover/f2-services-completion.md:197 | 真实费用 provider 未验证 |
| TRIP-07 | P0 | implemented | 未知充电桩状态不宣称可立即充电：unknown 候选永不选中，live 缺失字段 unknown | drivemind/services/journey.py; drivemind/services/energy.py; tests/v3/test_services_journey_v4.py | 无 |
| TRIP-08 | P1 | partial | 多日跨午夜及时间冲突：mock 多日保留；live 跨午夜/Journey 多日未完整 | drivemind/services/trip.py; handover/f4-services-completion.md:100 | live 跨午夜未实现 |
| TRIP-09 | P1 | implemented | 手册资料来源与章节：source/version/citation/quote/article_id + 非官方声明 | drivemind/services/manual.py; drivemind/services/data/manual.json; tests/v3/test_services_biz_v4.py | 手册为自造 mock，非官方 |
| TRIP-10 | P1 | implemented | 手册检索及无法回答反馈：无匹配返回 manual_unsupported 空结果，不编造 | drivemind/services/manual.py; tests/v3/test_services_biz_v4.py | 无 |
| TRIP-11 | P2 | partial | 模拟异常与手册联动：vehicle_diagnostics 提供故障→手文章节关联（F4 新增）；无任务/UI 闭环 | drivemind/services/vehicle_diagnostics.py; tests/v3/test_f4_remaining_services.py | 任务/UI 联动未做（NEW-20） |
| NEW-10 | P0 | partial | 能源可达性（DSH W12）：JourneyPlan/EnergyEstimate 服务层+测试；无正式 API 入口 | drivemind/services/journey.py; handover/f4-services-completion.md:103 | 产品 API 仅 WIP 未提交/未测 |
| NEW-11 | P0 | partial | 可达补能候选：ChargingCandidate 过滤/评分/选择服务层；无正式 API/UI | drivemind/services/journey.py; handover/f4-services-completion.md:104 | 同上 |
| NEW-12 | P0 | partial | 跨域行程：通用 StopSpec/餐饮/影院/停车坐标构造；无端到端编排/API | drivemind/services/journey_adapter.py; handover/f4-services-completion.md:104 | 端到端编排未接 |
| NEW-13 | P0 | partial | 动态重规划：replan_journey 生成新 plan；未接实时事件/API | drivemind/services/journey.py:473-520; handover/f4-services-completion.md:105 | 实时事件触发未接 |
| NEW-20 | P2 | partial | 异常与手册（DSH W12）：诊断服务+手文章节关联已实现；任务闭环未接 | drivemind/services/vehicle_diagnostics.py; tests/v3/test_f4_remaining_services.py | 无产品 API/UI |

### W13 主动提醒优先级（NEW-14..17）（4 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| NEW-14 | P0 | implemented | 提醒优先级冷却：TTL、读/忽略、合并、边沿触发、低干扰、来源证据 | drivemind/core/scenarios.py; drivemind/contracts_v4.py; tests/v3/test_v4_core_orchestration.py | 无 |
| NEW-15 | P0 | partial | 行驻车低干扰：不确定/行驶时自动提醒上限 low、写计划要求驻车；座舱行车交互未完整接 | drivemind/core/scenarios.py; frontend/src/v3/Cockpit.vue; handover/v4-core-round2/backlog.md:76 | 行车态座舱交互（ZCode）未完成 |
| NEW-16 | P0 | implemented | 拒绝后抑制：既有拒绝冷却 + 提醒忽略抑制同类通知至有效期 | drivemind/core/scenarios.py; tests/v3/test_v4_core_orchestration.py | 无 |
| NEW-17 | P0 | implemented | 主动执行证据：源事实标识、调度迹线、归档同步提交证据 | drivemind/core/scenarios.py; drivemind/core/profile_store.py; tests/v3/test_v4_core_recovery.py | 无 |

### W14 场景任务中心（UI-05..07）（3 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| UI-05 | P0 | implemented | 场景任务中心（W14）：TasksPanel 11 条件/5 动作/通知/历史/规则生命周期 | frontend/src/v3/components/TasksPanel.vue; frontend/tests/v3/f4-integration.spec.ts:11-44; handover/f4-zcode/F4-REPORT.md:15-19 | E2E 未在本审计环境重跑（无 node_modules/网络） |
| UI-06 | P0 | implemented | 主动提醒与确认（W14）：通知横幅/已读/忽略/urgent 置顶/任务确认命令 | frontend/src/v3/components/TasksPanel.vue; frontend/src/v3/Cockpit.vue; drivemind/scenario_api.py:115-117,139-141 | 无 |
| UI-07 | P0 | partial | 行驻车信息差异（W14）：行车 CSS 折叠/徽章，驻车完整配置；模拟行驶非真实监测 | frontend/src/v3/Cockpit.vue; handover/f2-zcode/F2-REPORT.md:45 | 真实驾驶员状态不接入；行车低干扰仅样式 |

### W15 评测与证据（EVAL）（20 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| EVAL-01 | P0 | historical-preserved | 保留冻结测试与失败记录：datasets/FROZEN.json 未改、m6-29 失败原样保留、旧 A4/M1–A6 证据不动 | evaluation_adapter/datasets/FROZEN.json; git log 显示冻结数据最后修改为 S5 提交; reports/evaluation/final-correction/* | 冻结数据仅离线校验，未重跑真实评测 |
| EVAL-02 | P0 | partial | m6-29 重评：离线 dev/Mock 复现成功且仅调用 music_playback；未付费真实重测 | handover/v4-core-round2/metrics/m6-29.json (status=success, expected_tools=[music_playback]); handover/v4-core-round2/backlog.md:7 | 官方/真实模型口径未重测 |
| EVAL-03 | P0 | historical-preserved | sem-04/06 冲突核查：保留原冻结结果并单列指标说明，不改预期 | handover/v4-core-round2/metrics/metrics-semantic.json; management/final_v4/DECISIONS.md:11 | 官方口径未知 |
| EVAL-04 | P0 | historical-preserved | M1 独立自然语言用例：沿用历史 M1 结果，V4 未新增独立 M1 套件 | reports/evaluation/final-correction/retest-20261206/*; handover/s5-evaluation.md | V4 未重测；真实模型无授权 |
| EVAL-05 | P0 | partial | M2 跨域条件取消故障：离线覆盖取消/条件/跨域组合测试；无官方 M2 重跑 | tests/v3/test_v4_core_orchestration.py; handover/v4-core-round2/checks.md | 无真实模型/官方 M2 |
| EVAL-06 | P0 | partial | M3 历史冲突角色长轮次：记忆/角色/长轮次离线测试；无官方 M3 重跑 | tests/context/*; tests/v3/test_v4_core_*; handover/v4-core-round2/metrics/comparison.json | 无真实模型/官方 M3 |
| EVAL-07 | P0 | partial | M4 实际 UI 联动：Chromium E2E 覆盖部分 UI 联动；未按官方 M4 口径重跑，证据未归档本轮 E2E 日志 | frontend/tests/v3/*.spec.ts; handover/f2-zcode/F2-REPORT.md:27 | 需真实浏览器/Windows 证据（EVAL-15） |
| EVAL-08 | P0 | blocked | M5 最终语音验收（ZCode 协作，待授权）未执行 | management/final_v4/REQUIREMENTS.md:15; handover/f4-zcode/F4-REPORT.md:43 | 需独立授权真实云语音 |
| EVAL-09 | P0 | partial | M6 完整 messages 与真实 usage：离线 messages/usage 分类（provider_known/zero/unknown）已实现；无真实模型 usage | evaluation_adapter/runner.py; reports/evaluation/v4/a4-expanded-f4/a4-expanded-run.json (usage 分类) | 真实厂商 usage 未采集（零付费） |
| EVAL-10 | P0 | partial | A1 连续 30 轮及稳定性：历史 30 轮证据保留；本轮未重跑 | reports/evaluation/final-correction/retest-20261206/*; handover/s5-evaluation.md | 官方窗口未知；未重测 |
| EVAL-11 | P0 | partial | A2 原 50 条与新工具干扰：离线 dev/Mock 50 条 14 passed（非真实模型）；历史真实结果保留 | handover/v4-core-round2/metrics/comparison.json (a2: 14/50) | 真实模型与官方口径未知 |
| EVAL-12 | P0 | partial | A2 故障结果分口径：离线 10 故障 6 passed；诚实失败与完成分列 | handover/v4-core-round2/metrics/comparison.json (a2_fault: 6/10) | 真实故障率口径未确认 |
| EVAL-13 | P0 | partial | A3 零 LLM 及浏览器时延：A3 本地 12/12 零模型调用、22/22 断言；浏览器端到端时延对照缺失 | handover/v4-core-round2/metrics/metrics-a3.json; handover/f1-close/logs/a3-metrics.json | 浏览器时延对比未做（PATH-07） |
| EVAL-14 | P0 | partial | A4 原 3→10 对照与新增能力：A4-expanded 24 案×2 目录实际离线执行；旧 A4 保留；非官方真实模型 | reports/evaluation/v4/a4-expanded-f4/; reports/evaluation/v4/f4-services-report.md:73-93 | 证据 run_sha=null、declared_baseline_sha=689ca94 非候选 SHA；数据集 SHA 与 F2 dev 运行不一致；官方 A4 未重测 |
| EVAL-15 | P0 | partial | A5 Windows 十条及新卡片：历史 Linux/Chromium A5 10/10 保留；V4 Windows 全量未做，F4 Windows 检查无归档日志 | handover/s5-a5-evidence.md; handover/f4-zcode/F4-REPORT.md:32-43 | 需 Windows 实机（DEP-04/EVAL-15） |
| EVAL-16 | P0 | blocked | 真实服务恢复（待授权）未执行 | handover/f4-services-completion.md:108; management/final_v4/REQUIREMENTS.md:15 | 需真实服务授权/费用 |
| EVAL-17 | P0 | partial | 安全权限专项（Codex 协作）：离线权限/越权/注入测试已覆盖；无真实安全验收 | tests/security/*; tests/v3/test_f4_services_integration.py:103-165; reports/f4-services/core-f1-targeted.txt | 真实环境安全验收未做 |
| EVAL-18 | P1 | partial | 供应商异常与不同配置测试：离线 fake transport/超时/非 JSON/配置绑定测试；真实 provider 未测 | tests/providers/*; tests/integration/test_model_gateway.py | 真实供应商未调用（禁止） |
| EVAL-19 | P0 | historical-preserved | 累计请求上限及停止处理：预算守卫与停止信号保留并修复测试；本轮 0 真实调用 | evaluation_adapter/budget.py; handover/v4-core-round2/checks.md:19; reports/evaluation/v4/a4-expanded-f4 (paid_calls=false) | 真实预算执行未触发 |
| EVAL-20 | P0 | partial | 报告账本 SHA 日期统一：新证据带日期但 run_sha 缺失、declared_baseline 非候选，A4 dev/f4 数据集 SHA 不一致 | reports/evaluation/v4/a4-expanded-f4/a4-expanded-run.json (run_sha=null); reports/evaluation/v4/a4-expanded-dev/a4-expanded-run.json (dataset sha 373e39…) | 需统一候选 SHA/数据集哈希/日期口径后再归档 |

### W16 Windows 与交付（DEP）（10 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| DEP-01 | P0 | partial | 正式 ZIP 排除真实密钥：打包脚本/允许清单存在；未生成/核验 F4 最终 ZIP | scripts/package_release.py; handover/final-source-allowlist.txt; tests/release? | 需最终包清单与密钥扫描实测（交付阶段） |
| DEP-02 | P0 | out-of-scope | 历史交付凭证外传核查属负责人职责，代码审计无法替代 | management/final_v4/REQUIREMENTS.md:15; handover/f4-services-completion.md:113 | 负责人核查/轮换（非本分支可完成） |
| DEP-03 | P0 | partial | 安全配置与诊断：doctor.py 只报凭证存在/端口/导入；F4 报告称 Windows exit 0，无归档日志 | scripts/doctor.py; handover/f4-zcode/F4-REPORT.md:36; handover/f2-zcode/F2-REPORT.md:19 | Windows 实机证据缺失 |
| DEP-04 | P0 | partial | Windows 干净目录一键启动：start-v3.ps1/sh + doctor + 端口检查存在；F4 报告称实测通过但无日志归档 | scripts/start-v3.py; scripts/start-v3.ps1; handover/f4-zcode/F4-REPORT.md:32-43 | 需可复现的 Windows 干净目录证据 |
| DEP-05 | P0 | partial | 断网及已装依赖复用：dev 全链零外网设计 + E2E 清空凭证；物理断网未验证 | handover/f4-zcode/F4-REPORT.md:40; frontend/playwright.config.ts (emptyCredentials) | 物理断网/Windows 实机未验 |
| DEP-06 | P0 | partial | 清理旧双实例说明：部分文档保留旧 S5/S6 历史；F4 未做文档清理验收 | handover/* (历史文档保留); README.md | 旧说明清理未核验 |
| DEP-07 | P0 | partial | 中文路径/端口/UTF-8/证书：账本显式 UTF-8、启动预检、GB2312 locale 测试；Windows 实机证据仅报告 | drivemind/core/ledger.py; scripts/start-v3.py; handover/f1-close/checks.md; handover/f4-zcode/F4-REPORT.md:37 | Windows 实机日志未归档 |
| DEP-08 | P0 | partial | 允许清单依赖锁许可证：requirements.lock/third_party 许可保留；F4 未新增依赖，未做全量许可证复核 | requirements.lock.txt; third_party/cockpit-agent/LICENSE; handover/final-source-allowlist.txt | 最终包许可证清单未复核（交付阶段） |
| DEP-09 | P0 | implemented | 配置存在不等于服务可用：planner status configured 与 speech health 状态如实上报，缺失明确 unavailable | drivemind/scenario_api.py:65-80; drivemind/api.py:152-160; frontend/src/v3/Cockpit.vue | 真实供应商可用性未验 |
| DEP-10 | P1 | partial | 启动失败诊断：端口冲突文案/doctor 退出码有实现；F4 仅报告实测，无日志 | scripts/doctor.py; scripts/start-v3.py; handover/f4-zcode/F4-REPORT.md:38 | 需归档启动失败诊断证据 |

### W17 费用与工程治理（COST/ENG）（16 项）

| ID | 优先级 | 状态 | 实现（已核对的真实内容） | 证据 | 余项/阻塞 |
|---|---|---|---|---|---|
| COST-01 | P0 | historical-preserved | 开发/运行模型/语音费用分开：历史 S5/S6 分类账保留；本轮运行预算 0 | handover/evidence/s6-final-cost-notes.json; management/final_v4/REQUIREMENTS.md:10 | 无新发生费用 |
| COST-02 | P0 | partial | 实际调用 Token 与估算统一：模型 usage 未知时 null、评测层 usage 分类；本轮无真实 token | drivemind/services/model.py:220-235; evaluation_adapter/runner.py; reports/evaluation/v4/a4-expanded-f4/a4-expanded-run.json | 真实 provider usage 未采集 |
| COST-03 | P1 | historical-preserved | 历史未归因余额核查：保留历史差额，不重估/不抹平 | handover/evidence/s6-final-cost-notes.json; handover/f1-final/checks.md | 历史未归因项仍存在（保留） |
| COST-04 | P0 | implemented | 新付费调用单独授权：预算守卫、停止信号、本轮 0 付费调用 | evaluation_adapter/budget.py; handover/v4-core-round2/checks.md:19; management/final_v4/DECISIONS.md:10 | 真实授权流程未演练 |
| COST-05 | P0 | implemented | 避免三方共享预算并发：顺序执行/单跑者约定与预算守卫 | handover/v4-core-round2/checks.md; management/final_v4/task_state.yaml:7 | 无并发场景实测 |
| COST-06 | P0 | implemented | 事件引擎不得无限调用 LLM：场景/规则/事实为确定性，不调用模型 | drivemind/core/scenarios.py; drivemind/core/rule_language.py; tests/v3/test_v4_core_orchestration.py | 无 |
| ENG-01 | P0 | implemented | 保护初赛基线：本分支未改 main、未强推；历史基线材料保留 | git log/refs (feature/v4-f4-closeout-dsh 基于 a878a2d); management/final_v4/REQUIREMENTS.md:8 | 合并/main 由总控控制（非本分支动作） |
| ENG-02 | P0 | implemented | 独立决赛分支：feature/v4-core/services/cockpit + candidate/v4-integration 隔离候选 | git log 67373fb/a878a2d 合并提交; management/final_v4/TEAM.md | 无 |
| ENG-03 | P0 | not implemented | 唯一需求与任务状态未落实：task_state.yaml 仍为 F2/F3 待启动且 205 项全部 status=pending，未反映 F4 合并候选/整改 | management/final_v4/task_state.yaml:2,9,30-235; management/final_v4/TEAM.md:1 | 需总控更新唯一权威状态（本审计不修改） |
| ENG-04 | P0 | partial | 标记历史与当前文档：部分历史已标注，但 BACKLOG/TEAM/DECISIONS/REQUIREMENTS 顶部仍写 F2/F3 当前授权，无 F4/CLOSE 段 | management/final_v4/BACKLOG.md:1-8; management/final_v4/TEAM.md:1; management/final_v4/DECISIONS.md:1; management/final_v4/REQUIREMENTS.md:1 | 需补 F4 权威段落并标注历史 |
| ENG-05 | P0 | partial | F1 契约冻结后建立三方开发分支：分支与合并已实际发生（67373fb→a878a2d），但 task_state 仍写 pending_management_ci_and_creation | git log a878a2d (4 parents: 67373fb/3a88572/79f9e3f/2b9c4b4); management/final_v4/task_state.yaml:9 | 状态文件与实际分支不一致需总控修订 |
| ENG-06 | P0 | partial | 新增自动化 CI：.github/workflows/ci.yml 覆盖 pytest/合同/前端 build/E2E；最终候选 a878a2d 无 CI 记录 | .github/workflows/ci.yml; handover/v4-f4-core/logs/initial-build.txt (早期失败) | 候选/合并 CI 结果未归档；E2E 与后端行为不一致将导致失败 |
| ENG-07 | P0 | partial | 保留 SHA PR CI 验收：早期轮次 SHA/CI 有记录（PR #44/#45–47），最终候选 a878a2d 无 PR/CI/证据引用 | handover/f2-zcode/F2-REPORT.md:3; handover/v4-f4-core/README.md:1; 全仓 grep a878a2d=0 | 需对最终候选补 CI+PR+证据归档 |
| ENG-08 | P0 | partial | versions.md 真实人工贡献与审核：保留了 S2–S6 记录；未更新 V4/F2/F3/F4 贡献与审核记录 | versions.md (77 行，无 V4/F4 段); handover/s6-delivery-audit.md | 需补 V4 来源/人工审核记录 |
| ENG-09 | P1 | partial | 旧入口清理保留证据：部分旧入口/文档保留（历史压缩包、旧分支），未做清理验收 | git branches (历史分支保留); handover/ (历史证据) | 清理/保留清单未核验 |
| ENG-10 | P0 | out-of-scope | 最终源码/报告/视频/答辩版本一致：属最终交付阶段，本轮 F4 CLOSEOUT 未生产视频/报告/最终包 | management/final_v4/REQUIREMENTS.md:14; handover/s6-* (历史交付) | 交付阶段另行核验（本次不覆盖） |

## 5. 跨界真实阻塞（不按报告口径折算完成）

1. **候选验证缺口（最高）**：工作区 WIP 改动导致既有测试回归，且 `a878a2d` 本身缺少 PR/CI/证据归档；E2E 用例与后端实际行为冲突（详见 findings #1/#2/#3）。
2. **产品入口缺口**：DriveJourney 的创建/重算在产品中不可达；`/journeys/change` 仅登记意图（`scenario_api.py:111-113`）。WIP 正在补 `/api/v4/journeys/plan`（19:08），未提交未测。
3. **座舱短语缺口**：UI 上“切换外循环/切换内循环/循环设为自动”、氛围灯颜色预设、车窗（新会话无 parked 基准）在产品 turn 中失败（findings #7）。ZCode F4 报告“全部控件真实执行”与实测不符。
4. **慢路径座舱确认缺口**：模型提议 cabin 写入的 guard 要求整句每个从句都解析为同一工具；复合指令（“导航去公司，然后把副驾温度调到24度”）返回 `permission_denied`（findings #8），WIP 无测试。
5. **证据口径缺口**：A4-expanded 证据 `run_sha=null`、`declared_baseline_sha=689ca94`（F1 基线，非候选），F2 dev 与 F4 运行的数据集 SHA 不一致；F4 报告中的 859 passed/E2E 48/48 无归档原始日志（findings #5）。
6. **治理状态缺口**：`task_state.yaml` 全 205 pending、TEAM/DECISIONS/REQUIREMENTS/BACKLOG 顶部仍为 F2/F3 授权文本；无 F4 CLOSEOUT 权威段（findings #4）。
7. **Windows/真实服务/真实语音**：DEP/VOICE/EVAL 相关只能在授权后完成；本轮不声称通过（blocked/historical-preserved 已标注）。

## 6. 审计实测记录（可复现）

命令与结果（均在离线环境，零付费零外网；pytest 使用 `PYTHONDONTWRITEBYTECODE=1 -p no:cacheprovider`，临时目录在 DSH 工作区）：

| # | 命令/动作 | 结果 |
|---|---|---|
| 1 | `git archive a878a2d` 解包到临时树后 `python -m pytest -q` | **860 passed, 1 warning, 208.91s**（baseline 全绿） |
| 2 | 审计时工作区 `python -m pytest -q` | **857 passed, 3 failed, 205.47s**：`test_mock_fuel_landmark_reaches_runtime_end_to_end`（工作区 `.drivemind` WinError 5，环境 ACL）、`test_snapshot_cursor_isolation_observation_and_checkpoint`（期望 2 个 scenario change，实际多出）、`test_proactive_plan_validates_policy_and_commits_once`（`after["tasks"]` KeyError） |
| 3 | `pytest tests/v3/test_f4_services_integration.py tests/v3/test_f4_remaining_services.py -q` | **10 passed**（工作区） |
| 4 | 产品 turn 探测 20 条 UI 短语（dev/all10，ASGI） | 副驾温度/AC/风量/座椅/氛围灯亮度 fast+success；`切换内循环/切换外循环/循环设为自动/氛围灯颜色调为橙色/蓝色` slow+clarify；`主驾车窗调到30%/关闭主驾车窗/左后车窗调到20%` fast+failed(“需要已核验的驻车状态”) |
| 5 | A4-expanded 证据核对（Python 读取 run.json） | dev 与 f4 均 48 records；f4 `declared_baseline_sha=689ca94…`、`run_sha=null`、dataset sha `a4ad7b72…`；dev dataset sha `373e39ee…`；当前仓库 `evaluation_adapter/a4_expanded_cases.jsonl` 的 SHA=`a4ad7b72…`（= f4 版本） |
| 6 | 历史指标核对 | A3 `fast_zero_llm_cases=12/12`、22 cases；semantic 3/6（`measured=false`）；A4 `measured=false`；M6 23/40；m6-29 `status=success` 且 `expected_tools=[music_playback]`；A2 14/50、A2 fault 6/10 |
| 7 | 证据编码检查 | `reports/f2-services/full-pytest.txt`、`reports/f4-services/full-pytest.txt`、`core-f1-targeted.txt` 均为 **UTF-16LE**（git 视为 binary，UTF-8 工具不可直读） |
| 8 | `git log/diff/show` | HEAD=a878a2d（4 父合并）；工作区 7 个源文件未提交修改，无新增测试；全仓 `grep a878a2d` = 0 处证据引用（注：19:15 后出现新测试文件，见 #9/#10） |
| 9 | 19:15 后新增 `tests/v3/test_f4_closeout_core.py`（未提交） | **7 passed**（覆盖慢路径座舱确认/相对值/车窗驻车/行程创建修改取消/模拟驱动/derived facts；测试为其他协作者刚写入，本审计未逐条评审其断言强度） |
| 10 | 19:17 重跑两个此前失败的回归测试 | `test_v4_core_orchestration.py::test_proactive_plan_validates_policy_and_commits_once` 已通过；`test_f1_final.py::test_snapshot_cursor_isolation_observation_and_checkpoint` 仍失败（`tests/v3/test_f1_final.py:194`，多出 `scenario` 变更）；全量套件未再跑 |

## 7. 与历史报告的差异（本审计下调的口径）

| 历史报告说法 | 审计事实 | 处理 |
|---|---|---|
| ZCode F4：cabin 全部控件“真实执行”，同时称 12 条短语走慢路径澄清 | 两者互相矛盾：提交内 DSH fast path 已生效（产品实测 fast+success）；但循环/颜色/车窗仍有具体短语失败；E2E spec 仍断言“副车温度升高一度→待澄清”（`frontend/tests/v3/f4-integration.spec.ts:75-80`），在合并候选上会失败 | CAR-01/02/04 implemented；CAR-03/05/06 partial；E2E 口径列为 findings #2 |
| DSH F4：INT-02 行程“服务层完成，API 待 Codex” | 提交内确实无 `plan_intent/plan_edit` 生产调用；`journeys/change` 只暂存意图 | MAP-06/07、TRIP-04/05、NEW-10..13 保持 partial |
| F4 报告：859 passed / E2E 48/48 / pytest 849 | 归档日志只对应 F4 分支持久化（且 859 与审计 clean-HEAD 860 有 1 条差异）；E2E 日志未归档；合并候选 CI 无记录 | EVAL-07/15、ENG-06/07 partial；findings #3/#5 |
| 各报告“A4-expanded F4 重跑与 F2 设计一致” | F4 重跑数据集 SHA 与 F2 dev 运行不一致；run_sha 缺失；declared baseline 非候选 | EVAL-14/20 partial；findings #5 |
| `task_state.yaml`：205 项全部 pending、F2/F3 未开工 | 实际已合并 F2/F3/F4 三候选到 a878a2d；工作区还在补 final correction | ENG-03 not implemented；findings #4 |

## 8. 局限与不可替代的验收

- 前端 `node_modules` 不存在且禁止联网安装，本审计无法重跑 `vue-tsc/vite build/playwright`；E2E/构建只能靠归档日志与静态一致性检查，且归档日志存在缺口。
- 真实 DeepSeek/高德/百炼、真实 Windows 干净目录、真实语音、官方题库/阈值均无授权或无材料，本轮不判通过。
- 真实付费调用、余额探测、充值、供应商切换一律未做；本报告不包含任何真实调用数据。
- `git archive` 解包时 `release_materials/report/DriveMind-V3-报告.html` 因文件名在 Windows tar 中报错，未影响源码/测试（该文件与 pytest 无关）。
- 所有状态基于“2026-12-13 19:17 前可见证据”；工作区 WIP 若在之后提交并补齐测试/CI/证据，应在本报告基础上增量更新，不能替代本报告已记录的缺口。

## 9. 已读来源清单

- 管理权威：`management/final_v4/{BACKLOG.md,task_state.yaml,TEAM.md,DECISIONS.md,REQUIREMENTS.md,ACCEPTANCE.md,CONTRACT.md,MASTER_PLAN.md,progress/*}`、`management/{CURRENT_STATUS.md,CURRENT_STEP.yaml,WORKFLOW.md}`。
- 交接/证据：`handover/f1-close/**`（含 `matrix.md`、`decisions.md`、`checks.md`、`a4-expanded-audit.json`、logs、attachments 摘要）、`handover/f1-final/**`、`handover/f1-review/**`、`handover/v4-core/**`、`handover/v4-core-round2/**`、`handover/v4-f4-core/**`、`handover/f2-services-completion.md`、`handover/f2-services-core-requests.md`、`handover/f4-services-interfaces.md`、`handover/f4-services-completion.md`、`handover/f2-zcode/F2-REPORT.md`、`handover/f4-zcode/F4-REPORT.md`、`handover/s4-*`、`handover/s5-*`、`handover/s6-*`、`handover/evidence/**`。
- 评测：`reports/evaluation/v4/{f4-services-report.md,a4-expanded-dev/**,a4-expanded-f4/**}`、`reports/evaluation/final-correction/retest-20261206/**`、`handover/v4-core-round2/metrics/**`、`handover/f1-close/logs/a3-metrics.json`、`evaluation_adapter/datasets/FROZEN.json`、`evaluation_adapter/a4_expanded_cases.jsonl`。
- 实现：`drivemind/`（api/scenario_api/assembly/contracts*/core/*/services/*/language/*）、`frontend/src/v3/**`、`frontend/tests/v3/**`、`tests/**`、`scripts/**`、`.github/workflows/ci.yml`、`pyproject.toml`、`frontend/package.json`、`frontend/playwright.config.ts`、`versions.md`、`requalifications`（无）。

## 10. 复审计 addendum（2026-12-13 19:37–19:52，候选 `e522d47`）

> 本节只覆盖自 §1–§9（a878a2d / 19:17 快照）以来发生的变化；§1–§9 保留为首轮证据与历史口径，不再逐字重写。最新逐项状态以 [backlog-status.csv](../../reports/evaluation/v4/f4-closeout-dsh/backlog-status.csv) 为准。

### 10.1 对象与工作区状态

- 候选：`e522d47dfec0e4bac553efedc4238bf194662efb`（`F4 closeout: connect cabin confirmation, journey product API, telemetry simulation, derived facts`，父 `a878a2d`，2026-12-13 19:36:14 +0800）。
- 复审计时（19:38–19:52）工作区**不干净，但改动不是审计者造成**：`tests/v3/test_f4_closeout_core.py` 在提交后被追加 2 个测试（19:37:41，未提交，工作区共 10 tests）；`reports/evaluation/v4/f4-closeout-dsh/a4-expanded-f4-closeout/` 5 个 A4 证据文件未跟踪（19:37:19）。审计者只改了本文件、CSV、audit-findings.md 三个报告文件，未动源码/测试。
- 复审计结论：首轮全部 S0 产品断点（cabin 慢确认/相对值/多字段、行程 API、模拟遥测、E2E 断言）在 e522d47 中已修复并可复跑；**新发现**：带 `stops` 的 `/journeys/plan` 返回 HTTP 500（见 audit-findings #17）。

### 10.2 复审计实测（离线、零付费、零外网）

| 检查 | 结果 |
|---|---|
| e522d47 全量 pytest | 867 passed, 1 failed（`.drivemind` ACL 环境）, 1 warning, 106.75s（868 collected；负责人镜像树 868 passed） |
| `tests/v3/test_f4_closeout_core.py` | HEAD 8 tests → 8 passed；工作区 10 tests → 10 passed |
| `scripts/generate-v3-contract.py --check` | exit 0 |
| 14 条 UI cabin 短语（产品 turn） | 全部 fast/success（循环 3、调色板 4、车窗、温度绝对/相对、风量绝对/相对、座椅） |
| 字段权限 | passenger 风量/主驾座椅/混合座椅 → permission_denied；passenger 副驾温度 → success |
| 慢路径确认 | 天气从句/相对/多字段 → clarify+cabin_control → completed；导航复合从句仍 permission_denied |
| 模拟驱动/驻车/故障 | drive→driving/61.25%/speed；行驶中开窗 parked_state_required；park 后 success；fault inject/clear + manual-007 |
| 行程单目的地流 | plan/change/replan/cancel 200、plan_id 稳定；取消后 replan 409；参数错误 422；reserve 80/90 → infeasible |
| 行程 stops | **HTTP 500**（query 与 location 两例），适配器抛 ValidationError（audit-findings #17） |
| live 模拟端点 | `/simulation/drive`、`/events` → 403 `simulation_disabled` |
| 前端 E2E 断言 | `f4-integration.spec.ts:75-83` 期望 `副驾温度 25°C`；产品 turn 实际回复一致；E2E 本地不可运行 |

### 10.3 状态变更（CSV 39 行更新；15 项 partial→implemented）

- partial→implemented（15）：`PATH-05`、`CAR-03`、`CAR-05`、`CAR-06`、`CAR-09`、`CAR-10`、`CAR-11`、`CAR-12`、`CAR-13`、`CAR-14`、`CAR-15`、`MAP-06`、`TRIP-04`、`NEW-10`、`NEW-20`。
- 仅更新实现/证据/余项（状态不变，24）：`CAR-01`、`CAR-02`、`CAR-04`、`CAR-16`、`CORE-07`、`MAP-07`、`TRIP-03`、`TRIP-05`、`TRIP-11`、`NEW-11`、`NEW-12`、`NEW-13`、`PATH-02`、`MEM-03`、`MEM-04`、`SAFE-03`、`SAFE-04`、`SAFE-06`、`SAFE-10`、`NEW-15`、`EVAL-14`、`EVAL-20`、`ENG-06`、`ENG-07`。
- 新状态计数（205 行不变）：**implemented 104 / partial 72 / not implemented 11 / blocked 4 / historical-preserved 10 / out-of-scope 4 = 205**；P0/P1/P2 仍为 153/46/6。
- 仍未解决（保持）：`NEW-12`/`MAP-07`/`TRIP-03`/`TRIP-05`/`NEW-11`（stops 500/真实数据）、`CAR-16`（撤销恢复联调）、`NEW-13`（自动重规划）、`TRIP-11`（任务/UI 联动）、`EVAL-14/20`（证据 run_sha/基线）、`ENG-03/04/05/06/07/08`（权威状态/CI/versions）、`DEP/VOICE/EVAL-15/16`（Windows/真实服务/语音授权）。

### 10.4 复审计后仍未变化的阻断

- `management/final_v4/*` 未随 e522d47 更新：`task_state.yaml` 仍 `F2_F3_authorized_pending_release_gate`、205 项全 pending（ENG-03 仍 not implemented）。
- e522d47 无 CI run/日志归档；E2E 本地不可运行；frontend build 未在审计环境复验。
- A4-expanded 新证据仍 `run_sha=null`、`declared_baseline_sha=689ca94`（非候选），且未提交。
- 真实服务/真实语音/Windows 干净目录/官方阈值仍无授权或无材料；继续如实标 blocked。

### 10.5 复审计收尾（19:42–19:43）新出现的未提交证据（非审计者创建，未计入上述状态变更）

| 文件（均为 untracked） | 内容 | 审计核对 |
|---|---|---|
| `reports/evaluation/v4/f4-closeout-dsh/ci-evidence.md` | 声称 e522d47 的 GitHub Actions run `49104744477`/`49104692013` success（pytest、contract check、frontend build、Chromium E2E） | 审计环境离线禁止联网，**未独立核验外链**；文件未提交 |
| `handover/v4-f4-closeout-dsh/README.md` | 交接索引：候选 e522d47、PR #51 draft、CI run 同上 success、起点 tree `0b83f0c8…` | `git rev-parse a878a2d^{tree}` = `0b83f0c8e235a82050e93c07ee2696f48115f155`，**一致** |
| `reports/evaluation/v4/f4-closeout-dsh/closeout-report.md` | DSH 范围整改/测试/安全/费用/未解决报告 | 报告文件，未独立核验其全部声明 |
| `reports/evaluation/v4/f4-closeout-dsh/a4-expanded-f4-closeout/manifest.json` | 记录 `code_commit=e522d47`、branch、PR 51、run_sha_note，登记 5 个证据文件 sha256/bytes | 审计独立复算 5 个文件哈希/字节数：**全部与 manifest 一致** |

因此 EVAL-14/20 的“证据无法绑定代码”已由 manifest 缓解（但 manifest 未提交、run.json 内 run_sha 仍为空，EVAL 状态仍 partial）；ENG-06/07 从“无 CI 证据”变为“有未提交 CI 声明”，仍保持 partial。**上述未提交文件在生成最终 SHA 前必须提交或明确排除。**

## 11. Round 2 复审计 addendum（2026-12-13 20:37–20:55，commit `6262b5d`）

> 本轮为**有界增量审计**：只复核 Round 2 后端变更与直接受影响 ID，未重跑全量 pytest（按负责人指示）。§1–§10 保留为历史证据与首轮/Round 1 口径；最新逐项状态以 [backlog-status.csv](../../reports/evaluation/v4/f4-closeout-dsh/backlog-status.csv) 为准。

### 11.1 对象与验证方式

- 代码提交：`6262b5dcf300382632e2726966b736070fd763a5`（`F4 closeout final: stop instance identity, relative authority, journey NL entry, bounded cancel`，HEAD=origin，PR #51，父链 `7ac367b→56bd16c→23e0e83→e522d47`）。
- 负责人报告：本地全量 pytest **878 passed, 1 warning, 250.86s**。审计按指示**未重跑全量**，只做有界验证：
  - `tests/v3/test_f4_closeout_core.py`（18 tests）：**18 passed**；
  - 定向 core/services（`test_v4_core_orchestration`、`test_v4_core_recovery`、`test_f4_services_integration`、`test_f4_remaining_services`）：**35 passed**；
  - `scripts/generate-v3-contract.py --check`：**exit 0**（生成契约与后端 schema 一致，含 `ts` 更新）；
  - 独立 API 探针（dev/all10，详见 11.2）。

### 11.2 Round 2 变更逐项核验（当前真相）

| 变更 | 审计核验结果 |
|---|---|
| P0 停靠实例身份 | `JourneyStopIntent.stop_id` 新增；API 不再用 place_id 当实例 ID（`scenario_api.py:146-166`）；同一地点两次停靠保留 `visit-a`/`visit-b` 且 place_id 相同；重复显式 stop_id → **422 `Duplicate stop instance`**；`/journeys/change` 不带新 stops 时保留 `stop-keep` 等实例 ID；未传 stop_id 服务端生成稳定实例 ID |
| 相对控制权威 | 未知当前值的相对温度/风量在**慢路径**也返回 `failed` + outcome code **`unknown_state`**（不再有 0/24 猜测、不生成确认卡）；快路径同 code；确认时按最新可信值重算 |
| 综合行程自然语言入口 | `POST /api/v3/turn` “规划去云杉公园的行程” → **success/fast/LLM 0 次**，发布 journey（lifecycle_epoch=0）；同 X-Request-ID 幂等；普通“导航到云杉公园”不创建/覆盖综合行程；疑问/否定/条件/复合动作显式 fall-through |
| 有界取消 tombstone + epoch | 同一 cancel request_id 幂等（返回同一快照；不同 body 同 ID → 409）；取消后新计划允许且 `lifecycle_epoch=1`；旧 plan 晚到 `set_journey` → `journey_cancelled`；tombstone 有界（64），epoch 单调保证淘汰后仍阻断 |
| 模拟串行化 + seed 不复活 | `simulation_lock` 串行化 drive/fault；并发 drive 测试通过（sequence 3）；过期 seed 不会被车控刷新标记为新 revision，窗口仍 `parked_state_required` |
| parking fact 产品路径 | 普通 `parking_search` 结果进入 view 后发布 `BusinessFact(kind=parking)`，provenance=simulated、state=available；无 available_spaces 证据不生成事实（不冒充 live） |
| API-HANDOFF / 生成契约 | API-HANDOFF 增加 stop_id/相对 unknown_state/自然语言入口/取消 epoch/parking fact（`:178-234`）；生成 `contracts.ts` 更新且 `--check` 通过 |

### 11.3 状态变更与计数

- 本轮更新 **26 行**（均实现/证据/余项，**无状态变化**）：CORE-02、CORE-07、PATH-02、MAP-06、MAP-07、TRIP-03、TRIP-05、NEW-01、NEW-11、NEW-12、NEW-13、BIZ-07、CAR-01、CAR-02、CAR-05、CAR-12、CAR-13、CAR-14、CAR-15、SAFE-03、SAFE-04、SAFE-07、ROB-07、EVAL-20、ENG-06、ENG-07。
- 当前计数（205 行、原 ID 不变）：**implemented 104 / partial 72 / not implemented 11 / blocked 4 / historical-preserved 10 / out-of-scope 4**；P0/P1/P2 = 153/46/6。
- 保持 partial 的原因：长停留/多站行程仍受 10min 证据有效期约束 → honest unknown（stop 身份本身已修复）；NEW-13 无自动事件触发；MAP-07/TRIP-03/TRIP-05/NEW-11/NEW-12 的 UI/真实 provider 未接；ENG-06/07 的最终 SHA `6262b5d` 尚无 CI 记录。

### 11.4 Round 2 后仍存在的阻断

1. `6262b5d`（最终代码提交）尚无自身 CI run/日志归档（ci-evidence 覆盖 23e0e83 的两次 run 49106326489/49106323263）；按指示本轮未跑全量。
2. `management/final_v4/*` 仍未更新：task_state 205 项全 pending、F2/F3 授权文本、无 F4 CLOSEOUT 门槛（ENG-03）。
3. 长停留/多站 verified 计划仍不可得（证据有效期策略）；stops/replan/cancel 的 UI 按钮未接（ZCode）。
4. 真实服务/真实语音/Windows A5/官方评测仍 blocked；A4 仍为离线确定性证据（EVAL-14/20 partial）。
5. `versions.md` 仍无 V4 人工贡献/审核记录（ENG-08）。

### 11.5 工作区与审计者改动

- 审计时工作区干净（HEAD=`6262b5d`=origin）；审计收尾时 HEAD/origin 前进到 `0bf944d`（`lifecycle_epoch` 对旧客户端可选 + 契约重生成，向后兼容；快速复验 closeout 18 passed + 契约 check exit 0），该 SHA 同样尚无自身 CI 记录。本轮审计只改 3 个报告文件（本文件 addendum、`audit-findings.md`、`backlog-status.csv`），**未改源码/测试/契约**，未运行服务或付费调用。



