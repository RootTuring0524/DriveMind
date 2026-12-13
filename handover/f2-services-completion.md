# F2/F3 DSH 正式开发交接：车辆仿真、十域业务、DriveJourney、量化评测

- 开发分支：`feature/v4-services`
- 目标集成分支：`integration/v4-final`（本 PR 只评审，不合并 main）
- F1 冻结基线：`689ca94814fab08773be05c1415ffb6a7820953e`
- 本文件对应代码提交/PR/CI：见最终交接消息（提交后不再改写本文件；PR 描述同步）
- 费用：本轮零付费。未调用真实 DeepSeek / 高德 / 百炼 / 可充值云语音；未探测余额、未充值、未执行真实交易。
- 数据真实性：mock 全部自造并显式标注；live 仅用 `httpx.MockTransport`/测试替身验证协议，不把 provider 未返回的字段写成事实。

## 1. 启动门禁（已完成）

- `handover/f1-close/contract.md`、`matrix.md`、`decisions.md`、`checks.md`、`a4-expanded-audit.json` 已读；
- `integration/v4-final`、`feature/v4-core`、`feature/v4-services`、`feature/v4-cockpit` 均以 `689ca94…` 为冻结基线；
- 冻结 F1 的 CI 已成功（Runs `49076371614`、`49076369664`、`49076367510`、`49076149231`）；
- PR #44 合入候选 `92935790e7badbef5e9ef44e82cc03efd7210a59`，merge commit `d52dfc0b7719b20bce80ba6c29c702e7ea207add`；不等于管理基线 `689ca94…`，未混用；
- 仅在既有授权 `feature/v4-services` 开发，未创建未获准分支、未修改 main。

## 2. 交付文件

### 2.1 主责（root/DSH）

| 文件 | 内容 |
| --- | --- |
| `drivemind/services/journey.py` | 冻结 `JourneyPlan`/`JourneyLeg`/`JourneyStop`/`JourneyCandidate`/`ChargingCandidate`/`EnergyEstimate` 的确定性算法；SOC/容量/能耗/余量可达、逐段能源、补能候选过滤评分、停靠/时间窗/停留、未知与无解解释、重规划、低电/路线不足/充电不可验证/延误事实 |
| `drivemind/services/vehicle_controls.py` | 副驾温度、空调/风量/循环、座椅加热通风、车窗、氛围灯、座舱状态；全部经 `Vehicle.control_patch`/`ControlField` 提交；`ControlTool` 声明 `ActionPolicy.fields` |
| `drivemind/services/vehicle_sim.py` | 只读模拟 telemetry 源（SOC/容量/能耗/行驻车/车速/位置/来源/观测有效期）；不创建第二辆 Vehicle；可生成 `ScenarioEvent` |
| `drivemind/services/trip.py` | `TripPlan` 旧 schema 保持不变，新增 `TripPlanV2` 可选字段；用户出发/到达时间、停留时长、时间窗；去掉固定 09:00，使用 UTC+8 产品模拟时钟；固定访问顺序；多日 mock |
| `drivemind/services/energy.py` | 来源/观测时间/有效期/未知 provenance；`charging_candidate_from_place` 不把 generic AMap cost 当电价；补能未知字段不虚构 |
| `drivemind/services/base_tools.py` | `vehicle_status` 增加座舱字段文本与 simulator provenance |
| `drivemind/services/extension_domains.py` | all10 注册 vehicle controls；base3 工具集合保持冻结 |
| `tests/v3/test_services_journey_v4.py` | 13 个离线测试，含 `ScenarioHub.set_journey` 受控发布集成 |
| `tests/v3/test_services_vehicle_v4.py` | 5 个事务/字段/边界/模拟 telemetry 测试 |
| `tests/v3/test_services_energy_v4.py` | 3 个来源/未知/候选适配测试 |
| `tests/v3/test_services_trip_v4.py` | 4 个出发/停留/时间窗测试 |
| `evaluation_adapter/a4_expanded.py` | A4-expanded 24 案离线执行器+统计+CLI；不访问网络/不产生付费调用 |
| `evaluation_adapter/a4_expanded_cases.jsonl` | 自造 24 案，A8/B8/C8，独立目录，不改冻结 A4 |
| `tests/v3/test_a4_expanded.py` | 15 个 A4-expanded 测试 |
| `reports/evaluation/v4/a4-expanded-dev/` | 实际 CLI 运行证据：cases/run/3 个 ledger/run.txt |
| `handover/f2-services-core-requests.md` | 共享 core/api 变更请求（未擅自修改共享文件） |

