# F4 综合联调 DSH 交接

- 开发分支：`feature/v4-f4-services`
- 统一综合基线：`67373fb75f8c74044b0affde101b12eab97f6afe`
- 目标分支：`candidate/v4-integration`（待审查；未合并）
- 旧 `feature/v4-services` / `v4-services-dev` 工作树保留在 `8e02440`，未改写、未删除。
- 费用：零付费；未真实调用 DeepSeek/高德/百炼/票务/支付，未充值、未探测余额。
- 最新 HEAD / PR / CI：见最终交接消息和 PR。

## 1. 启动与基线核实

- 已 fetch/核实 `67373fb…` 实际存在且是 #45/#46/#47 的合并基线；
- `origin/feature/v4-f4-services`、`core`、`cockpit`、`candidate/v4-integration` 均为该基线；
- 新建独立 worktree 并切换到 `feature/v4-f4-services`；旧 `feature/v4-services` 保持未动；
- 读取了 BACKLOG、F1 close、F2 completion/core request、v4-core-round2 interfaces、Registry/Executor/Runtime/ScenarioHub/journey_change/BusinessFact 源码和 ZCode 座舱需求；
- 未修改共享 `contracts.py`/`contracts_v4.py`/`core/*`/`api.py`/`assembly.py`。

## 2. INT-01 车辆控制正式接入

代码：`drivemind/services/vehicle_controls.py`；注册：`extension_domains.py`。

- 已删除 `ControlTool` 独立 policy 来源；四个写工具 + `cabin_status` 全部通过 core `Registry.WriteAccess` 注册。
- 明确声明 ControlFields、`scenario="deny"`、`parked_only`、模拟乘员白名单和 `scenario_read`。
- 每个 handler 再按 `FIELD_SPEAKERS` 逐字段复检；混合请求原子拒绝，不只依赖工具级粗白名单。
- 实现可信 fast_match（温度、AC、风量、循环、座椅、车窗、氛围灯）；完整命令走 fast，未匹配不猜。
- 产品 turn 实测：成功执行、合法拒绝、参数越界、行驶限制、parked 通过、重复 request id 幂等、越权字段拒绝；见 `tests/v3/test_f4_services_integration.py`。
- 慢路径模型触发新写工具时的 **动作预览/确认映射** 仍需 Codex 在 `core/confirmations.py::target_value` 增加；DSH 未修改共享 core，当前明确 fast 路径可正常执行。

## 3. INT-02 DriveJourney 产品接线

代码：`drivemind/services/journey_adapter.py`。

- 从真实/模拟地点解析（同名候选显式澄清）、当前位置、导航路线适配（Amap/模拟）、补能候选、停靠/时间窗/能源 basis 构造 `JourneyRequest`。
- `plan_intent`：解析→路线预取→冻结 `JourneyPlan`→`ScenarioHub.set_journey`；无位置/无路线/缺能源返回 unknown，不伪造。
- `plan_edit`：复用旧 `plan_id`，`edit.request_id` 作为 `edit_id`，`expected_cursor`/旧 plan/另一条 edit 冲突显式拒绝；发布前由 core `fulfills` 校验终点、停靠、时间。
- live 模式没有真实 resolver/route source 时拒绝 mock，不把模拟路线冒充真实路线。
- 跨域 stop builder 支持餐饮/停车/POI/影院坐标；影院按 `arrival_by` 时间窗；缺坐标显式失败。
- 与 Codex 的统一接口、调用伪代码、`plan_id/edit_id` 规则见 `handover/f4-services-interfaces.md`。
- 仍待 Codex 在 Runtime/API 增加行程请求入口；DSH 未擅自新增业务 API。

## 4. INT-03 业务事实发布

代码：`drivemind/services/business_facts.py`。

- `publish_energy_fact`：低 SOC/安全余量/plan 结果 → `charge_required`/`sufficient`；带当前 vehicle revision、telemetry sequence、journey_id。
- `publish_navigation_fact`：`active`/`near_destination`/`arrived`，需要当前 journey + position + selected route。
- `publish_parking_fact`：仅显式可用空位字段的模拟快照可发布；真实 AMap 缺字段不生成。
- 事实顺序/来源/新鲜度/当前 basis 由 core `ScenarioHub.publish_fact` 复核；事实不直接授予 Vehicle 写权限。
- **真实主动任务闭环测试**：dev 规则预览→规则事件→低电事实→`hub.tick`→通知；见 `test_f4_services_integration.py::test_facts_publish_with_current_basis_and_trigger_task`。
- 冻结 `BusinessFact.kind` 只有 energy/navigation/parking；天气、行程延误、服务不可用/恢复以 `AdvisoryFact` 提供证据，不能伪装成现有 kind；正式扩展需 core 契约。

## 5. 剩余业务任务

- 车辆异常/手册：`vehicle_sim.py` 增加 fault codes；`vehicle_diagnostics.py` 提供模拟异常→mock 手文章节关联；`SimulatedVehicle` 支持注入/清除故障。无产品 API，需 Codex/ZCode 接线。
- 天气出行：`weather.travel_assessment` 只使用实际观测和有效期；`forecast_known` 始终为 false，`observation_covers_arrival` 单独表示观测有效期是否覆盖到达时段，二者不混同；超过有效期/无预报时明确 unknown，不编造预报。
- 跨域/影院：`journey_adapter.stop_from_item` / `cinema_stop_from_item`；餐饮/停车/影院坐标和时间窗可进入行程。
- 补能比较：候选过滤 + detour/cost/time/energy 排序；只有可用证据才可选；不需要补能时不因路边有站而停。
- 音乐：维持 mock 目录/版权/audio=none；没有新增未受控队列状态或真实音频。播放队列仍受冻结契约限制。
- 顺路餐饮/corridor 搜索：未实现 provider corridor 查询；只有坐标/停靠构造，不伪造顺路。
- 多日/跨午夜：trip mock 多日保留；live days/Journey 多日仍 partial。

