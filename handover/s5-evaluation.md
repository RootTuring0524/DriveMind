# DriveMind V3 · S5 DSH 真实量化评测交接

- 分支：`test/v3-s5-evaluation`（共同基线 `ef8c904886d14da7c9b4e3e60cff84986a8bd84e`）
- 角色：评测口径修复 + 预算保护 + 真实量化 baseline + 报告 + 最小 Mock 业务补充修复；最终 SHA/PR 见文末
- 边界：未修改产品核心/前端/公共配置；未合并、未改 `main`、未进入 S6、未充值/换模型。
- **内部自测，不是赛事官方评分；官方 T0/T/T2、题库与统计窗口未知，全部保持 null。**

## 1. 交付概览

1. **评测统计口径修复（evaluation_adapter，不重建评测系统）**
   - M6/A1：按冻结数据集**原始轮号**记录第 10/15/30 轮 token；不再把第一个有 usage 的轮当第 6 轮。
     新增逐轮明细（`rounds_detail`）、真实零调用轮、unknown usage 轮、14–16/28–30 窗口公式与
     分母；真实快路径零调用记为已知 0，缺失 usage 记 null，二者分开。
   - A2：`tool_selection_accuracy`（有序逐位工具选择）与 `task_completion_rate`（全部 expect）
     分开；输出逐位明细、跳过列表、两个分母。
   - A2 故障：分开报告故障实际注入确认率、如实告知失败率、独立步骤/用例完成率（分母仅计有独立
     步骤的用例）、数据集预期通过率；不把“如实告知”等同于任务成功。
   - A3：12 条快路径（零 LLM 率、mean/p50/p95/max，失败不排除）+ **10 条衔接探针**
     （原 8 条 + 新增 `a3-21/a3-22`，原有行未改）。
   - A4：同一 10 条指令、各自 reset 的相同初始状态，base3/all10 分别运行；按 case id 配对
     真实 input tokens 与正确率，unknown 配对单列、真实零调用保留。
   - A5：scripted 仍仅作组件辅助证据，真实浏览器端到端归 ZCode。
2. **评测侧预算保护（新增 `evaluation_adapter/budget.py`）**
   - 付费调用必须 `--allow-paid-calls` + 显式 `--budget-cny` + 持久化 `--budget-ledger`；
     `--suite all` 付费调用直接拒绝，要求逐 suite；`--dry-run` 离线估算不发请求。
   - 每个 HTTP 请求前按“1.2 tokens/字符 + 750 输出 tokens”预留，usage 返回后按真实 token
     结算；缺失 usage 保留预留并计 unknown，绝不当 0；cache hit/miss 单独记录；估算始终用峰时
     list price，不会比账单更便宜。超限在请求前抛 `BudgetExceeded`，runner 以 `budget_stopped`
     停止并保留已执行证据。
   - 只读 `--check-balance` 核对真实余额；内部授权切片不作为可用现金。
3. **数据集冻结与补充**
   - `datasets/FROZEN.json` + `datasets/archive/*.original.jsonl`：original/frozen SHA256；
     唯一修改是 a3 追加 2 条通用衔接探针；新增 `semantic_probes.jsonl`（6 条 M1/M2 内部补充用例）。
   - `datasets/evidence_index.json`：M1 语义/隐式/安全、M2 跨域条件、M3 历史/说话人记忆等与
     冻结 case id 的索引；只是覆盖映射，通过/失败以真实运行为准。
4. **真实 baseline（contest + 真实 DeepSeek Flash + Mock 业务 + thinking disabled）**
   - 预检 2 次真实请求成功（a2 前 5 条；usage/messages 正常，慢路径 5.1–5.6s）。
   - 按顺序执行：`m6_a1` → `a2` → `a2_fault` → `a3` → `a4`；另跑 `semantic` 补充证据与
     `a5` scripted 组件（零成本）。未重复全量、未跑 ZCode 的浏览器端到端。