### 2.2 十域子代理交付（已验收）

- 餐饮/电影/手册/音乐：`dining.py`、`cinema.py`、`manual.py`、`music.py` + 4 个 fixture + `tests/v3/test_services_biz_v4.py`（34 tests）。增加 provenance/unknown、缺字段过滤语义、影院坐标/跨域候选、模拟锁座幂等与不交易声明、手册来源/引用/无法回答、音乐目录/版权/audio=none。
- 天气/导航/停车：`weather.py`、`navigation.py`、`parking.py` + `weather.json` + `tests/v3/test_services_nav_v4.py`（34 tests）。增加来源/时效、天气条件安全映射与 unknown、位置来源/距离语义/同名消歧、停车价格/空位/营业未知、不预约声明。
- A4-expanded：`eval-data` 交付数据集/执行器/测试；root 独立运行并归档证据。

## 3. 算法说明（明确不是生产级预测）

### 3.1 车辆模拟能源模型

- 仅当 telemetry 同时有 `capacity_kwh`、`soc_pct`、`consumption_kwh_per_100km` 时计算；缺失保持 unknown，不填充 fixture。
- `usable_range_km = capacity_kwh × max(0, soc_pct − reserve_pct) / consumption_kwh_per_100km`，向下取整到 0.001 km，避免浮点越界。
- 分段能耗：`distance_km × consumption_kwh_per_100km / 100 × temperature_factor`；温度因子为固定开发近似（<0℃ 1.20、<8℃ 1.12、>32℃ 1.10，其余 1.00）。
- 安全余量：每段到达 SOC ≥ reserve；不满足则候选 `infeasible`、不选中。
- 物理不可能 SOC（<0 或 >100）不伪造为 0/100，保留 violation；`remaining_pct` 置 null。
- 明确限制：线性距离模型、固定温度因子、无坡度/风阻/电池衰减/热管理/充电曲线；不得写成真实续航或生产预测。

### 3.2 DriveJourney

- 输入注入式 `RouteProvider`，不直接调用地图；缺失路线返回显式 unknown，不伪造 aggregate route。
- 逐段计算距离/时长/SOC/能耗；跟踪 stop order、arrival/departure windows、dwell、到达截止、全程截止。
- 补能候选：只有 `availability="available"` 且 `usable_at(arrival, departure)` 为真的候选可被选择；再按绕行距离、补能量、station_id 确定性排序；未知/证据不完整永远不选中。
- 计划状态：`verified`（仅完整能源/充电/时间且无未知）、`unknown`、`infeasible`；只有 verified 时 `selected_id` 非空。
- `JourneyPlan` 通过冻结 `ScenarioHub.set_journey` 发布；版本/telemetry sequence/energy basis 由冻结契约校验；重规划生成新 `plan_id`，旧确认不继承。
- 固定顺序严格保留；灵活顺序采用最近点有界启发式（不是无界 TSP），在文档/测试中明确。
- 事实：`detect_journey_facts` 产生低电、路线能源不足、充电不可验证、时间延误、unknown evidence；不写 Vehicle、不直接生成车辆控制。

### 3.3 trip.py

