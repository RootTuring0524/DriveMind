# 87项 DSH 问题到 205项 BACKLOG 的映射

> 本文件不修改 `management/final_v4/task_state.yaml`、BACKLOG 或任何正式状态；仅提供审查映射。

> 87 与 205 不是一对一并不可直接相加：多个问题共享同一编号，也有部分编号未在 87 行中单列；新发现用 `CAND-*` 标为候选需求，不自动进入正式池。

## 0. 统计与规则

| 统计 | 值 |
| --- | --- |
| 映射问题数 | **87** |
| 优先级 | P0=30, P1=46, P2=11 |
| 映射类型（按行） | `EXISTING`=49, `EXISTING+NEW`=1, `EXISTING/NEW-DETAIL`=1, `EXISTING/PARTIAL`=4, `EXISTING/RELATED`=6, `NEW-CANDIDATE`=6, `RELATED`=18, `RELATED/NEW-DETAIL`=1, `RELATED/VERIFY`=1 |
| 工作包 | `W01`=2, `W01/W05`=1, `W01/W15`=3, `W01/W17`=2, `W03`=1, `W04`=9, `W04/W03`=1, `W05`=28, `W05/P1`=1, `W05/P2`=2, `W05/W02`=1, `W05/W08`=1, `W05/W12`=3, `W07/W15`=1, `W10/W11/W13`=1, `W11/W02`=1, `W12`=15, `W12/P2`=1, `W12/W04`=1, `W12/W05`=2, `W12/W17`=1, `W15`=8, `W15/W17`=1 |

类型说明：`EXISTING`=已有 BACKLOG 编号覆盖；`EXISTING/PARTIAL`=一个编号仅部分覆盖；`RELATED`=关联编号，不能声称已被完整覆盖；`NEW-CANDIDATE`=205池未单列的新候选，不等于正式任务；`VERIFY`=需 provider/真实环境或更大样本验证。禁止把新候选自动加入 task_state。

## 1. 87项逐条映射