5. **报告与证据**
   - 原始证据：`reports/evaluation/s5/baseline/<suite>/`（cases、完整脱敏 messages ledger、
     metrics、run、budget），baseline 目录冻结不覆盖。
   - 聚合：`reports/evaluation/s5/baseline-summary/report.md|json`、`chart-data.json`、
     `analysis.md`、`core-issue-candidates.md`；元信息/价格/余额/预算在
     `reports/evaluation/s5/run-metadata.json`、`pricing-evidence.json`、`balance-observations.json`。

## 2. 真实结果（2026-12-06 baseline）

| 项目 | 结果（内部口径） |
| --- | --- |
| 模式/模型 | contest / `deepseek-flash`，thinking disabled，contest 超时 8s；Mock 业务 |
| M6/A1 | 30 轮（5 warmup + 25 test）+ 10 探针；第 10/15/30 轮 input=1543/1675/0（第 30 轮真实快路径零调用）；14–16 vs 28–30 窗口均值 1586.33 / 1991.67（+25.55%，官方 T0/T null）；后 25 轮最大 input=4521（第 29 轮路由全目录 26 tools / 15070 schema chars）；记忆探针 9/10 |
| A2 | 有序工具选择 47/50 = **94.00%**（位置级 94.92%）；整任务完成 46/50 = **92.00%**；跳过 0 |
| A2 故障 | 注入确认 9/10；独立用例完成 5/5=100%（独立步骤 5/5）；如实告知 9/10；数据集预期通过 9/10 |
| A3 | 快路径 12/12 零真实 LLM；时延 mean/p50/p95/max=0.62/0.37/1.70/2.04 ms；衔接探针 9/10=90%（失败 a3-22，未排除） |
| A4 | 配对 10/10、usage 全 known；base3/all10 配对 input 均值均 638.2（增幅 **0.00%**）；工具选择与任务完成均 100% vs 100%；这组指令被动态路由到相同域/schema 子集 |
| semantic（补充） | 整任务 3/6、工具选择 4/6；失败点为隐式表达/缺省地点，见 analysis |
| A5（辅助） | scripted 10/10，仅组件证据 |

失败/优化线索（全部保留，未删/未特判）：`m6-29`（全目录 schema 峰值+额外 music_search）、
`m6-34`（“那里的天气”澄清历史城市）、`a2-11`（额外 navigation_poi）、`a2-13`（自造 Mock
fixture 未返回结构化加油站）、`a2-21/a2-22/a2f-04`（cinema_movies vs cinema_showtimes）、
`a3-22`（回复正确但状态 clarify）、`sem-03/sem-04/sem-06`（隐式表达/缺省地点）。
核心候选的失败 case、脱敏实际结果与最小复现已整理在
`reports/evaluation/s5/baseline-summary/core-issue-candidates.md`，交负责人转 Codex；
DSH **未跨归属修改核心**。

## 3. 预算、价格与真实余额

- 官方价格核实（2026-12-06，`https://api-docs.deepseek.com/quick_start/pricing`）：
  `deepseek-flash` 峰时 input cache-miss $0.30/M、output $1.20/M，谷时更低、cache hit $0.006/M；
  评测守卫按 $→7.4 保守换算 CNY（input 2.22、output 8.88 元/M），cache 折扣不用于降低预留。
- 真实余额（只读 `/user/balance`）：10:15 **11.79** CNY → 10:24 **9.65**（此前 DSH 未付费调用，
  观察到的 2.14 元下降应来自共享切片其他活动，需总控从控制台核对）→ 预检后 9.63 → baseline 后
  **9.31** → 10:52（DSH 已停止付费调用）**8.75**（其他授权切片继续消耗，非 DSH）。
- 内部授权切片 DSH 16 / ZCode 4 / Codex 0（合计不超原 20，非平台硬限额）；由于**真实余额低于
  内部切片**，本轮采用余额感知方案：预检账本 cap 7 CNY（2 次请求，估算 0.00272），baseline 账本
  cap 5 CNY（104 次请求，估算 **0.33659**，unknown usage 0），合计估算 **0.3393 元**，并给 ZCode
  的 4 元切片与缓冲留出余额。未充值、未换模型、未追加预算。