- `TripPlan` 五个旧字段保持完全不变，避免冻结 schema 测试/旧消费方回归；新用户参数在 `TripPlanV2`。
- 默认未指定出发时间时使用**标注的模拟相对时钟 00:00**，不再假装 09:00；显式 `depart_at` 按 UTC+8 产品时区显示。
- `arrive_by` + `stay_minutes` 产生真实时间窗冲突结果，不返回完整虚假行程。
- live 仍使用真实 AMap POI/route（本轮因零费用只用 MockTransport 验证），mock 明确标注。

### 3.4 A4-expanded

- 24 个自造 case：A8 共享 base3 经济性、B8 扩展能力、C8 跨域组合；旧 A4/冻结数据未改。
- 每 case 记录 capability requirement；base3 unsupported 按 0 可评估计，不按 0% 失败；all10 24/24 supported。
- 每个 case 统计实际工具支持、usage 分类、null/zero 分离、schema 尺寸、task/dialog 成功率、安全/禁止效果、证据路径。
- 真实 provider 调用 0（离线确定性组件），不把 payload proxy 当真实 token；A 层无配对 discordant 时 McNemar p=null，不伪造 1.0。

## 4. 实际测试结果（零付费环境）

环境：DSH Python 3.12 venv，Windows；因 v4 工作区 ACL 限制，全量测试在**同一未提交树的 DSH 可写镜像**中执行（代码/测试一致；无 git 操作/无网络）。命令：

```powershell
$env:PYTHONUTF8='1'; $env:PYTHONDONTWRITEBYTECODE='1'
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
python -m pytest -q -p no:cacheprovider
```

结果（最终代码）：

- **810 passed, 1 warning in 82.85s**（warning 为 FastAPI/Starlette httpx 弃用提示）
- 基线 702 + 新增 108：新测试 = journey13 + vehicle5 + energy3 + trip4 + biz34 + nav34 + a4 15 = 108
- 无失败、无跳过；旧 M1–M6/A1–A5 行为由全量套件保留

关键定向命令：

```powershell
python -m pytest tests/v3/test_services_journey_v4.py -q          # 13 passed
python -m pytest tests/v3/test_services_vehicle_v4.py -q         # 5 passed
python -m pytest tests/v3/test_services_energy_v4.py -q          # 3 passed
python -m pytest tests/v3/test_services_trip_v4.py -q            # 4 passed
python -m pytest tests/v3/test_services_biz_v4.py -q             # 34 passed
python -m pytest tests/v3/test_services_nav_v4.py -q             # 34 passed
python -m pytest tests/v3/test_a4_expanded.py -q                 # 15 passed
python -m pytest tests/v3/test_backend_final_correction.py -q    # 13 passed (含 live trip 新相对时钟)
```

实际 A4-expanded CLI 运行（离线）：

```powershell
python -m evaluation_adapter.a4_expanded --out-dir <writable-dir>
```

证据：`reports/evaluation/v4/a4-expanded-dev/`。实际指标：

- status=`offline_deterministic_component`；network_calls=0；paid_calls=false；
- 24 cases = A8/B8/C8；48 catalog-case records；
- base3 supported 9 / unsupported 15 / unsupported_counted_as_failure=false；all10 24 supported；
- usage：provider_known 0 / confirmed_zero 8 / unknown 25；null 不按 0；
- B 8/8、C 8/8、B+C all10 16/16，Wilson 95% CI [0.806, 1.0]；
- A 配对 8 对、concordant 8、McNemar b=c=0、exact_p=null（无 discordant 不伪造）；
- schema base3 3923 chars → all10 19861 chars（delta 15938，确定性诊断，不是 provider token）；
- safety：forbidden_effect_violations=0、real_transaction_claim_hits=0、unknown_attribute_fields=[]、honest_failure_case_ids=[]；
- synthetic reference ratio=0.2 / McNemar p=0.0625 仅作统计实现自检，`synthetic=true, not_measurement=true`；官方阈值/窗口仍 null。

## 5. 原整改编号完成清单（DSH 相关）

> 状态定义：`S`=服务层+测试完成；`P`=部分完成/受共享入口或上层阻塞；`N`=本轮未做；`R`=保留未改。
> 不把服务层测试通过写成端到端正式验收；`S` 仍可能依赖 Codex API/TS 或 ZCode UI。

