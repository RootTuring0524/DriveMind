# DriveMind V3 最终业务与评测整改交接（DSH / B 组）

- 开发分支：`fix/v3-final-services-eval`（统一基线 `541b953ac979456e1874885c8878d7e3ac42a51e`）
- PR 目标：`integration/v3-final-correction`
- 角色：B 组业务服务、评测适配、评测 README、评分矩阵、自有测试与证据；
  **未改核心/UI/启动代码，未重新付费评测/充值，未改 main，未自行合并，未提比赛**
- 状态：离线修复与测试完成，等待总控合成 CI；真实量化复测按任务书在集成后另行执行

## 1. 本轮修改范围

仅修改 DSH 归属文件：

- `drivemind/services/fixtures.py`：显式城市 + 地标/泛附近提示的通用解析；
  城市与地标冲突时返回 `conflict`，不静默放宽过滤。
- `drivemind/services/energy.py`：加油/充电 Mock 查询在已知地标+显式城市时按城市级
  fixture 返回；地标冲突返回空结果+明确澄清，不返回不相关地点。
- `drivemind/services/dining.py`：同一解析规则；避免将地标文本当 Mock 地址子串。
- `drivemind/services/navigation.py`：live 导航没有可靠实时位置时要求明确出发地，
  不再把城市中心伪装当前定位；返回 `origin_required` 明确降级信息。
- `drivemind/services/trip.py`：live 行程基于真实 AMap POI 与真实驾车路线；到达时刻、
  停留时长由代码计算/估算；缺少起点/终点、服务失败、缺失停留点均明确标注，不编造。
- `drivemind/services/manual.py`：手册文本明确“自造模拟车辆手册资料，非厂商官方手册”。
- `evaluation_adapter/README.md`：最短可复现的 Python/JSONL/套件命令；删除无预算的
  付费示例；明确预算、Token/LLM、三类故障和真实/模拟边界。
- `evaluation_adapter/ACCEPTANCE_MATRIX.md`：M1–M6/A1–A5 100 分结构逐子项矩阵。
- `tests/v3/test_backend_final_correction.py`：本轮 12 项离线回归。
- 必要更新 `tests/v3/test_backend_s3_nav_energy_parking.py`、
  `tests/v3/test_backend_s5_mock_business.py` 以反映“真实位置需明确出发地”和
  “城市+冲突地标澄清”的新验收语义。

未改冻结数据集、冻结预期、旧 `reports/evaluation/s5/` 证据；`sem-04/06` 旧失败保留。

## 2. 离线测试与修复结果

```powershell
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
.venv\Scripts\python.exe -m pytest -q
```

- **603 passed, 1 既有 warning**（原 590 + 本轮新增/调整 13 项）；日志：
  `reports/evaluation/final-correction/offline/pytest-full.txt`。
- 新增 `test_backend_final_correction.py` 12 项全过；相关服务测试 118 项全过。
- 未使用任何真实模型/高德/百炼付费调用；测试均为离线/MockTransport。

### 2.1 a2-13 修复（离线实测）

输入：`energy_fuel_search(city=上海, near=人民广场, sort_by=distance, limit=5)`

- 修复前：`status=success`、`items=[]`、失败原因 `no structured items`。
- 修复后：`fuel-sh-01/02/03` 三条结构化结果，距离 850/1600/3200m 升序，`source=mock`，
  文本含“模拟地标：人民广场（上海）”，不再 `no structured items`。
- 冲突输入：`city=北京, near=人民广场` → 空 items，文本明确“地标属于上海，与指定城市
  北京冲突，请确认城市或地标”，不返回北京不相关地点。
- 充电/餐饮使用同一解析；对应测试通过。
- **注意：这是离线工具级修复；完整 A2 真实量化复测须等总控集成后另行执行，旧 S5 分数不作新版本成绩。**

### 2.2 真实行程规划（离线 MockTransport）

- live 输入：`origin=上海站, destination=外滩, city=上海`。
- 实际：调用真实 AMap POI 检索与真实驾车路线；返回 `source=real`；到达/停留为代码估算；
  无真实起点时 `trip_origin_required` 失败，不伪造当前定位；目的地缺失/路线不可用/停靠点
  缺失均明确标注；不生成虚构 POI/路线。
- 证据：`tests/v3/test_backend_final_correction.py` 中 `test_live_trip_*`。

### 2.3 真实高德/百炼服务审计

- 天气、POI、餐饮、加油/充电/停车、导航：已有 live 适配器 + `with_amap` 降级；
  失败时返回 labelled mock/degraded 或显式空结果；`degraded` 天气不作为条件依据
  （`drivemind/core/executor.py`）。