| 问题ID | 优先级/状态 | 问题摘要 | BACKLOG/候选映射 | 映射类型 | 工作包 | 实际源码/证据 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `CAR-A01` | P0/CONFIRMED | 仅主驾单温度，无副驾独立温度 | CAR-01 | EXISTING | W04 | `contracts.py:90-95`；扩展 `passenger_temperature_c`，单 Vehicle 状态 | 已有 P0 编号；确认覆盖主副驾分区，需扩展 |
| `CAR-A02` | P1/CONFIRMED | 无 AC 开关/风量/内外循环 | CAR-02, CAR-03 | EXISTING/PARTIAL | W04 | `base_tools.py:66-69` 只有 comfort/fan/dry；加 typed 工具 | AC开关/风量/循环分属两个编号 |
| `CAR-A03` | P1/CONFIRMED | 无座椅加热通风/车窗/氛围灯 | CAR-04, CAR-05, CAR-06 | EXISTING | W04 | `Vehicle` 无字段；按 CAR-04/05/06 | 座椅/车窗/氛围灯分别覆盖 |
| `CAR-A04` | P0/CONFIRMED | 无 SOC/容量/能耗/续航/行驻车/车速/位置 | CAR-09, CAR-10, CAR-11, CAR-12, CAR-13 | EXISTING | W04 | `Vehicle` 四字段；无法做能源/行程 | SOC/容量能耗/续航/行驻车/车速位置 |
| `CAR-A05` | P0/CONFIRMED | 无启动读取后端车辆状态的 API | CAR-15 | EXISTING | W04 | 只有 `/api/v3/turn`；CAR-15 阻塞 UI | 启动读取后端初始状态 |
| `CAR-A06` | P0/CONFIRMED | 扩展字段后 Recovery/记忆白名单不覆盖 | CAR-16 | EXISTING/PARTIAL | W04 | `core/recovery.py:12-37`、`core/memory.py:29-31`；必须同步 | 事务/撤销/恢复；需同步 Recovery/Memory 白名单 |
| `CAR-A07` | P1/CONFIRMED | `vehicle_status` 仅温度和音量 | CAR-15 | RELATED | W04 | `base_tools.py:78-83`；M4 面板信息不足 | 状态面板/初始状态接口相邻；M4 另需 UI |
| `CAR-A08` | P1/CONFIRMED | 轮内多步逐步 commit，后续失败不回滚前序成功操作 | CAR-16, SAFE-09 | RELATED/NEW-DETAIL | W04/W03 | `executor.py:22-30`；明确 partial 语义/事务边界，勿宣称整轮原子 | 轮内部分提交语义需明确，不是新加总编号 |
| `CAR-A09` | P2/CONFIRMED | 无模拟异常/健康状态 | CAR-14 | EXISTING | W04 | CAR-14；手册/主动事件缺输入 | 模拟异常 |
| `WX-A01` | P0/CONFIRMED | 无观测时间/有效期 | BIZ-01 | EXISTING | W05 | `contracts.py:169-177`、`weather.py:38-46`；加 Provenance | 天气观测时间/有效期 |
| `WX-A02` | P1/CONFIRMED | 无预报，只取实况 | BIZ-02 | EXISTING | W05 | `weather.py:92 extensions=base`；BIZ-02 | 预报与出行时间 |
| `WX-A03` | P0/CONFIRMED | 雾/雷/雨夹雪等变 unknown，条件无法安全处理 | BIZ-03 | EXISTING | W05 | `weather.py:26-35`、`contracts.py:38` | 雾/雷/雨夹雪等未知条件 |
| `WX-A04` | P1/CONFIRMED | live 失败回退 fixture，无 TTL/新旧说明 | BIZ-01, ROB-06 | EXISTING/RELATED | W05/W02 | `weather.py:71-79`；降级需时效未知标注 | 降级/时效标注 |
| `WX-A05` | P1/CONFIRMED | 条件只有天气二元/negate，无时间/能源 | CORE-05 | EXISTING | W01 | `contracts.py:59-70`、executor | 类型化条件扩展 |
| `WX-A06` | P1/CONFIRMED | 无按出发/到达/沿途天气匹配 | BIZ-02, TRIP-02 | RELATED | W05/W12 | trip/energy 无接口 | 出发/到达窗口匹配；核心编号在 BIZ/TRIP |
| `WX-A07` | P2/CONFIRMED | 无坐标/定位天气，只城市名 | MAP-01, MAP-02 | RELATED | W05 | `weather.py:60-97`；MAP-01 关联 | 定位/位置来源；天气侧依赖 |
| `MUS-A01` | P0/CONFIRMED | 无当前曲目/队列/选择项状态 | MEDIA-02, MEDIA-03 | EXISTING/PARTIAL | W05 | `base_tools.py:72-75`、Vehicle.playing；M3 指代不闭环 | 队列/当前曲目/卡片联动 |
| `MUS-A02` | P1/CONFIRMED | 无 next/prev/恢复/进度 | MEDIA-02 | EXISTING | W05 | MEDIA-02 | 上下首/控制 |
| `MUS-A03` | P1/CONFIRMED | 播放工具不接收/记录曲目 ID，UI 联动弱 | MEDIA-03 | EXISTING | W05 | MEDIA-03 | 卡片与控制联动 |
| `MUS-A04` | P1/CONFIRMED | 无合法音频资源/浏览器音频策略 | MEDIA-04 | EXISTING | W05 | MEDIA-04；需 ZCode 方案 | 原创/合法音频 |
| `MUS-A05` | P1/CONFIRMED | TTS/提醒/音乐优先级无契约 | MEDIA-05, VOICE-07 | EXISTING/RELATED | W05/W08 | MEDIA-05/VOICE-07 | TTS/媒体优先级，VOICE 由 ZCode |
| `MUS-A06` | P0/HISTORICAL | 偏好句触发额外 music_search（m6-29） | CORE-01, MEDIA-01 | EXISTING | W01/W05 | 真实证据；CORE-01/MEDIA-01 | m6-29 额外搜索；共享编号 |
| `NAV-A01` | P0/CONFIRMED | 无统一定位来源；live route 只接受文字 origin | MAP-01, MAP-02 | EXISTING | W05 | `navigation.py:300-305`；MAP-01/02 | 定位/手动/模拟来源 |
| `NAV-A02` | P1/CONFIRMED | 同名/跨城只取第一条，无候选/确认 | MAP-03 | EXISTING | W05 | `navigation.py:229-241,312-315`；MAP-03 | 同名/跨城消歧 |
| `NAV-A03` | P1/CONFIRMED | 未区分直线距离/驾车距离的显式语义 | MAP-04 | EXISTING | W05 | `navigation.py:104-124` vs route；MAP-04 | 直线/驾车距离 |
| `NAV-A04` | P0/CONFIRMED | 无独立持续行程状态 | MAP-06, MAP-07 | EXISTING | W05 | MAP-06/07；trip 每次单点 | 持续行程/重规划 |
| `NAV-A05` | P1/CONFIRMED | 只取第一条路线，无备选/策略/新鲜度 | MAP-10 | EXISTING | W05 | `amap.py:242-250`；MAP-10 | 路线恢复/备选；需求含多候选 |
| `NAV-A06` | P1/CONFIRMED | 无 waypoint/matrix 路线 | TRIP-03, MAP-07 | EXISTING/RELATED | W12/W05 | `amap.py` 只两点；TRIP-03 | waypoint/multi-stop |
| `NAV-A07` | P1/CONFIRMED | 无恢复重试/缓存 | MAP-10 | EXISTING | W05 | `with_amap`；MAP-10 | 恢复重试 |
| `NAV-A08` | P2/CONFIRMED | POI 无 near 坐标/路线走廊 | BIZ-05, MAP-07 | RELATED | W05 | `NavigationQuery`；BIZ-05 | 沿途/走廊；无独立编号 |
| `DIN-A01` | P0/CONFIRMED | 无顺路/沿途/时段查询 | BIZ-05 | EXISTING | W05 | `DiningQuery`；BIZ-05 | 顺路餐饮 |
| `DIN-A02` | P1/CONFIRMED | 无营业中/可预约/排队；不能把建议当预约 | BIZ-08 | EXISTING | W05 | BIZ-08 | 建议 vs 预约 |
| `DIN-A03` | P1/CONFIRMED | live 价格/评分缺失只提示，未知字段不类型化 | BIZ-04 | EXISTING | W05 | `dining.py:201-226` | 可信价格/距离/评价筛选 |
| `DIN-A04` | P1/CONFIRMED | 无停车/导航/行程联动 | BIZ-06 | EXISTING | W05 | BIZ-06 | 餐饮停车导航联动 |
| `DIN-A05` | P1/CONFIRMED | 无坐标/route corridor，distance 依赖 provider | BIZ-05 | RELATED | W05 | `DiningQuery` | 坐标/走廊搜索是顺路能力的实现细节 |
| `DIN-A06` | P2/CONFIRMED | 无菜单/过敏原/价格时效 | CAND-DIN-01 | NEW-CANDIDATE | W05/P1 | fixture 限制 | 菜单/过敏原/价格时效未在205池中，候选新增 |
| `ENE-A01` | P0/CONFIRMED | 无 SOC/容量/能耗/安全余量/可达性 | NEW-10, TRIP-04 | EXISTING | W12 | 无能源模型；NEW-10/TRIP-04 | 能源可达性/安全余量 |
| `ENE-A02` | P0/CONFIRMED | 无补能需求/时间/费用/候选评分 | NEW-11, TRIP-05 | EXISTING | W12 | `energy.py` 只搜索；NEW-11 | 补能候选/协同 |
| `ENE-A03` | P0/CONFIRMED | 高德缺可用/功率/价格时无类型化未知/待确认 | TRIP-07 | EXISTING | W12 | `energy.py:119-126,232-237`；TRIP-07 | 未知站点状态 |
| `ENE-A04` | P1/CONFIRMED | live connector/min_available 接受但被忽略，提示不足 | TRIP-07, NEW-11 | RELATED | W12 | `energy.py:232-237` | connector/min_available 被忽略，仍需候选/未知 |
| `ENE-A05` | P1/CONFIRMED | 无绕行/到达安全电量/偏好评分 | TRIP-06 | EXISTING | W12 | TRIP-06 | 时间绕行/费用比较 |
| `ENE-A06` | P1/CONFIRMED | 无接口兼容/营业/可靠状态 | TRIP-07, NEW-11 | RELATED | W12 | provider 限制 | 营业/接口兼容属补能候选安全约束 |
| `ENE-A07` | P2/CONFIRMED | 油价/枪位未知；mock 价格易被误解 | BIZ-04, TRIP-07 | RELATED | W05/W12 | energy/fuel 注释、FI 来源标注 | 油价/枪位未知；fixture 价格标注 |
| `CIN-A01` | P1/CONFIRMED | 影院无经纬度，无法导航/停车/行程联动 | MEDIA-06 | RELATED | W05 | `cinema.json` cinema 字段 | 影院坐标/跨域行程未单列 |
| `CIN-A02` | P1/CONFIRMED | 模拟锁座不持久/不幂等/不可取消 | MEDIA-06, MEDIA-07 | EXISTING/PARTIAL | W05 | `cinema.py:279-308`；MEDIA-06/07 | 排片/座位/模拟票务；锁座幂等需补 |
| `CIN-A03` | P1/CONFIRMED | 无开场时间与到达/晚餐/行程约束 | MEDIA-06, TRIP-02 | RELATED | W05/W12 | `CinemaShowtimes` | 时间窗口/到达联动 |
| `CIN-A04` | P2/CONFIRMED | 无设施/停车/交通/距离等真实信息 | CAND-CIN-01 | NEW-CANDIDATE | W05/P2 | fixture | 影院设施/停车/交通等增强 |
| `CIN-A05` | P0/CONFIRMED | 票务必须明确模拟不交易；无 booking 状态契约 | MEDIA-07 | EXISTING | W05 | 文本清楚；需任务/确认 | 票务模拟不声称购买 |
| `CIN-A06` | P1/CONFIRMED | 重复调用同座不会冲突/释放，语义不清 | MEDIA-06, MEDIA-07 | RELATED | W05 | `_best_block` 确定性；需 idempotency/expiry | 重复锁座/取消/过期需任务/幂等契约 |
| `PAR-A01` | P0/CONFIRMED | live 空位/营业/价格缺失未类型化 unknown | BIZ-07 | EXISTING | W05 | `parking.py:99-106`；BIZ-07 | 停车缺失字段标未知 |
| `PAR-A02` | P1/VERIFY | AMap cost→price_cny 按元/小时展示，语义可能错 | BIZ-07, BIZ-04 | RELATED/VERIFY | W05 | `parking.py:99-106,198-199`；需字段语义/unknown | cost 语义待 provider 验证 |
| `PAR-A03` | P1/CONFIRMED | 无建议 vs 真实预约/保留 | BIZ-08 | EXISTING | W05 | BIZ-08 | 建议 vs 真实预约 |
| `PAR-A04` | P1/CONFIRMED | 无与导航/餐饮/电影/行程联动 | BIZ-06 | RELATED | W05 | 无跨域接口 | 停车与导航/餐饮/电影联动 |
| `PAR-A05` | P2/CONFIRMED | 无费用上限/时长/充电/无障碍 | CAND-PAR-01 | NEW-CANDIDATE | W05/P2 | fixture 限制 | 费用上限/充电/无障碍等增强 |
| `TRIP-A01` | P0/CONFIRMED | 固定09:00出发；无用户出发/到达时间 | TRIP-01, TRIP-02 | EXISTING | W12 | `trip.py:38,334`；TRIP-01/02 | 固定09:00/出发到达时间 |
| `TRIP-A02` | P0/CONFIRMED | stops 全固定中间点，无顺序/可选约束 | TRIP-03 | EXISTING | W12 | `trip.py:313-353`；TRIP-03 | 多停靠/顺序约束 |
| `TRIP-A03` | P0/CONFIRMED | 无能源可达/安全余量/补能协同 | TRIP-04, TRIP-05, NEW-10, NEW-11 | EXISTING/RELATED | W12 | 无输入/算法；TRIP-04/05 | 能源/补能协同 |
| `TRIP-A04` | P0/CONFIRMED | 无补能未知/不可用语义 | TRIP-07 | EXISTING | W12 | 无能源；TRIP-07 | 未知补能状态 |
| `TRIP-A05` | P1/CONFIRMED | live 忽略 days，无跨午夜/多日 | TRIP-08 | EXISTING | W12 | `_real_trip_plan`；TRIP-08 | 多日/跨午夜 |
| `TRIP-A06` | P1/CONFIRMED | 停留固定估算，无营业/天气/交通动态 | TRIP-02 | RELATED | W12 | `_stay_minutes`；TRIP-02 | 停留时间属出发到达/用户约束 |
| `TRIP-A07` | P1/CONFIRMED | 逐段串行路线，无缓存/matrix/失败替代/持续状态 | NEW-12, NEW-13, MAP-06 | EXISTING | W12/W05 | `trip.py:337-353`；MAP-06/07 | 跨域/动态重规划/持续行程 |
| `TRIP-A08` | P2/CONFIRMED | 无费用/时间偏好/候选/无解解释 | TRIP-06, NEW-12 | RELATED | W12 | TRIP-06 | 费用/时间偏好/候选比较 |
| `MAN-A01` | P1/CONFIRMED | 无来源/版本/车型/生效日期/审核 | TRIP-09 | EXISTING | W12 | `manual.py`/fixture；TRIP-09 | 手册来源/章节 |
| `MAN-A02` | P1/CONFIRMED | 字符命中，无同义/置信度/无法回答 | TRIP-10 | EXISTING | W12 | `manual.py:53-70`；TRIP-10 | 检索/无法回答 |
| `MAN-A03` | P1/CONFIRMED | 无故障码/低电/充电诊断联动 | TRIP-11, CAR-14 | EXISTING/RELATED | W12/W04 | TRIP-11/CAR-14 | 异常与手册 |
| `MAN-A04` | P2/CONFIRMED | 无引用原文/章节/分块/权限 | CAND-MAN-01 | NEW-CANDIDATE | W12/P2 | 内容有限 | 引用原文/分块/权限等增强 |
| `COM-A01` | P0/CONFIRMED | `ToolResult` 无 observed_at/valid_until/unknowns | CAND-CONTRACT-01 | NEW-CANDIDATE | W01/W17 | `contracts.py:169-177`；F1 元数据 | 来源/时效/未知通用元数据未单列；与 BIZ-01/ROB-06/TRIP-07 部分重叠 |
| `COM-A02` | P0/CONFIRMED | `Condition` 只天气，无时间/能源/任务 | CORE-05 | EXISTING | W01 | `contracts.py:59-70`；CORE-05 | 类型化条件 |
| `COM-A03` | P0/CONFIRMED | 无 RouteLeg/EnergyEstimate/ChargingCandidate/JourneyPlan 类型 | NEW-10, NEW-11, NEW-12, NEW-13, CAND-CONTRACT-02 | EXISTING+NEW | W12/W17 | 业务只能在 attributes 拼字符串；需契约 | 路线/能源/Journey 类型；契约新增候选 |
| `COM-A04` | P0/CONFIRMED | 无 ScenarioEvent/Rule/Task/ActionPolicy/Confirmation 类型 | NEW-01, NEW-04, NEW-07, SAFE-09 | EXISTING/RELATED | W10/W11/W13 | W10/W11/W13 阻塞 | 事件/规则/任务/审计 |
| `COM-A05` | P1/CONFIRMED | `Operation` 无 source/undoable，模拟事件与用户写难区分 | SAFE-08, SAFE-09 | RELATED | W03 | `contracts.py:98-104`/recovery | Operation 来源/可撤销性需细化 |
| `COM-A06` | P1/CONFIRMED | `BusinessItem.attributes` 只有标量，嵌套候选/未知原因缺类型 | CAND-CONTRACT-02 | NEW-CANDIDATE | W01/W17 | `contracts.py:121-156` | BusinessItem attributes 标量化；需 typed candidates |
| `COM-A07` | P1/CONFIRMED | 无初始 vehicle 读取接口，前端只能默认/首轮回包 | CAR-15 | EXISTING | W04 | `api.py`；CAR-15 | 初始 vehicle 读取 |
| `COM-A08` | P1/CONFIRMED | 无事件/任务持久化/恢复机制 | NEW-09, ROB-09 | EXISTING | W11/W02 | 只有内存 Session；G3/G4 | 任务恢复/幂等；持久化决策另列 |
| `COM-A09` | P2/CONFIRMED | `Vehicle` 扩展会使 TurnResult/JSONL 变大，未分层注入 | MEM-09, EVAL-14 | RELATED | W07/W15 | A1/A4 Token 风险 | Schema膨胀/Token经济性；A4需新数据集 |
| `EVAL-A01` | P0/CONFIRMED | A4 冻结10条全 base3，697.2/697.2/0.00% 不能测10域 | EVAL-14 | EXISTING/NEW-DETAIL | W15 | `a4_group.jsonl` 实际；新增 A4-expanded，旧数据标证据不足 | 旧A4证据不足；新增 A4-expanded 候选 |
| `EVAL-A02` | P0/HISTORICAL | m6-29 真实额外 music_search | CORE-01, EVAL-02 | EXISTING | W01/W15 | 保留；CORE-01 | m6-29 |
| `EVAL-A03` | P0/HISTORICAL | sem-04 旧期望 vs D-014 策略冲突 | CORE-03, EVAL-03 | EXISTING | W01/W15 | 保留旧分；owner 决定口径 | sem-04 |
| `EVAL-A04` | P0/HISTORICAL | sem-06 实际顺序正确但冻结结构导致 failed | CORE-04, EVAL-03 | EXISTING | W01/W15 | 保留；新增语义形状指标；不改数据 | sem-06 |
| `EVAL-A05` | P0/CONFIRMED | A1 T0/T/T2/窗口未知，内部-47.49%不能称达标 | EVAL-10 | EXISTING | W15 | 保持 null；报告绝对差 | A1；官方阈值未知 |
| `EVAL-A06` | P0/CONFIRMED | A2 fault 分母容易混淆（5/5 vs 5/10 vs10/10） | EVAL-12 | EXISTING | W15 | 分列指标/真实完成定义 | A2故障分口径 |
| `EVAL-A07` | P1/CONFIRMED | 旧 A5 Windows 全量未执行；Linux 10/10 不能替代 | EVAL-15 | EXISTING | W15 | ZCode Windows 另测 | A5 Windows全量 |
| `EVAL-A08` | P1/HISTORICAL | 历史费用/Token 摘录与报告不一致，0.56差异未全归因 | EVAL-20, COST-02, COST-03 | EXISTING | W15/W17 | 保留/未闭合；后续原子账本 | 账本/SHA/日期/费用 |
| `EVAL-A09` | P1/CONFIRMED | 旧矩阵把部分/内部证据写成 PASS（A4/A5/A1） | EVAL-01, EVAL-20 | RELATED | W15 | 新矩阵状态化；保留旧矩阵 | 旧矩阵状态化/证据 |
| `EVAL-A10` | P1/VERIFY | 旧 A3 内部时延 vs 浏览器/Windows 时延易混 | EVAL-13 | EXISTING | W15 | 分表：内部/浏览器/网络 | A3内部/浏览器时延 |
| `EVAL-A11` | P1/VERIFY | A2/A4 新增工具后 Token/选择准确率可能退化 | EVAL-11, EVAL-14 | EXISTING | W15 | 新对照/分层；不默认通过 | A2/A4新增工具干扰 |
| `EVAL-A12` | P2/CONFIRMED | 旧账本/证据目录多副本，需 SHA/范围标注 | EVAL-01, EVAL-20 | RELATED | W15 | 新目录/SHA/报告；不覆盖旧 | 证据目录/SHA |