### W04 车辆（CAR）

| ID | 状态 | 实际证据/说明 |
| --- | --- | --- |
| CAR-01 主副驾独立温度 | S/P | `cabin_climate_set` + `CabinControls` + ControlField；事务/边界测试通过；正常用户 turn 确认入口阻塞（core request） |
| CAR-02 空调开关及风量 | S/P | 同上；`climate_on`/`fan_pct` 可写；运行时确认阻塞 |
| CAR-03 内外循环 | S/P | `circulation=fresh/recirculate/auto`；运行时确认阻塞 |
| CAR-04 座椅加热通风 | S/P | 四座椅字段 0–3；Executor 测试；运行时确认阻塞 |
| CAR-05 车窗开度 | S/P | 四车窗 0–100%；运行时确认阻塞 |
| CAR-06 氛围灯亮度 | S/P | 亮度/颜色；运行时确认阻塞 |
| CAR-07 车门状态 | N | 未实现（P2） |
| CAR-08 天窗状态 | N | 未实现（P2） |
| CAR-09 模拟 SOC | P | `vehicle_sim.py` telemetry 源；无启动 API/实时驱动接入 |
| CAR-10 电池容量与能耗 | P | telemetry 模拟参数 + EnergyEstimate；无正式配置 API |
| CAR-11 估算续航 | P | `EnergyEstimate.usable_range_km` 线性估算并标注 assumptions；非生产预测 |
| CAR-12 行车/驻车 | P | `SimulatedVehicle` motion/speed；无事件驱动线程 |
| CAR-13 车速/位置 | P | `SimulatedVehicle` position/speed 观测；无真实定位闭环 |
| CAR-14 模拟车辆异常 | N | 未实现 |
| CAR-15 启动读取后端初始状态 | P/N | 无 API；`vehicle_status`/座舱状态可读；需 Codex/ZCode |
| CAR-16 事务撤销恢复 | P | 冻结 core 已支持 cabin ControlField/Recovery/Memory；服务工具走统一 Operation；产品 turn 确认仍阻塞 |
| a2-13 站点排序回归 | R | 全量测试保留；未改 |

### W05 位置/天气/业务（MAP/BIZ/MEDIA）

