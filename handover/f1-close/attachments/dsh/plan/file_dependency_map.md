# 后续修改文件、模块依赖与阶段顺序（F1 规划）

> 本文件是规划，不是本轮已修改清单。F1 没有修改下列产品/共享文件。
> 所有正式修改必须在 F1 公共契约冻结、总控授权、创建正式业务分支后进行。

## 1. 文件所有权边界（按 TEAM/F1）

| 区域 | 主责 | DSH 本轮/未来权限 |
| --- | --- | --- |
| `drivemind/contracts.py`、`frontend/src/v3/contracts.ts`、`core/runtime|executor|registry`、`api.py`、`assembly.py` | Codex | 只读；提交字段反馈/建议，不直接改 |
| `drivemind/services/base_tools.py`（车控/天气/音乐基础） | 业务/DSH 相关 | 未来需与 Codex 确认；车控字段依赖契约；不要跨 owner 直接改 |
| `drivemind/services/weather/navigation/dining/energy/cinema/parking/trip/manual.py` | DSH W04/W05/W12 | 未来 DSH 业务分支；领域内修改 |
| `drivemind/services/amap.py`、`common.py`、`fixtures.py` | DSH 业务适配 | 可扩展但需保持公共 API 兼容；路线/字段接口先与 Codex 对齐 |
| `drivemind/core/memory.py`/`recovery.py` 的字段白名单 | Codex 核心 | DSH 提字段需求；不直接跨改 |
| `frontend/src/v3/*`、`frontend/tests/v3/*` | ZCode | DSH 只提接口/数据需求 |
| `evaluation_adapter/*`（datasets/runner/report） | DSH W15（新增评测） | 不改现有冻结数据/旧报告；新数据集/新 suite 文件由 DSH 先草稿，共享 runner 改动需 Codex/总控评审 |
| `management/final_v4/*` | 总控 | 只读；本准备产物交总控审查 |

## 2. 模块依赖图（目标）

```
contracts.py (Codex)
  ├─ Vehicle 扩展 / Provenance / ErrorInfo
  ├─ RouteLeg / EnergyEstimate / ChargingCandidate / JourneyPlan/Request
  ├─ ScenarioEvent/Rule / TaskRecord / ActionPolicy / Confirmation
  │
core/state.py (Codex) ── Vehicle 唯一状态 / Operation / commit
core/executor.py (Codex) ── typed tools / errors / condition / policy hook
core/runtime.py (Codex) ── session lock / draft / turn / event dispatch
core/memory.py/recovery.py (Codex) ── new fields/operation source/undo
  │
  ├─ services/base_tools.py (vehicle/weather/music) ← DSH domain
  ├─ services/weather.py (provenance/condition/forecast) ← DSH
  ├─ services/navigation.py (location/route/journey state) ← DSH
  ├─ services/dining.py / parking.py / cinema.py / manual.py ← DSH
  ├─ services/energy.py + new energy_journey service ← DSH W12
  ├─ services/trip.py (JourneyPlan integration) ← DSH W12
  ├─ services/amap.py/common.py/fixtures.py (data source/route adapter) ← DSH
  │
  ├─ api.py (Codex) ── /turn + /vehicle/initial/events/tasks (按契约)
  ├─ frontend (ZCode) ── vehicle/energy/journey/task UI + stable IDs
  └─ evaluation_adapter (DSH W15) ── old regression + new suites/metrics
```

## 3. 预计文件修改清单（F2/F3，按依赖顺序）

### 3.1 F2-A：Codex 核心契约（先冻结）

| 文件 | 改动 | 依赖 |
| --- | --- | --- |
| `drivemind/contracts.py` | Vehicle 扩展、Provenance/ErrorInfo、Route/Energy/Journey/Event/Task 最小类型 | 字段反馈冻结 |
| `frontend/src/v3/contracts.ts` | 由生成脚本生成，不手写 | contracts |
| `core/state.py` | 新字段/Operation source/undoable；同一状态/事务 | contracts |
| `core/executor.py` | typed errors/unknown；确认/策略 hook；不能绕过 | contracts |
| `core/runtime.py` | 初始状态/事件入口/任务编排的最小纵向 | contracts |
| `core/memory.py`/`recovery.py` | 字段/状态/来源扩展 | contracts |
| `api.py`/`assembly.py` | `/vehicle`/events/tasks 最小接口；兼容 `/turn` | runtime |
| `scripts/generate-v3-contract.py` | 生成/check | contracts |

### 3.2 F2-B：DSH 业务（在核心契约版本上）