## 6. 评测与证据

- 全量：**859 passed, 1 warning in 230.39s**（离线 dev/all10，writable mirror；日志 `reports/f4-services/full-pytest.txt`）。
- 新 F4 集成/剩余测试 10 个；核心/F1 定向 114 个；A4-expanded 15 个。
- A4-expanded F4 实际重跑：`reports/evaluation/v4/a4-expanded-f4/`；24 cases/48 records；base3 unsupported 15 不计失败；B/C all10 16/16；usage provider 0 / zero 8 / unknown 25；safety violations 0；旧 A4 数据未改。
- 详细量化报告：`reports/evaluation/v4/f4-services-report.md`。
- 首次失败/修复证据保留在 `reports/f4-services/first-failure-*.txt`；未把失败写成通过。
- 既有 F2 自测 `tests/v3/test_services_vehicle_v4.py` 的 helper 增加 parked callback（窗口工具现在正确声明 parked-only），这是 F4 产品行为同步，不是放宽产品校验。
- 旧 M1–M6、A1–A5、旧 A4、sem-04/sem-06 证据保留。

## 7. 最终剩余状态（所属 BACKLOG）

| ID | 状态 | 实际结果/余项 |
|---|---|---|
| CAR-01..06 | 完成 fast/product；确认映射待 core | 座舱四工具/字段级权限/产品 turn 成功；慢模型预览仍需 Codex target_value |
| CAR-07/08 | 未做 | 车门/天窗（P2） |
| CAR-09..13 | 部分 | `SimulatedVehicle` telemetry；无正式初始化/驾驶 API |
| CAR-14 | 部分 | 异常模拟+手册关联服务；无 API/UI |
| CAR-15 | 部分 | 无启动初始状态 API；`vehicle_status`/`cabin_status` 可读 |
| CAR-16 | 部分 | 统一 WriteAccess/Operation；恢复由 core 支持；需联调 |
| MAP-01 | 部分 | 来源字段/当前 telemetry；浏览器授权 ZCode |
| MAP-02/03/04 | 完成 | 来源/同名消歧/距离语义 |
| MAP-05/09 | 未完成 | 地图/POI UI（ZCode） |
| MAP-06/07 | 完成服务层 | JourneyPlan/ScenarioHub/重规划；API 入口待 Codex |
| MAP-08 | 保留 | CRS 冻结 |
| MAP-10 | 部分 | provider 失败/降级；前端重试未接 |
| BIZ-01/03/04/07/08 | 完成 | 天气 provenance/unknown，餐饮缺失字段，停车 unknown/不预约 |
| BIZ-02 | 部分 | 无预报；`travel_assessment` 诚实 unknown |
| BIZ-05/06 | 部分 | 停靠构造/跨域字段；无 corridor 编排 |
| MEDIA-01 | 保留 | 未改偏好搜索 |
| MEDIA-02/03 | 部分 | 目录/media_id；播放队列/当前曲目状态未新增 |
| MEDIA-04/05 | 未完成 | 无真实音频/TTS 优先级 |
| MEDIA-06 | 部分 | 影院坐标/时间窗/跨域 stop；无真实影院 |
| MEDIA-07 | 完成 | 模拟锁座不交易、幂等声明 |
| TRIP-01/02 | 完成 | 无固定 09:00；出发/到达/停留/时间窗 |
| TRIP-03 | 部分 | 固定/最近点排序；无无界 TSP/可选停靠优化 |
| TRIP-04/05/07 | 完成服务层 | 能源/补能/未知候选 |
| TRIP-06 | 部分 | detour/cost/time/energy 排序；真实费用 provider 不保证 |
| TRIP-08 | 部分 | mock 多日；live 跨午夜未完整 |
| TRIP-09/10 | 完成 | 手册来源/引用/无法回答 |
| TRIP-11 | 部分 | 异常+手册服务；无任务/UI 联动 |
| NEW-10/11 | 完成服务层 | 能源可达/补能候选；API 待 Codex |
| NEW-12/13 | 完成服务层 | 跨域 intent/自动重算适配器；API 待 Codex |
| NEW-20 | 部分 | 异常服务；任务闭环未接 |
| EVAL-01/02/03 | 保留 | 冻结历史不重测/不改预期 |
| EVAL-14/CAND-EVAL-01 | 完成新增 | A4-expanded 重新执行；旧 A4 保留 |
| EVAL-15/16/17/18/19/20 | 部分/未做 | Windows/真实付费/真实安全验收没做；离线证据保留 |
| CAND-CONTRACT-01/02/03 | 部分 | F4 core 有 BusinessFact/WriteAccess；天气/其他 kind 扩展未完成 |
| CAND-DIN-01/CIN-01/PAR-01/MAN-01 | 未完成/部分 | 真实商户/设施/价格等无可靠来源，不编造 |

## 8. 不修改/不声称

- 未修改 main、integration/v4-final，未自行合并；
- 未修改冻结评测数据/预期；
- 未真实付费运行、充值、换供应商；
- 未声称真实供应商验收、真实车控、真实续航预测、真实购票/支付；
- 未使用直接 grant 绕过正常用户授权；fast 路径是可信确定性命令及合法显式请求；
- 未新增未受控业务 API。

## 9. 交接文件

- `handover/f4-services-interfaces.md`：Codex API 接线/参数/错误/示例；
- `reports/evaluation/v4/f4-services-report.md`：量化评测；
- `reports/evaluation/v4/a4-expanded-f4/`：A4 实际证据；
- 最新 PR/CI/HEAD 见 PR 和最终回复。