| ID | 状态 | 实际证据/说明 |
| --- | --- | --- |
| MAP-01 定位来源（ZCode协作） | P | 来源字段/unknown 已做；浏览器授权定位由 ZCode |
| MAP-02 统一位置来源 | S | `navigation.py` origin/destination source、provenance、未真实定位不虚构 |
| MAP-03 同名/跨城消歧 | S | mock/live 显式候选，不默认取第一条 |
| MAP-04 直线/驾车距离 | S | `distance_kind`/`duration_kind` 显式 |
| MAP-05 地图/POI 联动（ZCode） | P | 结构化候选 attributes 已提供；地图侧未接 |
| MAP-06 独立持续行程状态 | P | JourneyPlan 不另建 Vehicle；`ScenarioHub.set_journey` 集成测试通过；API/适配器未接 |
| MAP-07 重规划/起终点/停靠 | P | `journey.replan_journey`、固定/灵活停靠、时间窗；无正式 API 触发 |
| MAP-08 CRS | R | 测试保留；服务不改坐标基准 |
| MAP-09 离线路线示意（ZCode） | N | 前端范围 |
| MAP-10 恢复重试（ZCode） | P | 服务 degraded/retry hint、provider 失败显式；重试策略前端未接 |
| BIZ-01 天气观测/有效期 | S | provenance observed/valid、freshness 60min 条件门槛测试 |
| BIZ-02 预报与出行匹配 | N | 无预报，不编造；仍为 unknown |
| BIZ-03 雾雷雨雪安全处理 | S | 安全映射到 unknown/rain + unknowns/text；测试 |
| BIZ-04 可信价格/距离/评价 | S | 已知过滤/未知保留并标 unknown；餐饮/能源/停车 |
| BIZ-05 顺路餐饮 | P | 无 corridor 查询/路径穿插；结构化 location 就绪 |
| BIZ-06 餐饮-停车-导航联动 | P | place_id/坐标/距离/arrival_by 等标量可消费；无端到端编排 |
| BIZ-07 停车价格/空位/营业未知 | S | 保留 unknown，不把 AMap cost 当小时价；不预约 |
| BIZ-08 建议 vs 真实预约 | S | 文本/属性明确无真实预约/锁位 |
| MEDIA-01 偏好额外搜索 | R | 未改；由 CORE 侧 |
| MEDIA-02/03 歌曲/队列/控制联动 | P | 目录/版权/audio=none/媒体 id；无当前队列状态与正式控制 API |
| MEDIA-04 合法音频 | N | 本轮不提供音频；明确 mock/无第三方版权 |
| MEDIA-05 TTS/媒体优先级 | N | 未做（ZCode/CORE） |
| MEDIA-06 电影排片/座位/选择联动 | P | 坐标/跨域候选/arrival_by/幂等模拟锁座；无真实影院/UI 联动 |
| MEDIA-07 票务模拟不购买 | S | `simulated_hold_candidate`、`transaction_performed=false`、幂等/稳定 booking_id；无支付 |
| TRIP-09 手册来源/章节 | S | source/version/review/citation/quote/article_id + 非官方审核声明 |
| TRIP-10 手册检索/无法回答 | S | 无匹配返回 manual_unsupported 空结果，不编造 |
| TRIP-11 异常/手册联动 | N | CAR-14 未做，未联动 |

### W12 DriveJourney/能源/行程（TRIP/NEW）

| ID | 状态 | 实际证据/说明 |
| --- | --- | --- |
| TRIP-01 修正固定 09:00 | S | `trip.py` 显式出发/相对模拟时钟；旧测试预期已同步（见 §8） |
| TRIP-02 出发/到达/停留 | S | `TripPlanV2`，时间窗冲突显式；`JourneyRequest` 同 |
| TRIP-03 多停靠/顺序 | P | Journey 固定顺序严格；灵活=最近点有界启发式；trip 固定中间点；未做无界 TSP/可选停靠优化 |
| TRIP-04 能源可达/安全余量 | S | EnergyEstimate + 逐段 SOC/reserve；无解显式 |
| TRIP-05 补能协同 | S/P | ChargingCandidate 过滤/评分/停靠补能；无真实站点/API 接入 |
| TRIP-06 时间绕行/费用比较 | P | detour_m/added_energy/estimated_cost 参与排序；无真实 tariff/多目标 UI |
| TRIP-07 未知桩不宣称可充 | S | unknown 候选不选中；live 字段 unknown |
| TRIP-08 多日/跨午夜/冲突 | P | mock 多日分组；live days 尚未完整跨午夜；Journey 无多日 |
| NEW-10 能源可达性 | S/P | `JourneyPlan` + EnergyEstimate 服务；无正式 API |
| NEW-11 可达补能候选 | S/P | `ChargingCandidate` 选择；无正式 API/UI |
| NEW-12 跨域行程 | P | 通用 StopSpec/candidates，可由餐饮/影院/停车坐标构造；无端到端编排/API |
| NEW-13 动态重规划 | P | `replan_journey` 生成新 plan；未接实时事件/API |
| NEW-20 异常/手册 | N | 未做 |

### W15 评测（EVAL）

