# 确认问题清单（实际源码/证据）

> 状态：`CONFIRMED` 已由源码或实际证据确认；`HISTORICAL` 历史证据已存在且需保留；
> `VERIFY` 需要在 F2/F3 代码/真实服务验证；`NOT-BUG` 明确不是缺陷（避免误修）。
> 所有问题均未在本轮修复；F1 不授权改产品/契约。优先级 P0/P1/P2 为决赛业务视角。

## 1. 统计

| 优先级 | 数量（本表） | 说明 |
| --- | ---: | --- |
| P0 | **30** | 评分闭环/安全/能源/契约阻断 |
| P1 | **46** | 业务完整性/真实应用价值 |
| P2 | **11** | 增强/演示价值 |
| 合计 | **87** | 含 5 条 HISTORICAL、2 条 VERIFY；其余 CONFIRMED |

## 2. 车辆控制

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| CAR-A01 | P0 | CONFIRMED | 仅主驾单温度，无副驾独立温度 | `contracts.py:90-95`；扩展 `passenger_temperature_c`，单 Vehicle 状态 |
| CAR-A02 | P1 | CONFIRMED | 无 AC 开关/风量/内外循环 | `base_tools.py:66-69` 只有 comfort/fan/dry；加 typed 工具 |
| CAR-A03 | P1 | CONFIRMED | 无座椅加热通风/车窗/氛围灯 | `Vehicle` 无字段；按 CAR-04/05/06 |
| CAR-A04 | P0 | CONFIRMED | 无 SOC/容量/能耗/续航/行驻车/车速/位置 | `Vehicle` 四字段；无法做能源/行程 |
| CAR-A05 | P0 | CONFIRMED | 无启动读取后端车辆状态的 API | 只有 `/api/v3/turn`；CAR-15 阻塞 UI |
| CAR-A06 | P0 | CONFIRMED | 扩展字段后 Recovery/记忆白名单不覆盖 | `core/recovery.py:12-37`、`core/memory.py:29-31`；必须同步 |
| CAR-A07 | P1 | CONFIRMED | `vehicle_status` 仅温度和音量 | `base_tools.py:78-83`；M4 面板信息不足 |
| CAR-A08 | P1 | CONFIRMED | 轮内多步逐步 commit，后续失败不回滚前序成功操作 | `executor.py:22-30`；明确 partial 语义/事务边界，勿宣称整轮原子 |
| CAR-A09 | P2 | CONFIRMED | 无模拟异常/健康状态 | CAR-14；手册/主动事件缺输入 |

## 3. 天气

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| WX-A01 | P0 | CONFIRMED | 无观测时间/有效期 | `contracts.py:169-177`、`weather.py:38-46`；加 Provenance |
| WX-A02 | P1 | CONFIRMED | 无预报，只取实况 | `weather.py:92 extensions=base`；BIZ-02 |
| WX-A03 | P0 | CONFIRMED | 雾/雷/雨夹雪等变 unknown，条件无法安全处理 | `weather.py:26-35`、`contracts.py:38` |
| WX-A04 | P1 | CONFIRMED | live 失败回退 fixture，无 TTL/新旧说明 | `weather.py:71-79`；降级需时效未知标注 |
| WX-A05 | P1 | CONFIRMED | 条件只有天气二元/negate，无时间/能源 | `contracts.py:59-70`、executor |
| WX-A06 | P1 | CONFIRMED | 无按出发/到达/沿途天气匹配 | trip/energy 无接口 |
| WX-A07 | P2 | CONFIRMED | 无坐标/定位天气，只城市名 | `weather.py:60-97`；MAP-01 关联 |