| 文件 | 改动 | 依赖/风险 |
| --- | --- | --- |
| `services/base_tools.py` | 主副驾/AC/风量/座椅/车窗/氛围灯/播放工具；所有写走 update_vehicle | Vehicle 契约；Codex 核心 |
| `services/weather.py` | Provenance/观测时间/有效期/雾雷等条件/预报入口（如 provider）；未知处理 | contracts/ToolResult；不可改变旧 weather 字段兼容 |
| `services/navigation.py` | LocationSource、同名消歧、RouteLeg、持续 journey 状态 | contracts；amap adapter |
| `services/dining.py`/`parking.py`/`cinema.py`/`manual.py` | 类型化 candidate/unknown/TTL/坐标/状态；不做真实交易 | contracts |
| `services/energy.py` | 从站点搜索扩展为补能候选：availability/power/price unknown、候选/评分 | Vehicle/Energy/Route contracts |
| new `services/energy_journey.py`（建议） | 能源纯函数、候选评分、行程计划器/事件事实计算 | contract/RouteLeg；不调真实 API in tests |
| `services/trip.py` | 移除固定09:00；接入 JourneyRequest/Plan；多停靠/顺序/时间/能源/补能/动态重规划 | energy_journey + navigation |
| `services/amap.py`/`common.py`/`fixtures.py` | 路线/字段适配、坐标/来源/时效；保留 mock transport | provider 未知字段策略 |
| `services/extension_domains.py` | 注册新工具/domain，只加必要 | registry 契约 |
| `tests/v3/test_v4_*.py` | 上述域的单元/集成/边界/未知/安全 | 旧回归全部继续过 |

### 3.3 F3（并行/交叉）：评测/UI/主动任务

| 文件/区域 | 改动 | 依赖/owner |
| --- | --- | --- |
| `evaluation_adapter/datasets/v4_*.jsonl` 新增 | 新用例/留出集/能源/事件/权限；旧冻结只读 | DSH W15；不能覆盖旧 |
| `evaluation_adapter/runner.py`/`report.py` | 新 suite/metrics/分层统计/unknown 分母；旧 suite 兼容 | DSH/Codex 评审 |
| `frontend/src/v3/*` | 车辆能源/任务中心/地图/卡片/确认 UI；不本地第二状态 | ZCode；Codex API |
| `frontend/tests/v3/*` | 浏览器/Windows A5、地图、语音、任务 UI | ZCode |
| 事件/任务后端 | Codex W10/W11/W13；DSH 提供业务事件事实/规则测试 | contracts；不允许业务直接写状态 |
| `handover/*` | 实际 SHA/CI/证据/未测 | 总控 |

## 4. 实施顺序（严格依赖）

```
G1 F1 契约冻结/候选 CI
  ↓
正式分支创建（feature/v4-core, feature/v4-services, feature/v4-cockpit）
  ↓
F2-A Codex 核心: Vehicle/Operation/initial state/errors/execution
  ↓
F2-B DSH 业务: vehicle tools → weather provenance → navigation/route → energy -> journey/trip
  ↓
F3-F4 事件/任务（Codex） + DSH 业务事实/测试 + ZCode UI 联调
  ↓
G2 原冻结回归（零费用/dev 先）→ G3 主动/能源纵向 → G4 A1–A5/新评测 → G5 实机/真实另授权
  ↓
最终 ZIP/PDF/视频（负责人，另阶段）
```

**不能提前/交叉的**：契约未冻结前不改 DSH 产品服务；事件/任务未定型前业务不得自行加事件写状态；
A4 旧数据不能直接当10域证明；A5 Windows 必须 ZCode 实际跑。

## 5. 互斥/冲突规避

- `contracts.py`、生成 TS、`core/*`、`api.py`、`assembly.py`：Codex 独占；DSH 只提交 patch 建议。
- `base_tools.py` 与 `tests` 可能双 owner：F1 审查时确定（建议 DSH 领域实现、Codex 审核心接口）。
- `evaluation_adapter/runner.py`：DSH 新增 suite 报告；不改旧语义；Codex/总控 review。
- 前端写权限 ZCode；DSH 不直接改 `frontend/src`。
- 数据 fixture 按域拆分；跨域数据（cinema 坐标/energy 候选）由 DSH 提供，ZCode 只消费生成类型。
- 任何共享文件冲突都先停止受影响部分，按 D-014 提选项。

## 6. 验证矩阵（每阶段）

| 阶段 | 必须命令/证据 | 通过定义 |
| --- | --- | --- |
| F1 契约候选 | pytest、contracts --check、frontend build、Chromium 原回归、离线证据 | 实际 CI 通过；不是旧 CI |
| F2 业务 | 旧 602 pytest 全过 + 新域单元/边界/未知 + 不调用真实 API | 旧回归不退化；新测试真实 |
| G2/G4 | 旧数据集/新数据集分别目录，报告 SHA/分母/失败 | 口径正确，失败保留 |
| G3 | 事件→proposal→确认→执行闭环；未确认不写；去重/恢复 | 安全/幂等 |
| G5 | Windows 干净目录/断网/真实 API 另授权/A5 全量 | 真实证据；官方未知 |

## 7. 依赖阻塞清单

- 契约字段未冻结 → 不能改 DSH 业务/生成 TS。
- 初始 Vehicle 读取接口未定 → CAR-15/前端阻塞。
- `source/observed_at/valid_until` 未定 → 天气/充电/停车未知/时效阻塞。
- Task/事件持久化未定 → 崩溃恢复/幂等验收阻塞。
- 真实 API 费用/合规未授权 → 只能 mock transport 离线。
- A4 新数据集需 owner 确认用例范围 → 新评测计划可先设计但代码/真实执行待授权。
- Windows/A5 需要 ZCode 环境和授权 → Linux 证据不能替代。