- 请求量 / Token 合计（**已按 `baseline-summary/statistical-audit.md` 核查修正**）：
  baseline 104 次调用（input 134,863 / output 4,189，cache hit/miss 32,000 / 102,863），
  预检 2 次（input 1,042 / output 46，cache hit/miss 512 / 530），**合计 106 次调用，
  input 135,905 / output 4,235 tokens**；unknown usage 0。不能把“合计 106 次请求”与
  “仅 baseline 的 token 合计”混写。实际账单以供应商控制台为准。
- **余额比较说明（修正）**：baseline 前后余额观察为 9.63 → 9.31，差 0.32 元；DSH baseline 估算
  0.3366 元（合计 0.3393 元），估算略高于观察差，且余额受共享账户其他切片与计费时点影响，
  **不能作为账单核验**，只说明预算守卫处于保守量级。
- 若余额接近上限：停止付费调用并报告负责人；不自动充值。跨切片借用需总控协调。
- 并发风险：观察到共享账户在 DSH 未调用期间减少，本轮已采用 5 CNY 余额感知上限；若其他切片
  继续消耗，请负责人协调后再决定是否继续任何后续付费复测。

## 4. 执行命令（脱敏，无密钥）

```powershell
$env:SSL_CERT_FILE = "<系统 CA bundle；本机 TLS 拦截代理需要，TLS 校验不关闭>"
# 离线预算/配置预检（不发请求）
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --dry-run
# 只读余额（不产生模型 token）
.venv\Scripts\python.exe -m evaluation_adapter --check-balance --mode contest --out-dir reports/evaluation/s5/preflight
# 少量真实预检（已执行，2 次调用）
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --allow-paid-calls `
  --budget-cny 7 --budget-ledger reports/evaluation/s5/budget-ledger.json `
  --max-cases 5 --out-dir reports/evaluation/s5/preflight/a2
# baseline 逐 suite（已执行；不要用 --suite all --allow-paid-calls）
foreach ($suite in 'm6_a1','a2','a2_fault','a3','a4','semantic') {
  .venv\Scripts\python.exe -m evaluation_adapter --suite $suite --mode contest --allow-paid-calls `
    --budget-cny 5 --budget-ledger reports/evaluation/s5/budget-ledger-baseline.json `
    --out-dir "reports/evaluation/s5/baseline/$suite"
}
.venv\Scripts\python.exe -m evaluation_adapter --suite a5 --mode dev --out-dir reports/evaluation/s5/baseline/a5
# 聚合报告
.venv\Scripts\python.exe -m evaluation_adapter.s5_report --runs-root reports/evaluation/s5/baseline `
  --out reports/evaluation/s5/baseline-summary --label baseline `
  --budget-ledger reports/evaluation/s5/budget-ledger-baseline.json `
  --balance reports/evaluation/s5/balance-observations.json