## 4. 音乐

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| MUS-A01 | P0 | CONFIRMED | 无当前曲目/队列/选择项状态 | `base_tools.py:72-75`、Vehicle.playing；M3 指代不闭环 |
| MUS-A02 | P1 | CONFIRMED | 无 next/prev/恢复/进度 | MEDIA-02 |
| MUS-A03 | P1 | CONFIRMED | 播放工具不接收/记录曲目 ID，UI 联动弱 | MEDIA-03 |
| MUS-A04 | P1 | CONFIRMED | 无合法音频资源/浏览器音频策略 | MEDIA-04；需 ZCode 方案 |
| MUS-A05 | P1 | CONFIRMED | TTS/提醒/音乐优先级无契约 | MEDIA-05/VOICE-07 |
| MUS-A06 | P0 | HISTORICAL | 偏好句触发额外 music_search（m6-29） | 真实证据；CORE-01/MEDIA-01 |

## 5. 导航

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| NAV-A01 | P0 | CONFIRMED | 无统一定位来源；live route 只接受文字 origin | `navigation.py:300-305`；MAP-01/02 |
| NAV-A02 | P1 | CONFIRMED | 同名/跨城只取第一条，无候选/确认 | `navigation.py:229-241,312-315`；MAP-03 |
| NAV-A03 | P1 | CONFIRMED | 未区分直线距离/驾车距离的显式语义 | `navigation.py:104-124` vs route；MAP-04 |
| NAV-A04 | P0 | CONFIRMED | 无独立持续行程状态 | MAP-06/07；trip 每次单点 |
| NAV-A05 | P1 | CONFIRMED | 只取第一条路线，无备选/策略/新鲜度 | `amap.py:242-250`；MAP-10 |
| NAV-A06 | P1 | CONFIRMED | 无 waypoint/matrix 路线 | `amap.py` 只两点；TRIP-03 |
| NAV-A07 | P1 | CONFIRMED | 无恢复重试/缓存 | `with_amap`；MAP-10 |
| NAV-A08 | P2 | CONFIRMED | POI 无 near 坐标/路线走廊 | `NavigationQuery`；BIZ-05 |

## 6. 餐饮

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| DIN-A01 | P0 | CONFIRMED | 无顺路/沿途/时段查询 | `DiningQuery`；BIZ-05 |
| DIN-A02 | P1 | CONFIRMED | 无营业中/可预约/排队；不能把建议当预约 | BIZ-08 |
| DIN-A03 | P1 | CONFIRMED | live 价格/评分缺失只提示，未知字段不类型化 | `dining.py:201-226` |
| DIN-A04 | P1 | CONFIRMED | 无停车/导航/行程联动 | BIZ-06 |
| DIN-A05 | P1 | CONFIRMED | 无坐标/route corridor，distance 依赖 provider | `DiningQuery` |
| DIN-A06 | P2 | CONFIRMED | 无菜单/过敏原/价格时效 | fixture 限制 |

## 7. 补能（充电/加油）

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| ENE-A01 | P0 | CONFIRMED | 无 SOC/容量/能耗/安全余量/可达性 | 无能源模型；NEW-10/TRIP-04 |
| ENE-A02 | P0 | CONFIRMED | 无补能需求/时间/费用/候选评分 | `energy.py` 只搜索；NEW-11 |
| ENE-A03 | P0 | CONFIRMED | 高德缺可用/功率/价格时无类型化未知/待确认 | `energy.py:119-126,232-237`；TRIP-07 |
| ENE-A04 | P1 | CONFIRMED | live connector/min_available 接受但被忽略，提示不足 | `energy.py:232-237` |
| ENE-A05 | P1 | CONFIRMED | 无绕行/到达安全电量/偏好评分 | TRIP-06 |
| ENE-A06 | P1 | CONFIRMED | 无接口兼容/营业/可靠状态 | provider 限制 |
| ENE-A07 | P2 | CONFIRMED | 油价/枪位未知；mock 价格易被误解 | energy/fuel 注释、FI 来源标注 |

