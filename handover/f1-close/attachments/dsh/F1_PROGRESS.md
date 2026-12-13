# DSH F1 进展记录（本地，待总控审查）

记录时间：2026-12-13 12:xx（Asia/Shanghai）；所有内容未推送/未提交到远端。
阶段：F1 preparation only；未改产品/共享契约/冻结数据。

## 1. 实际核查

- 仓库/远端：`RootTuring0524/DriveMind`；`git ls-remote --heads origin integration/v4-final` =
  `b32fcb3931aca8c7895ef780a9e629a1f3172e6c`。
- 本地原工作树 `DSH`：branch `test/v3-final-correction-retest`，HEAD
  `bf1e84f8d40c6532c4c97e9ebc12a8027c306754`；审查前无改动，未覆盖。
- 新建 detached worktree `<本机目录>\Desktop\drivemind\v4-audit`，HEAD = V4 管理提交，
  `git status` clean；仅新增本目录 F1 准备文件。
- V4 相对 V3 产品源码无业务代码重写；新增管理/证据/CI 文件；因此十域审计针对实际 V3 源码。
- 读取：`management/final_v4/` 全部文件（含 task_state、DSH/CODEX/ZCODE tasks）、根
  REQUIREMENTS/ARCHITECTURE/HANDOVER、全部 services/core/contracts/api/config/amap、
  evaluation_adapter/datasets/FROZEN、历史报告/证据、十域 fixture 数量/字段。
- 未读取/打印/传输任何密钥；未调用 DeepSeek/高德/百炼；未探测余额/充值/换供应商。

## 2. 实际执行的零费用验证

```powershell
# 源码可写副本（不修改 v4-audit 源）运行
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
...python.exe -m pytest -q
# 实际：602 passed, 1 warning in 153.11s；证据 evidence/v4-baseline-pytest.log

# 独立算法草稿
...python.exe -m pytest -q management\final_v4\progress\DSH\algorithm\test_energy_journey.py
# 实际：30 passed in 0.49s；证据 evidence/offline-algorithm-pytest.log
```

- 没有真实模型/高德/百炼/浏览器云语音调用。
- `602 passed` 是 V3/V4 当前源码测试基线，不是官方成绩；不等于真实服务/Windows/A5 验收。
- 30 项算法测试覆盖正常/精确安全余量/低于余量/未知/候选硬约束/补能/时间冲突/事件等；
  证据见 `evidence/offline-algorithm-summary.json`。

## 3. 产物（全部本地）

- `README.md`：索引/结论/边界；
- `audit/source_inventory.md`、`audit/ten_domains.md`、`audit/issue_register.md`、
  `audit/issue_backlog_mapping.md`；
- `design/vehicle_state.md`、`design/energy_journey.md`、`design/proactive_scenarios.md`；
- `contract/feedback.md`、`contract/pr44_final_feedback.md`、`contract/pr44_probe.py`；
- `eval/historical_regression.md`、`eval/v4_evaluation_design.md`、`eval/a4_expanded_design.md`；
- `plan/file_dependency_map.md`、`plan/risks_decisions.md`；
- `algorithm/*.py`、`evidence/*`（含 PR #44 独立测试和契约探测）。

## 4. 关键发现（详情见各文件）

1. `Vehicle` 仅4字段；无 SOC/续航/行驻车/位置/主副驾独立温控；无初始车辆读取 API。
2. `trip.py` 固定09:00、live 忽略 days、无能源/补能/顺序/可选停靠/动态规划。
3. `energy.py` 是站点搜索，不是能源算法；高德缺 availability/power/price 时需 unknown。
4. A4 冻结10条全部 base3；`697.2/697.2、0.00%` 不能证明10域扩展经济性——重大评测缺陷。
5. sem-06 实际顺序正确但冻结结构编码导致假失败；sem-04 是 D-014 策略 vs 旧期望冲突；
   m6-29 是真实额外 search；均保留，不改冻结。
6. A1 官方 T0/T/T2 未知；A5 Linux 10/10 ≠ Windows 全量；历史费用/Token 未闭合。
7. 车辆/能源/事件/评测契约缺口已列给 Codex；未改 contracts.py。

## 5. 待决/阻塞（需总控/负责人/Codex）

- F1 公共契约冻结范围：Vehicle 字段/默认/兼容、Provenance/unknowns、Energy/Route/Journey/
  Event/Task/ActionPolicy、初始 Vehicle API、Condition/weather enum 兼容。
- A4-expanded 数据集/口径；sem-04 评分口径；sem-06 双轨；A5 Windows 全量范围。
- Task 持久化/崩溃恢复方案；真实 API/Windows 授权（F5 另批）。
- 本阶段完成后等待 F1 冻结和正式业务开发授权；不进入 F2/F3。

## 6. 声明

- 本目录内容尚未提交/推送；F1 候选按总控流程审查；
- 未改 main/product/contracts/frozen datasets；未生成正式比赛交付 ZIP/PDF/视频；未提交比赛（仅生成内部审查包）。

## 7. 本轮补充（2026-12-13 12:xx）

- 新增 87项→205项映射：`audit/issue_backlog_mapping.md`（87行逐条；18 RELATED、4 PARTIAL、
  6 NEW-CANDIDATE 等；不修改 task_state/BACKLOG；不把87与205相加）。
- 实际读取 PR #44 `candidate/f1-core` @ `7cfe7ac...`：
  - `drivemind/contracts_v4.py`、`core/state.py`、`core/scenarios.py`、`core/policy.py`、
    `scenario_api.py`、`handover/f1-core.md`、生成 TS、相关测试；
  - 独立零费用运行候选 Python：Windows 默认 locale **651 passed/3 failed**（3处测试
    `Path.read_text()` 使用 GBK 读 UTF-8，`UnicodeDecodeError`）；`PYTHONUTF8=1` 后
    **654 passed, 1 warning, 62.94s**。新发现：Windows UTF-8 测试可移植性问题，需修复。
  - 契约 probe：`required A,B via A,B` 接受、`via B,A` 拒绝（顺序隐式有效）；
    但 per-stop `arrive_by` 早于出发仍 accepted、`charging=unknown` 无 unknowns 仍 accepted、
    Journey 无 per-leg/充电字段/explanation；见 `contract/pr44_final_feedback.md`、
    `evidence/pr44-contract-probe.json`。
- 能源算法补充：新增多段累计、临界浮点、恰好到站、补能后下一段、未知功率/价格/空位、
  截止等号、候选去重等测试；现 **30 passed in 0.49s**；证据 JSON 更新为 v2。
- A4-expanded 设计：`eval/a4_expanded_design.md`（24条，A共享经济性/B扩展能力/C跨域；
  明确 base3 unsupported 不做不公平成功率分母；旧 A4 只读保留）。
- 完整审查包：`<本机目录>\Desktop\drivemind\DriveMind-V4-F1-DSH-Review-20261213.zip`
  （30 个内容文件 + FILE_MANIFEST + SHA256SUMS；ZIP 的最终字节 SHA256 见同名外部
  `.zip.sha256.txt`；含 30/602/654 实际日志、probe、图表、算法、映射、A4-expanded、契约反馈）。
\ No newline at end of file