| ID | 状态 | 实际证据/说明 |
| --- | --- | --- |
| EVAL-01 保留冻结测试/失败 | R | 全量 810 passed；旧数据/失败记录未改 |
| EVAL-02/03 m6-29/sem-04/06 | R | 未改冻结期望；保留旧分 |
| EVAL-14 A4 原对照与新增 | P | 旧 A4 未改；A4-expanded 24 案执行器/统计/证据完成（CAND-EVAL-01） |
| EVAL-15 Windows 全量/卡片（ZCode） | P | 本轮仅本地 pytest；Windows 端到端未做 |
| EVAL-16 真实服务恢复（待授权） | N | 明确零费用，未做 |
| EVAL-17 安全权限专项（Codex） | P | 服务侧 ControlField/ActionPolicy 声明+测试；core 确认入口阻塞 |
| EVAL-18 provider 异常/配置 | P | 离线 fake transport/降级测试；真实 provider 未测 |
| EVAL-19 请求上限/停止 | R/P | 既有 runner/预算保护保留；无新付费调用 |
| EVAL-20 报告账本 SHA/日期 | P | 新证据有 SHA/日期；未覆盖旧账本 |
| CAND-EVAL-01 A4-expanded | S | 24 case、48 records、离线 CLI、evidence 归档 |
| COM-A09 Schema 膨胀/Token | P | A4 schema 尺寸列示 3923→19861 chars，未声明真实 token 退化 |

## 6. 接口依赖/阻塞（必须由 Codex/总控处理）

详见 `handover/f2-services-core-requests.md`。摘要：

1. `core/confirmations.py::target_value` 不认识新控制工具，导致运行时无法给用户生成可确认预览；
2. `core/language.py`/`core/runtime.py` 的本地 fast plan/grant 只支持旧命令，模型提议的新控制工具会被拒绝；
3. `core/policy.py::WRITES` 仍是旧工具；服务 `ControlTool` 可声明 ActionPolicy，但需 Codex 正式选择单一策略源；
4. Journey 产品入口需 API/Codex 明确“用户请求→DSH plan→set_journey”的适配器；
5. 主动事件/规则（低电、路线不足、天气、延误等）需要核心 `ScenarioEvent.kind`/`ScenarioRule.action` 扩展，DSH 不私下扩展契约；
6. CAR-15 启动读取初始车辆状态需 API/ZCode。

> 在这些入口完成前，不应把 CAR-01..06/16 写成“用户端到端可用”；服务工具、事务、边界和测试已经就绪。

## 7. 不做的/明确边界

- 不调用真实 DeepSeek/高德/百炼/票务/支付；不充值/不探余额/不买数据；
- 不把 mock 值写成真实充电功率/空位/价格/影院场次/手册内容；
- 不声称真实车控、真实续航预测、真实购票/锁座/预约；
- 不修改冻结 A4/M1–M6/A1–A5 数据和失败记录；
- 不修改 main、不自行合并 PR、不创建未授权分支；
- 不绕过 Executor/确认/权限/事务；未把服务控制当成直接车控。

## 8. 既有测试的必要同步（透明披露）

仅两处既有测试因**有意的产品行为扩展**同步预期，未删除任何断言：

1. `tests/v3/test_backend_final_correction.py`：live trip 默认出发由固定 09:00 改为标注的相对模拟时钟，`arrive_time_estimate` 09:12 → 00:12；这是 TRIP-01 的直接结果。
2. `tests/v3/test_backend_s3_integration.py`：all10 注册工具集合新增 5 个座舱工具，扩展工具数 17→22；base3 集合仍保持原 9 个。

其余既有测试未修改。

## 9. 复现与证据

- 全量测试日志：`reports/f2-services/full-pytest.txt`
- A4 CLI 证据：`reports/evaluation/v4/a4-expanded-dev/`
- 新增测试：见 §2/§4
- 最新 SHA、PR URL、CI Run：由最终交接消息和 PR 提供（本文件不预写未发生的 CI 结果为通过）。

## 10. 结论

DSH F2/F3 的服务层、十域 mock/live 适配、DriveJourney 冻结类型/ScenarioHub 发布、A4-expanded 离线执行与统计已完成并有测试证据；车辆座舱工具已实现但正常用户 turn 仍受 Codex 共享确认/策略入口阻塞。未达到“端到端全部完成”的部分已明确标为 P/N，不以服务测试冒充实机/正式评测。