## 8. 电影票务

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| CIN-A01 | P1 | CONFIRMED | 影院无经纬度，无法导航/停车/行程联动 | `cinema.json` cinema 字段 |
| CIN-A02 | P1 | CONFIRMED | 模拟锁座不持久/不幂等/不可取消 | `cinema.py:279-308`；MEDIA-06/07 |
| CIN-A03 | P1 | CONFIRMED | 无开场时间与到达/晚餐/行程约束 | `CinemaShowtimes` |
| CIN-A04 | P2 | CONFIRMED | 无设施/停车/交通/距离等真实信息 | fixture |
| CIN-A05 | P0 | CONFIRMED | 票务必须明确模拟不交易；无 booking 状态契约 | 文本清楚；需任务/确认 |
| CIN-A06 | P1 | CONFIRMED | 重复调用同座不会冲突/释放，语义不清 | `_best_block` 确定性；需 idempotency/expiry |

## 9. 停车

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| PAR-A01 | P0 | CONFIRMED | live 空位/营业/价格缺失未类型化 unknown | `parking.py:99-106`；BIZ-07 |
| PAR-A02 | P1 | VERIFY | AMap cost→price_cny 按元/小时展示，语义可能错 | `parking.py:99-106,198-199`；需字段语义/unknown |
| PAR-A03 | P1 | CONFIRMED | 无建议 vs 真实预约/保留 | BIZ-08 |
| PAR-A04 | P1 | CONFIRMED | 无与导航/餐饮/电影/行程联动 | 无跨域接口 |
| PAR-A05 | P2 | CONFIRMED | 无费用上限/时长/充电/无障碍 | fixture 限制 |

## 10. 行程

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| TRIP-A01 | P0 | CONFIRMED | 固定09:00出发；无用户出发/到达时间 | `trip.py:38,334`；TRIP-01/02 |
| TRIP-A02 | P0 | CONFIRMED | stops 全固定中间点，无顺序/可选约束 | `trip.py:313-353`；TRIP-03 |
| TRIP-A03 | P0 | CONFIRMED | 无能源可达/安全余量/补能协同 | 无输入/算法；TRIP-04/05 |
| TRIP-A04 | P0 | CONFIRMED | 无补能未知/不可用语义 | 无能源；TRIP-07 |
| TRIP-A05 | P1 | CONFIRMED | live 忽略 days，无跨午夜/多日 | `_real_trip_plan`；TRIP-08 |
| TRIP-A06 | P1 | CONFIRMED | 停留固定估算，无营业/天气/交通动态 | `_stay_minutes`；TRIP-02 |
| TRIP-A07 | P1 | CONFIRMED | 逐段串行路线，无缓存/matrix/失败替代/持续状态 | `trip.py:337-353`；MAP-06/07 |
| TRIP-A08 | P2 | CONFIRMED | 无费用/时间偏好/候选/无解解释 | TRIP-06 |

## 11. 手册

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| MAN-A01 | P1 | CONFIRMED | 无来源/版本/车型/生效日期/审核 | `manual.py`/fixture；TRIP-09 |
| MAN-A02 | P1 | CONFIRMED | 字符命中，无同义/置信度/无法回答 | `manual.py:53-70`；TRIP-10 |
| MAN-A03 | P1 | CONFIRMED | 无故障码/低电/充电诊断联动 | TRIP-11/CAR-14 |
| MAN-A04 | P2 | CONFIRMED | 无引用原文/章节/分块/权限 | 内容有限 |