```

### 4.1 最终集成后量化复测方案（现在**不执行**，等待总控三方集成）

总控完成集成、负责人给定**最终合成 SHA** 后启动；当前 `ef8c904` 是 baseline 产品 SHA，不能拿旧分支
冒充最终集成复测。

- **检出与冻结**：基于最终合成 SHA 检出独立测试工作区/分支；使用同一
  `evaluation_adapter/datasets/FROZEN.json` 与哈希，不修改冻结数据集；若被迫新增用例，另立
  `frozen-v2` 并同时保留本版结果，不得改旧 expectation。
- **目录与预算**：输出到 `reports/evaluation/s5/retest-<UTC-date>/<suite>/`，使用**独立**
  `reports/evaluation/s5/budget-ledger-retest.json`；先只读余额检查 + `--dry-run` + 2 次内
  预检；cap 取 min(剩余内部授权、余额感知上限、负责人本轮批准)，不得复用 baseline 账本，
  不得覆盖 baseline 目录与失败证据。若余额不足/连续异常，停止并报告；不充值、不换模型。
- **执行顺序与要求**：
  1. `m6_a1`：完整 40 行（**30 轮 + 10 记忆探针**），禁止孤立重放第 29 轮；报告完整
     token curve、第 10/15/30 轮、窗口、零调用/unknown、探针失败；对比第 29 轮 schema 峰值
     是否因路由修复下降。
  2. `a2`：先 `--case-ids a2-13,a2-21,a2-22` 做受影响最小验证，再跑**完整 50 条**得到可比
     指标；重点确认 a2-13 返回结构化 Mock 加油站、cinema 描述修复是否影响
     movies/showtimes 选择；继续分开报告有序工具选择与整任务完成。
  3. `a2_fault`：完整 10 条；重点 a2f-04 注入是否被实际确认（依赖 cinema 选择），
     分开报告注入确认/如实告知/独立步骤完成。
  4. `a3`：完整 12 条快路径 + 10 条衔接探针；验证零真实 LLM、时延分布与记忆衔接未回退，
     失败不排除。
  5. `a4`：完整 10 条在 base3/all10 各跑一次（同初始状态、配对 case id）；路由/schema 改动
     可能改变 token，报告配对增幅、未知样本与正确率。
  6. `semantic`：完整 6 条；**保留** baseline 的 sem-03/04/06 旧失败结果；若新安全策略使
     行为改变，记录策略差异，不删除旧证据、不改冻结期望；新增用例另立文件并标注。
  7. `a5`：scripted 组件可零成本复跑，仅辅助，不作为端到端成绩。
- **对比交付**：baseline vs retest 同表对比（指标、失败 case、token/费用、产品 SHA 差异）；
  真实失败仍保留；报告注明“内部自测，不是官方评分”，T0/T/T2 仍 null。

## 5. 测试与 CI

- 本分支新增 `tests/v3/test_backend_s5_metrics.py`：M6 原始轮号、A2 拆分、A2 故障独立完成、
  A3 10 探针/失败不排除、A4 配对与 unknown、预算预留/结算/超限阻断、缺失 usage 不当 0、
  数据集冻结/archive 哈希、evidence_index 引用、A3 10 探针、entrypoint 付费拒绝、s5_report 聚合等。
- S5 补充修复新增 `tests/v3/test_backend_s5_mock_business.py`（16 项）：通用地标/城市解析、
  地标与当前定位 Mock 结果、扩展数据覆盖、显式 Mock 标注、live 天气参数不变、反硬编码、
  cinema 描述区分、a2-13 运行时端到端离线重放。
- 本地 `pytest -q` 全量 **562 通过**（1 warning，均为既有非付费测试）；CI 以 dev 模式运行，
  不会产生付费调用。补充修复后的最终 CI 结果见文末 §8。
- 未真实调用：所有单元/回归测试只使用本地 Mock/替身或冻结证据。

## 6. 未完成 / 待决 / 风险

1. **真实余额低于内部授权**：11.79→9.65 CNY 的共享消耗需总控核对；DSH 已限制到 5 CNY 余额感知
   上限，实际花费约 0.34 元。若 ZCode 4 元切片需同时使用，请负责人确认剩余规划。
2. **Codex 真实 API 配额 0**：`core-issue-candidates.md` 中的核心候选优先静态审查；如需真实
   最小复测，请负责人从共享预算协调，DSH 已提供 `--case-ids` 最小重放命令与原始证据。
3. **A2 电影工具语义 / 隐式表达 / M6 第 29 轮全目录 schema / M3 指代澄清 / reply 状态分类**
   属核心 prompt/路由/工具描述候选，DSH 未改核心；是否修复及修复后是否用同一冻结数据集复测，
   由负责人/Codex 决定，复测必须写入独立 `retest-<date>/` 目录。
4. **a2-13 自造 Mock 加油站 fixture**：已在 D-013 离线修复（通用地标→城市解析 + 数据覆盖），
   见 §9；baseline 失败证据保留，待最终集成 SHA 后按 §4.1 复测确认。
5. **官方阈值/题库/统计窗口仍未知**：T0/T/T2 全部 null；M6/A1 的窗口差异仅内部观察，不判断达标；
   A4 增幅 0% 是本组指令的实测（动态路由到相同域），不代表所有指令均无增幅（m6-29 反例）。
6. 未进行 ZCode 负责的浏览器端到端、未跑批量付费正式评测、未进入 S6 正式交付、未提交比赛、
   未合并/改 main。S4 已验证可运行版本仍为今日交付兜底。

## 7. 关键证据路径

| 内容 | 路径 |
| --- | --- |
| 基线原始证据（不可覆盖） | `reports/evaluation/s5/baseline/{m6_a1,a2,a2_fault,a3,a4,semantic,a5}/` |
| 聚合报告/图表/分析 | `reports/evaluation/s5/baseline-summary/` |
| 运行元信息/价格/余额 | `reports/evaluation/s5/run-metadata.json`、`pricing-evidence.json`、`balance-observations.json` |
| 预算账本（预检/baseline） | `reports/evaluation/s5/budget-ledger.json`、`budget-ledger-baseline.json` |
| 冻结数据集与散列 | `evaluation_adapter/datasets/FROZEN.json`、`archive/`、`evidence_index.json` |
| 核心缺陷候选 | `reports/evaluation/s5/baseline-summary/core-issue-candidates.md` |
| 评测工具与测试 | `evaluation_adapter/budget.py`、`runner.py`、`s5_report.py`、`tests/v3/test_backend_s5_metrics.py` |

## 8. 最终提交与 CI 信息

- 主实现提交：`aea0371cd1c4570f7f5606fed4e03bbdc04cb1a9`
  （统计口径修复、预算守卫、冻结数据集、真实 baseline 及证据）。
- 数据集哈希口径修复提交：`862dd7a5e9d5218d32809cbdb7942bf1f6cca490`
  （CRLF/LF 归一化哈希；首次 CI run 47599905130 因 Windows CRLF 哈希不匹配失败，修复后通过；
  该失败记录保留，不隐藏）。
- 后续文档/余额提交：`9e9bcbc2ec0b85a22c5723285d1ad0fd7eb8c8a1`
  （本交接最终 SHA 与 CI、余额观察；doc-only，无付费调用）。
- PR：[#33](https://github.com/RootTuring0524/DriveMind/pull/33)，目标 `rebuild/v3`，**未合并**。
- CI：hash 修复提交成功 run
  [47600224737](https://github.com/RootTuring0524/DriveMind/actions/runs/47600224737)
  / [47600221514](https://github.com/RootTuring0524/DriveMind/actions/runs/47600221514)；
  最终分支头 `9e9bcbc` 成功 run
  [47600426177](https://github.com/RootTuring0524/DriveMind/actions/runs/47600426177)
  / [47600423367](https://github.com/RootTuring0524/DriveMind/actions/runs/47600423367)。
  首次 CI run 47599905130 曾因 Windows CRLF 哈希不匹配失败，已修复并保留记录。
- S5 后端专项补充修复提交（D-013~D-015，离线、无真实调用）：
  `6ad298ffd83bef7a9dea4e369a85713ab167337a`；CI 成功 run
  [47602362013](https://github.com/RootTuring0524/DriveMind/actions/runs/47602362013)
  / [47602358611](https://github.com/RootTuring0524/DriveMind/actions/runs/47602358611)。
- 本地 `pytest -q` **562 通过**（1 warning，均为既有非付费测试）。
- 边界：本补充轮按 D-013~D-015 只修改 DSH 授权的 Mock 业务文件（`drivemind/services/` 的
  fixtures/weather/dining/energy/cinema 与自造 data），未改核心规划/公共配置/前端；未改 `main`、
  未合并、未进入 S6、未提交比赛；S4 可运行版本仍是今日交付兜底。

## 9. S5 后端专项补充修复（D-013 ~ D-015，离线，未发起真实付费复测）

### 9.1 D-013：通用地标与城市解析（修复 a2-13 类问题）

- 新增 `drivemind/services/fixtures.py::resolve_query_city()` 与
  `drivemind/services/data/landmarks.json`（58 个通用地标、覆盖 14 城）；规则：显式城市优先，
  其次查询中的城市名/通用地标，再次 `附近/当前/本地/current` 等通用表达使用模拟当前位置，
  未知地标不猜城市，显式未知城市不静默兜底。
- 燃油、餐饮 Mock 分支在地标 `near`/`keywords` 缺少城市时解析城市并返回结构化结果；
  充电 Mock 同用解析器；实现是通用规则，未针对评测句硬编码（有反硬编码测试）。
- 离线验证：`tests/v3/test_backend_s5_mock_business.py` 16 项通过；包含用 baseline 实际
  plan（`energy_fuel_search(near=人民广场, sort_by=distance)`）离线重放到 runtime 的用例，
  证明会返回结构化模拟加油站、显式 `模拟地标` 标注且来源 mock。**未重新调用真实 API**；
  baseline 中 a2-13 的真实失败证据保持不变，待最终集成 SHA 后按 §4.1 复测。

### 9.2 D-013：contest 模拟当前位置与业务数据覆盖

- Mock 当前位置单一来源：`fixtures.CURRENT_CITY` / `mock_current_city()` /
  `resolve_query_city()`；本轮接口约定供 Codex 在需要时复用，**DSH 未改核心**
  （`drivemind/core/`、`config.py`、`services/model.py` 均未动）。
- 仅 Mock/contest 业务分支使用：燃油/餐饮/充电/天气在无城市且包含 `附近/当前/本地/current`
  等通用表达时解析为模拟当前位置，并在结果文本显式标注“模拟当前位置/模拟地标”；**live 真实
  路径不调用解析器**（天气 live 回归测试确认 provider 参数原样保留、无 Mock 位置混入）。
- 自造数据覆盖扩到 `cities.json` 的 14 城：`dining.json` 33 行、`fuel.json` 28 行、新增
  `weather.json`（14 城，原 6 城数值保持）、`landmarks.json` 58 条；明确“自造 Mock、非官方
  数据、非真实服务”。
- 与 Codex 的协调：模拟位置策略以 `fixtures.mock_current_city()` 为单一来源；若核心需要展示
  或记录模拟位置，请 import 该函数而不是另建常量；Core 真实定位路径不得使用。该约定写入
  本交接与 PR 说明，供集成评审确认。

### 9.3 电影工具描述单一文件归属（独立专项）

- 只改 `drivemind/services/cinema.py` 中 `cinema_movies` / `cinema_showtimes` 的描述：
  movies 用于“有哪些影片/影片资料”，showtimes 用于“影院场次/排片/时间”。
- 归属约定：`drivemind/services/cinema.py`（DSH S3 作者）为 Mock 电影业务与工具描述的单一
  文件；`drivemind/services/model.py` 的系统 prompt 仍归 Codex。**两者不重叠**；本轮未改
  `model.py`。请 Codex 在集成评审确认；若 Codex 更倾向在 prompt 层解决，可回退 cinema.py
  描述改动，避免双改冲突。
- 真实效果需复测确认（本轮无真实调用）；baseline a2-21/22/a2f-04 的失败证据保留。

### 9.4 统计核查与 baseline 保留

- 新增 `reports/evaluation/s5/baseline-summary/statistical-audit.md`：离线核对 case ID、
  调用量、逐层 token 合计、失败集合、A2 分子分母、M6 checkpoints/探针、余额观察，**41/41 通过**。
- 已修正的可确认文字差异：请求/Token 合计口径（baseline 104 + 预检 2 = 106；合计 input
  135,905 / output 4,235）、余额比较描述（估算 0.3393 元 vs 观察差 0.32 元，不能当账单）、
  A4 两个 token 口径（有调用样本 1063.67 vs 配对含零调用 638.2）。
- baseline 原始 `cases-*/ledger-*/budget-*` 与失败证据未改写；仅派生 summary/report 与分析
  文档更新；baseline 目录继续只读。

总控集成补注：D-014 实为噪声语境下适度降音量，D-015 实为历史地点指代，均归核心；上述编号按负责人授权纠正。核心统一调用 mock_current_city()，电影工具业务描述与模型规划提示归属独立，保留两方改动。原始冻结证据未改。