## 2. 已解决/历史关联（不混入87行统计）

| 历史项 | 原状态 | 现在实际 | 映射/处理 |
| --- | --- | --- | --- |
| `a2-13` 结构化结果失败 | 初赛/旧缺陷 | 最终整改真实 A2 已修复：3条 Mock 站点850/1600/3200m升序 | 虽不在87行中，仍属 `EVAL-11` 回归；V4不得回退 |
| A3/semantic 首次 budget_stopped | 操作侧 request-limit 停止 | 0次模型调用；原目录保留，成功结果在 rerun | 操作记录，不是产品缺陷；保留旧证据 |
| A5 Linux Chromium 10/10 | 本地真实浏览器通过 | 仅 Linux；Windows 全量未跑 | `EVAL-15` 仍未闭合；不能被新候选掩盖 |
| S5/S6 历史费用/Token | 未闭合 | 0.31224078 CNY/余额差等已记录；摘录/报告不一致 | `EVAL-20/COST-*`；不修改旧账 |
| A4 旧10条 | 旧矩阵标 PASS | 实际全 base3，不能证明10域 | 本轮 `EVAL-A01` 发现；旧数据保留，新增 A4-expanded |

## 3. 新增候选需求（不属于205正式编号，需总控决定）

| 候选ID | 内容 | 关联问题 | 建议工作包 | 说明 |
| --- | --- | --- | --- | --- |
| `CAND-CONTRACT-01` | 通用来源/观测时间/有效期/未知字段/结构化错误 | COM-A01, WX-A01, COM-A03 | W01/W17 | F1候选有部分 telemetry 来源/时间，但无统一 Provenance；需冻结最小字段 |
| `CAND-CONTRACT-02` | typed RouteLeg/EnergyEstimate/ChargingCandidate/Journey扩展/未知细节 | COM-A03, COM-A06, ENE-A03 | W12/W17 | 当前只有 JourneyPlan/Candidate/Stop 骨架，缺分段能源/补能候选/解释 |
| `CAND-CONTRACT-03` | 事件/任务/规则/确认/审计跨域扩展 | COM-A04, EVAL-A09 | W10/W11/W13 | 当前只支持 telemetry+温度动作；不代表其他业务已可接入 |
| `CAND-EVAL-01` | A4-expanded（≥20条，独立口径） | EVAL-A01, EVAL-A11 | W15 | 旧A4不是10域实验；新数据集不改旧冻结 |
| `CAND-DIN-01` | 菜单/过敏原/价格时效等餐饮增强 | DIN-A06 | W05/P2 | 真实应用价值，不能伪造商户数据 |
| `CAND-CIN-01` | 影院坐标/设施/停车/交通增强 | CIN-A04 | W05/P2 | 需合规来源；无真实交易 |
| `CAND-PAR-01` | 停车可靠价格/空位/预约建议增强 | PAR-A05 | W05/P2 | 未知不补造 |
| `CAND-MAN-01` | 手册引用/分块/权限/版本增强 | MAN-A04 | W12/P2 | 自造手册仍需来源标注 |

## 4. 关联但不作为新编号的发现

- **A4 旧数据的统计问题**不是“产品缺陷编号”，但会让评分证据失真；映射到 `EVAL-14` 并要求新增实验，不把旧 A4 重新标 PASS。
- **sem-06 的冻结形状**属于评测编码问题，不是产品工具顺序错误；映射到 `CORE-04/EVAL-03`，保留旧失败并增加语义侧指标。
- **A2 故障分母**（5/5、5/10、10/10）不是多个产品缺陷，而是同一 `EVAL-12` 报告口径；新报告必须分列。
- **F1 候选契约**的 `Vehicle` 未扩展、`VehicleTelemetry` 独立、Journey 结构不全等，是“后续业务实现/契约阻塞”，不是当前 F1 的代码 bug；映射到 `COM-A01..A04` 与候选条目。

## 5. 结论

- 87项中，大多数可映射到已有 205 编号；但存在 **新候选** 和 **部分覆盖/关联**，因此不能简单相加为 205+87。
- 原正式池的 P0（W04/W05/W12/W15、安全/契约）仍优先；A4-expanded、契约元数据、Journey/充电候选是决赛创新/证据的关键补充。
- task_state 未改；候选需求待总控决定是否纳入、何时纳入及 owner/工作包。