## 12. 公共基础设施/契约

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| COM-A01 | P0 | CONFIRMED | `ToolResult` 无 observed_at/valid_until/unknowns | `contracts.py:169-177`；F1 元数据 |
| COM-A02 | P0 | CONFIRMED | `Condition` 只天气，无时间/能源/任务 | `contracts.py:59-70`；CORE-05 |
| COM-A03 | P0 | CONFIRMED | 无 RouteLeg/EnergyEstimate/ChargingCandidate/JourneyPlan 类型 | 业务只能在 attributes 拼字符串；需契约 |
| COM-A04 | P0 | CONFIRMED | 无 ScenarioEvent/Rule/Task/ActionPolicy/Confirmation 类型 | W10/W11/W13 阻塞 |
| COM-A05 | P1 | CONFIRMED | `Operation` 无 source/undoable，模拟事件与用户写难区分 | `contracts.py:98-104`/recovery |
| COM-A06 | P1 | CONFIRMED | `BusinessItem.attributes` 只有标量，嵌套候选/未知原因缺类型 | `contracts.py:121-156` |
| COM-A07 | P1 | CONFIRMED | 无初始 vehicle 读取接口，前端只能默认/首轮回包 | `api.py`；CAR-15 |
| COM-A08 | P1 | CONFIRMED | 无事件/任务持久化/恢复机制 | 只有内存 Session；G3/G4 |
| COM-A09 | P2 | CONFIRMED | `Vehicle` 扩展会使 TurnResult/JSONL 变大，未分层注入 | A1/A4 Token 风险 |

## 13. 评测/历史证据

| ID | 级别 | 状态 | 问题 | 证据/建议 |
| --- | --- | --- | --- | --- |
| EVAL-A01 | P0 | **CONFIRMED** | A4 冻结10条全 base3，697.2/697.2/0.00% 不能测10域 | `a4_group.jsonl` 实际；新增 A4-expanded，旧数据标证据不足 |
| EVAL-A02 | P0 | HISTORICAL | m6-29 真实额外 music_search | 保留；CORE-01 |
| EVAL-A03 | P0 | HISTORICAL | sem-04 旧期望 vs D-014 策略冲突 | 保留旧分；owner 决定口径 |
| EVAL-A04 | P0 | HISTORICAL | sem-06 实际顺序正确但冻结结构导致 failed | 保留；新增语义形状指标；不改数据 |
| EVAL-A05 | P0 | CONFIRMED | A1 T0/T/T2/窗口未知，内部-47.49%不能称达标 | 保持 null；报告绝对差 |
| EVAL-A06 | P0 | CONFIRMED | A2 fault 分母容易混淆（5/5 vs 5/10 vs10/10） | 分列指标/真实完成定义 |
| EVAL-A07 | P1 | CONFIRMED | 旧 A5 Windows 全量未执行；Linux 10/10 不能替代 | ZCode Windows 另测 |
| EVAL-A08 | P1 | HISTORICAL | 历史费用/Token 摘录与报告不一致，0.56差异未全归因 | 保留/未闭合；后续原子账本 |
| EVAL-A09 | P1 | CONFIRMED | 旧矩阵把部分/内部证据写成 PASS（A4/A5/A1） | 新矩阵状态化；保留旧矩阵 |
| EVAL-A10 | P1 | VERIFY | 旧 A3 内部时延 vs 浏览器/Windows 时延易混 | 分表：内部/浏览器/网络 |
| EVAL-A11 | P1 | VERIFY | A2/A4 新增工具后 Token/选择准确率可能退化 | 新对照/分层；不默认通过 |
| EVAL-A12 | P2 | CONFIRMED | 旧账本/证据目录多副本，需 SHA/范围标注 | 新目录/SHA/报告；不覆盖旧 |

## 14. 非缺陷/不要误改

- `NOT-BUG-01`：live 查充电站未返回 availability/price 时显示未知/过滤提示，是正确防伪造，
  不是“功能失败”；不可为了演示补造。
- `NOT-BUG-02`：`sem-04` 澄清在无车内语境时符合 D-014 安全策略；旧冻结不匹配是评测冲突，
  不是简单产品 bug。
- `NOT-BUG-03`：`sem-06` 实际工具顺序 `weather_lookup→temperature_set` 正确；失败来自冻结形状，
  不要误改产品顺序。
- `NOT-BUG-04`：m6-29 的 `music_search` 本身安全只读；问题在规划多调用/偏好处理。
- `NOT-BUG-05`：历史 A4 配对均值相同不是“10域零成本”证据；原因是数据集不含新域。
- `NOT-BUG-06`：车控真实感不足是模拟车约束，不是连接真车缺失；需求明确不接 CAN/ECU。