- 百炼 ASR/TTS：现有 32 项语音测试通过；S4 有真实云语音人工试听/云证据；本轮**未新增**
  真实调用，未改供应商/模型/采样率。
- 无有效密钥不冒充真模型；本轮使用负责人本地 `.env` 仅做离线/本地配置检查，未读取/打印值。
- 音乐、影片、车辆保持 Mock；车辆手册文本已明确模拟资料。

### 2.4 评测适配层审计（离线）

`drivemind.evaluate` 7 行 JSONL（3 条故障注入）：

- 6 轮：`success=3, failed=3, fast=2, slow=4`；
- `llm_calls=0`（dev 本地规划，无外部请求），`input/output tokens=null`（无供应商 usage，
  不是 0）；fast 轮实际 usage 为 0/0/0；
- 三条故障：`tool_failure`、`model_timeout`、`model_error` 均失败并可按注入/错误区分；
- 有序 `actual_calls`、`reply`、`usage`、`outcomes.injected` 均可见。
- 证据：`reports/evaluation/final-correction/offline/adapter-answers.jsonl`、
  `adapter-summary.json`、`adapter-audit.json`、`adapter-run.txt`；既有测试
  `tests/v3/test_backend_s3_evaluate.py` 覆盖 query→reply、有序调用、Token/LLM、三类故障、
  同会话与 reset。
- 评测 README 已改为最短可复现命令；付费命令必须显式预算账本，禁止无预算
  `--suite all --allow-paid-calls`。
- 内部套件 CLI 离线自检：`--suite a2_fault --mode dev` 实际返回 `[blocked]`
  （cases=10, passed=6, rate=None, planner=mock），如实标 blocked，不把替身当真实量化；
  证据 `reports/evaluation/final-correction/offline/a2-fault-dev.txt` 与 `a2-fault-dev/report.md`。

## 3. 评分矩阵

- 路径：`evaluation_adapter/ACCEPTANCE_MATRIX.md`
- 覆盖 M1–M6/A1–A5 全部 100 分结构的逐子项：输入、预期、实际结果、证据路径、状态。
- 状态区分：旧证据、离线修复、部分、待集成真实复测、官方阈值未知；**不自行给官方分数，
  不称满分**。
- 关键旧量化实际值：M6/A1 40/40、记忆 10/10；A2 50/50 工具、49/50 任务、故障 10/10、
  独立 5/5；A3 12/12 零 LLM、mean 0.301ms、衔接 10/10；A4 0%/100%/100%；
  全部属于 S5 产品 `9521a69`，不是最终集成版本重测。
- A1 官方 T0/T/T2 未知；15/30 内部窗口只报绝对差，不称 15% 必达。

## 4. 未测项/等待集成

- 真实量化复测：未执行；等总控合成 CI 通过后，在既有预算/余额/无并发条件下另起新目录，
  使用同一冻结集执行完整或明确部分复测；旧证据不动。
- 真实高德/百炼少量必要探针：未执行；等集成后按预算另行批准。
- A5 最终浏览器 10 例、M1–M5 最终真实页面：归 ZCode 最终实机验收；本交接不冒充。
- 官方题库/阈值/窗口未知；所有矩阵状态已标注 `UNKNOWN-官方`。
- 本轮未更新 PDF、未改 main、无付费调用/充值/密钥进入 Git。

## 5. 复现命令

```powershell
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
.venv\Scripts\python.exe -m pytest -q

# 评测适配层离线 query→reply / 故障
.venv\Scripts\python.exe -m drivemind.evaluate --mode dev --catalog all10 `
  --input reports/evaluation/final-correction/offline/adapter-turns.jsonl `
  --output reports/evaluation/final-correction/offline/adapter-answers.jsonl `
  --summary reports/evaluation/final-correction/offline/adapter-summary.json `
  --ledger reports/evaluation/final-correction/offline/adapter-ledger.jsonl
# 预期退出码 1：3 条故意注入故障；检查 answers/summary，而不是把失败隐藏
```

## 6. 提交 PR / CI

- PR：[#41](https://github.com/RootTuring0524/DriveMind/pull/41)，目标 `integration/v3-final-correction`；
  `state=open`、`mergeable_state=clean`，**未合并**
- 提交 SHA：`7c4a3374bc654da3f0848f05aa0e642df84955e2`（PR head）
- CI：成功 run
  [47641590206](https://github.com/RootTuring0524/DriveMind/actions/runs/47641590206) /
  [47641570329](https://github.com/RootTuring0524/DriveMind/actions/runs/47641570329)
- 本文件提交后的最终分支头/CI 以 PR #41 当前 head 为准；真实量化复测仍须等总控合成后另行执行。
