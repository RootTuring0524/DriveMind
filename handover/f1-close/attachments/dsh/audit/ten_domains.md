# 十域业务深度审计（实际源码，不是开发报告）

> 基线：`integration/v4-final` @ `b32fcb3`；源码与 V3 产品基线一致。
> 结论等级：`P0 阻断/评分关键`、`P1 重要`、`P2 增强`。问题编号用于后续 BACKLOG/PR 追踪，
> 不代表已经修复。所有“未知”字段必须保持未知，不能由模型补造。

## 0. 共同基础设施（先看，决定所有域的边界）

| 事实 | 证据 | 影响 |
| --- | --- | --- |
| 每会话只有一个 `Session`，含一个 `Vehicle`、操作 deque、reversals、近期记忆；`Runtime.turn` 在 session lock 下复制 draft，结束后统一写回 | `drivemind/core/runtime.py:83-97`、`core/state.py:12-22` | 可提供每轮原子提交；轮内多步骤是逐步 commit，后面失败会保留前面成功操作并标 partial |
| 工具通过 `ToolContext.update_vehicle(**changes)` 暂存“一次变更”，`commit()` 才写 `session.vehicle` 并追加 `Operation(before,after)`；一步只能暂存一次 | `core/state.py:36-60` | 新增车控字段应继续走同一入口；不能新增第二套状态 |
| `Vehicle` 只有 `revision/temperature_c/volume/climate/playing` | `contracts.py:90-95` | 车辆控制、能源、行程、UI 面板全部缺底层状态 |
| `Operation` 保存完整 `before/after`；`vehicle_recovery` 通过字段比较撤销/重做，支持字段白名单 | `contracts.py:98-104`、`core/recovery.py:12-63` | 扩展字段要同步 Recovery/字段白名单/记忆 STATE_FIELDS，否则新字段不可恢复 |
| `TurnResult` 每轮返回 `vehicle/outcomes/actual_calls/operations/view/usage`，HTTP 只有 `/api/v3/turn`；无启动车辆状态 GET | `contracts.py:221-237`、`api.py:123-160` | CAR-15 需要新增读取接口或在会话初始化协议中返回初始状态 |
| `ToolResult` 字段缺少 `observed_at/valid_until/confidence/unknown_fields` | `contracts.py:169-177` | 天气时效、站点未知状态、路线新鲜度无法类型化表达 |
| `BusinessItem.attributes` 只允许标量（str/int/float/bool/None，最多24个），地点/路线/座位有专用字段 | `contracts.py:121-156` | 充电桩状态/价格/功率等可临时塞 attributes，但无法表达嵌套候选/未知原因；需要类型化契约 |
| `Plan` 最多8步，`Condition` 只能引用前置 weather 且只有 `rain/clear/cloudy/snow/negate` | `contracts.py:59-87`、`core/executor.py:32-43` | 条件只覆盖天气；无时间/能源/任务条件；CORE-05 需要扩展 |
| `Registry` 只支持 base3/all10，业务工具有 domain；`extension_domains` 只装配扩展域 | `core/registry.py:27-48`、`services/extension_domains.py` | 新工具（能源规划/行程）需要 domain/registry 增量与工具筛选策略 |
| 真实地图适配器只有 `geocode_city/text_search/driving`（无天气预警、无路径规划多waypoint、无充电状态、无停车空位） | `services/amap.py:159-269` | 真实能力必须按供应商返回字段标注未知；算法不能把缺失当0 |
| `conftest`/测试默认 dev 并模拟；602 tests 通过不等于真实服务已验收 | 本地可写副本 `pytest -q`：602 passed | 任何 live/付费行为仍需单独授权和证据 |
| 代码没有任何真实 CAN/ECU/车控；所有车辆状态是内存模拟 | `core/state.py`、`services/base_tools.py` | 与需求一致，不能宣称真实车控 |

### 0.1 业务数据实际规模（fixture 自造）

| 数据文件 | 行/对象 | 覆盖 | 备注 |
| --- | ---: | --- | --- |
| `music.json` | 15 首 | 15 首、mock | 无版权音频，仅目录 |
| `cinema.json` | 7 movies / 6 cinemas / 17 showtimes | mock | cinema 只有地址，无经纬度 |
| `manual.json` | 14 篇 | mock | 有 section/page/keywords |
| `dining.json` | 33 家 | 14 城市 | 有价格/评分/距离/营业时间（fixture） |
| `navigation.json` | 12 POI | 6 城市 | 有经纬度/评分/距离 |
| `energy.json` | 12 充电站 | 6 城市 | 有可用桩/价格/接口（fixture，**不是实时**） |
| `fuel.json` | 28 加油站 | 14 城市 | 有参考价/油种（fixture） |
| `parking.json` | 12 停车场 | 6 城市 | 有总/空位/价格（fixture） |
| `trip.json` | 5 模板 | 5 城市 | 每模板固定4个停靠点/停留时长 |
| `weather.json` | 14 城市 | 14 城市 | 每城1条 condition/description/temperature |
| `cities.json` | 14 城市 | 14 城市 | 城市中心坐标 |
| `landmarks.json` | 58 地标 | 多城市 | mock 地标消歧 |

**数据可靠性结论**：contest/dev 的业务数据都是项目自造 fixture，不能称为真实高德/真实商户；
live 只返回高德实际字段，缺失保持未知；所有 fixture 都没有 TTL/观测时间层。

## 1. 车辆控制（Vehicle）

### 当前真实实现
- `Vehicle` 仅四字段：`temperature_c`（16–30，默认22）、`volume`（0–100，默认30）、
  `climate`（comfort/fan/dry）、`playing`（bool），加上 `revision`。
- 工具：`temperature_set`（只改主驾温度字段）、`volume_set`、`volume_adjust`、`climate_mode`、
  `vehicle_status`（只回复主驾温度+音量）、`music_playback`（写 playing）。
- 撤销/重做：`vehicle_recovery` 支持 `temperature_c/volume/climate/playing` 字段；字段比较后
  恢复 before/after；说话人必须匹配。
- 快路径：`language.py` 有明确车控语法，A3 的 12 条快路径零 LLM。

### 可复用能力
- 统一 `update_vehicle`/`Operation`/reversal 机制；每轮 session lock/draft；`TurnResult.vehicle`
  与 operations 的 before/after；Recovery 设计思路；严格 Pydantic 参数校验。
- 前端已有车辆状态/卡片/撤销联动（需 ZCode 核对当前 V3 UI 状态）。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| CAR-A01 | P0 | 只有主驾单温度，没有副驾独立温度 | `contracts.py:90-95`、`base_tools.py:45-50`；无法满足 CAR-01 和主副驾权限 |
| CAR-A02 | P1 | 无 AC 开关、风量、内外循环 | `climate` 只有 comfort/fan/dry；CAR-02/03 |
| CAR-A03 | P1 | 无座椅加热/通风、车窗、氛围灯 | 无字段/工具；CAR-04/05/06 |
| CAR-A04 | P0 | 无 SOC/电池容量/能耗/续航/行驻车/车速/位置 | `Vehicle` 四字段；CAR-09–13 全部缺 |
| CAR-A05 | P0 | 无启动读取后端初始状态的 API | 只有 `/api/v3/turn`；前端只能默认值/首轮回包；CAR-15 |
| CAR-A06 | P0 | 新字段若扩展，Recovery/记忆 STATE_FIELDS 仍是旧白名单 | `core/recovery.py:12-17`、`core/memory.py:29-31`；扩展后新字段不可撤销/不被记忆 |
| CAR-A07 | P1 | `vehicle_status` 只报温度和音量，未覆盖完整状态/来源/版本 | `base_tools.py:78-83`；M4 车辆面板与用户可解释性不足 |
| CAR-A08 | P1 | 轮内多步逐步 commit，后续失败不回滚前序成功操作（当前语义可能是 partial，需明确） | `executor.py:22-30`、`runtime.py:87-97`；设计必须说明“操作级提交/轮级快照”，不可宣称整轮事务原子 |
| CAR-A09 | P2 | 无模拟异常/健康状态（胎压/故障码/低电量警告） | CAR-14；事件/手册联动缺输入 |

### 数据来源与限制
- 全部 simulated；`source="simulator"`；没有真实车辆数据。
- 状态仅内存，不跨进程持久化；session 独立。没有真实 CAN/ECU，符合需求。

### 行业可增加功能
主副驾分区空调（温度/风量/座椅）、AC/内外循环、车窗/天窗开度、氛围灯色温/亮度、
EV 电池 SOC/容量/能耗/续航、行驻车差异、低电量主动提醒、模拟故障码/胎压、驾驶模式、
儿童锁/车门状态；与天气/行程/补能/手册联动（如雨天关窗、低电量补能建议、手册解释故障码）。

### 跨域联动
- 天气：雨天自动关窗/切换循环（需要新的 typed condition/event，不可直接业务写状态）。
- 行程/补能：SOC/续航/位置是能源规划输入；充电/驻车事件更新 SOC/位置但必须走统一执行入口。
- 手册：故障码/异常 → 手册检索；M4 UI：车辆面板读同一状态。
- 语音/记忆：主副驾权限、偏好、撤销需按 speaker/field scope。

### 所需公共契约（详见 contract/feedback.md）
- `Vehicle` 扩展字段与范围；单权威状态；`VehicleTelemetry` 只作为只读投影，不能另存一份可变状态；
- `GET /api/v3/vehicle` 或 session 初始化协议（CAR-15）；
- `Operation`/Recovery 的字段白名单/来源/可撤销性；事件更新状态的 `cause/source` 语义；
- 能源输入从 Vehicle 读取，不能重复定义第二组 SOC/容量。

### 可验证测试方案
- 单元：字段边界（温度16/30、风量0/100、SOC0/100、负值/超限拒绝）；一次工具只 stage 一个 operation；
  before/after 完整快照；undo/redo 对每个新字段；speaker 隔离；重启/session 初始化读到同状态。
- 集成：车控 + 状态面板 + 语音回执；天气条件/行程/补能读取；故障下独立步骤不中断。
- 属性：任何成功 operation 的 `after.revision == before.revision+1`；撤销后 revision 继续递增；
  不允许两个工具同时改同一个 pending operation。
- 不连接真实车的证据：源码无 CAN/ECU 依赖，测试用模拟事件。

## 2. 天气（Weather）

### 当前真实实现
- `Weather.__call__`：live 时用 AMap geocode + `/v3/weather/weatherInfo?extensions=base` 取当前实况；
  `weather_kind` 只识别 雨/雪/云/阴/晴；live 失败回退 fixture（`degraded=True`），非 live 全部 fixture。
- 城市解析：`geocode` 要求 level 市/省且 city/province 精确匹配；多个 adcode 报 ambiguous。
- `ToolResult` 有 `weather` 枚举和 `degraded/detail`，但无观测时间/有效期/预报。
- `Condition` 只能引用前置 weather 的 rain/clear/cloudy/snow，可 negate；condition unknown 时 executor 跳过。

### 可复用能力
- 已区分 real/mock/degraded/source；`asyncio.timeout(tool_budget)`；天气条件执行器隔离；
  `WEATHER_FOLLOWUP`/previous_weather 记忆；严格城市匹配拒绝伪造。
- 真实天气 API 失败时不偷偷伪装成 real，这是正确的基础。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| WX-A01 | P0 | 无实际观测时间/有效期；`ToolResult` 没有 observed_at/valid_until | `contracts.py:169-177`、`weather.py:38-46`；用户无法知道“19°C”是何时 |
| WX-A02 | P1 | 无天气预报；`extensions=base` 只有实况 | `weather.py:92`；BIZ-02 出行时间匹配缺数据 |
| WX-A03 | P0 | 雾/雷/雨夹雪/大风等条件映射为 unknown；`WeatherCondition` 无这些枚举 | `weather.py:26-35`、`contracts.py:38`；BIZ-03 安全处理缺类型 |
| WX-A04 | P1 | live 失败回退 fixture，但没有 TTL/降级时间/新旧说明；可能被误当当前天气 | `weather.py:71-79`；需“降级数据时间未知/仅展示” |
| WX-A05 | P1 | 天气条件只能驱动简单二元动作；不支持“若 18:00 前有雨/若气温低于X”等类型化/时间条件 | `contracts.py:59-70`；CORE-05 |
| WX-A06 | P1 | 无按行程出发/到达时间的预报匹配，无路线沿途天气 | trip/energy 无输入；BIZ-02 |
| WX-A07 | P2 | 城市只支持文字/精确城市，无浏览器定位/坐标天气；live 需 city 名称 | `weather.py:60-97`；MAP-01/02 的定位层缺 |

### 数据来源与限制
- live：高德实况（真实 provider；不返回预报/观测时间字段时保持未知）；fixture：14城自造实况。
- Mock 数据不是实时；不能用于安全决策的唯一依据。

### 行业可增加功能
逐小时/多日预报、降水概率/空气质量、恶劣天气预警、路线沿途天气、出发/到达窗口匹配、
天气对能耗/续航的修正、雨天关窗/空调循环联动。

### 跨域联动
行程/能源（温度/风阻 → 能耗修正、出发窗口）、车控（雨雪 → 关窗/除湿建议，需确认/执行）、
餐饮/电影（恶劣天气延误/替代）、主动事件（天气变化）。

### 所需公共契约
`WeatherSnapshot`：condition 扩展（fog/thunder/sleet/wind/unknown）、observed_at、valid_until、
forecast_time、source/provider、confidence/unknown；`Condition` 扩展 typed time/weather；
`Notification/Event` 的天气来源与有效期；`ToolResult` 元数据。

### 测试方案
- fixture/live mock transport：城市歧义、adcode 不一致、无结果、timeout、HTTP error、缺字段；
- 条件：rain/clear/cloudy/snow 真/假/unknown/negate；雾/雷不再被 unknown 静默当作 false；
- 时效：observed_at 过期/无时间 → 禁止安全动作；预报窗口匹配；
- 回归：已冻结 M1/M2 天气条件用例不修改。

## 3. 音乐（Music）

### 当前真实实现
- `music_search`：自造15首目录，关键词/艺人/流派包含匹配，固定排序，返回列表 + 来源 mock；
- `music_playback`：仅将 `Vehicle.playing` 设为 true/false，回复“模拟播放/暂停”；
- 无队列、当前曲目、上下首、进度、音量联动、合法音频播放（浏览器端可能另做模拟音源）。

### 可复用能力
- 搜索结果稳定 ID、来源标注、确定性排序；`playing` 进入 Vehicle/Operation/undo；
- m6-29 的 planner 额外搜索问题在模型/规划层，不是 `music_search` 本身；CORE-01 要修规划。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| MUS-A01 | P0 | 无当前曲目/队列/选择项状态；`playing` 单独无法表达“播放哪首” | `base_tools.py:72-75`、`Vehicle.playing`；M3“换一个歌手/就这个”难闭环 |
| MUS-A02 | P1 | 无 next/prev/暂停后恢复/播放进度控制 | 无工具；MEDIA-02 |
| MUS-A03 | P1 | `music_playback` 不校验/记录被播放曲目，也无 UI 稳定 ID 联动 | 无 item/id 参数；MEDIA-03 |
| MUS-A04 | P1 | 无合法音频资源/浏览器音频策略；仅文字 mock | MEDIA-04；决赛若要求可听需 ZCode 音频方案 |
| MUS-A05 | P1 | TTS/提醒/音乐优先级未在服务契约中表达 | MEDIA-05；VOICE-07 |
| MUS-A06 | P0 | 偏好/记忆可能触发额外 `music_search`（m6-29 真实失败） | 历史证据；CORE-01/MEDIA-01 |

### 数据来源与限制
- 15首自造目录；无真实流媒体、无版权音频；不查询第三方；`music_search` 只读。

### 行业可增加功能
播放队列/当前曲目/上下首/收藏、基于授权的本地音频、音源优先级、语音点歌澄清、
播放与车控/氛围灯联动、偏好长期记忆（需授权）、行车低干扰。

### 跨域联动
车控（音量/播放）、UI（卡片/音频控件）、语音（TTS 打断/优先级）、记忆/偏好、
M3 指代（“就这个”选择列表项）。

### 所需公共契约
`MediaQueue/PlaybackState`（在 Vehicle 同一权威状态中，或单独 session media state 但要明确唯一性）；
`MediaItem` 引用稳定 ID；`media_play/select/next/pause` 工具参数；TTS/媒体优先级事件；
来源/合法素材标注；长偏好需 owner 授权。

### 测试方案
- 正常搜索/空结果/过滤/排序/中文/大小写/长度；
- 播放/暂停/上下首/切歌时状态与 UI、undo；m6-29 规划回归（不得额外 search）；
- 音频不可用降级；TTS 与媒体优先级；主副驾权限。

## 4. 导航（Navigation）

### 当前真实实现
- `navigation_poi`：live AMap text_search（city 可选），只暴露 provider 返回的 distance/rating/cost/typecode；
  非 live fixture；按 distance/rating 排序，缺失值排后。
- `navigation_route`：live 必须有显式 origin；origin 先 text_search 第一条，失败 geocode_city；
  destination 先 UI target，否则 text_search 第一条；`amap.driving` 取第一条路径；返回 route item（geometry/distance/duration）。
- 非 live：fixture 匹配/城市中心模拟；明确“模拟起点/目的地”。

### 可复用能力
- live 不再伪造当前位置（D-013 精神），origin 缺失时明确说明；
- UI target 校验（只信任服务端 resolved target）；route item 有 geometry/米/秒；来源/degraded；
- text_search/driving 的解析有字段/坐标校验；GCJ-02 转换。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| NAV-A01 | P0 | 无浏览器授权定位/手动位置/明确来源统一层；live route 只要求文字 origin | `navigation.py:300-305`；MAP-01/02 |
| NAV-A02 | P1 | 同名地点/跨城消歧只取 text_search 第一条，没有候选/确认 | `navigation.py:229-241,312-315`；MAP-03 |
| NAV-A03 | P1 | 未明确区分直线距离与驾车距离；POI distance 是 provider 字段，路线 distance 才是驾车 | `navigation.py:104-124`、`amap.py:228-234`；MAP-04；用户看到“距离”可能误解 |
| NAV-A04 | P0 | 无独立持续行程状态；每次 route 是单点请求 | 无 session journey 对象；MAP-06/07 |
| NAV-A05 | P1 | 只取第一条路线，无备选/策略；无路线有效期/交通时间戳 | `amap.py:242-250` strategy=0；MAP-10 |
| NAV-A06 | P1 | 无 waypoint/multi-stop 路线；trip 逐段调用且无 route matrix | `amap.py` 只有 origin/destination；TRIP-03 |
| NAV-A07 | P1 | 无地图恢复重试/缓存；失败只是降级/错误 | `with_amap` 调用；MAP-10 |
| NAV-A08 | P2 | POI 搜索只按 city+keyword，无 near 坐标/沿路线走廊 | `NavigationQuery` 无坐标；BIZ-05 |

### 数据来源与限制
- live：高德 POI/驾车（真实但只有 provider 返回字段）；无实时路况/收费/限行保证；
- mock：fixture/城市中心/模拟路线；绝不宣称真实交通。

### 行业可增加功能
当前位置/手动位置、同名地点候选消歧、路线备选/时间/收费、持续导航状态、沿途餐饮/补能/停车、
多目的地顺序、恢复重试、真实交通/限行（若 provider 支持）、地图 UI 联动。

### 跨域联动
能源（路线距离/耗时/绕行）、行程（legs/顺序）、餐饮/停车/电影（目的地/POI）、
天气（路线/时间）、UI/地图、主动事件（偏航/延误/地图故障）。

### 所需公共契约
`LocationSource`（browser/manual/simulated/unknown + CRS + observed_at）；
`RouteLeg`/`RouteAlternative`（distance/duration/geometry/source/validity）；
持续 `JourneyState`/`TripTask`；`JourneyStop` 顺序/时间窗；错误/未知原因。

### 测试方案
- live mock transport：geocode 歧义、无 POI、缺 distance、route timeout、CRS、geometry；
- origin 来源/伪造 UI target 拒绝；同名地点确认；straight vs driving 字段；
- 持续导航：起点/停靠/重算/取消/恢复；地图故障不伪造路线；
- 真实 provider 另批授权；本轮不得调用。

## 5. 餐饮（Dining）

### 当前真实实现
- `dining_search` / `dining_detail`（按代码结构）；live AMap text_search，过滤价格/评分；缺失字段
  notes 标注“未按价格/评分过滤”；detail 需要已验证 UI target（live 不接受裸 ID）。
- 非 live：33家14城 fixture，支持城市/菜系/关键词/价格/评分/排序/limit；mock 地标/城市解析。
- 无预订/排队/下单/支付。

### 可复用能力
- 缺失字段不伪造（`_filter_real`）；价格/评分/距离来自 provider；detail 走 UI target；
- fixture 支持 mock 演示；来源/降级；排序缺失值置后。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| DIN-A01 | P0 | 无“顺路/沿途/距路线时间”能力；只有 city/keywords | `DiningQuery`、`dining.py:251-264`；BIZ-05 |
| DIN-A02 | P1 | 无营业中/可预订/排队状态；不能把“建议”当真实预约 | 无字段；BIZ-08 |
| DIN-A03 | P1 | live 价格/评分缺失时只提示，不提供显式 unknown 字段/排序策略 | `dining.py:201-226`；BIZ-04 |
| DIN-A04 | P1 | 无与停车/导航/行程联动；无法做“吃饭+停车+路线” | 无跨域接口；BIZ-06 |
| DIN-A05 | P1 | 位置搜索无坐标/路线走廊，`distance_m` 依赖 provider、可能缺失 | `DiningQuery` 无坐标 |
| DIN-A06 | P2 | 无菜单/菜系细分/过敏原/人均价格时间有效性 | fixture 只有 cuisine/price/rating；餐饮真实应用不足 |

### 数据来源与限制
- live：高德餐饮 POI（真实名称/地址/价格/评分若返回）；无营业状态/预订/排队；
- mock：33家自造餐厅，价格/距离不是实时；不得用于真实预订承诺。

### 行业可增加功能
沿途餐饮、按到达时间筛选营业、停车联动、电影/景点组合、过敏原/偏好（授权）、
“建议/已预订”区分、价格有效期、电话/导航一键联动（不真实下单）。

### 跨域联动
导航/行程（legs/到达时间）、停车（餐厅停车场）、电影（晚餐+电影）、天气/能源（长途停靠）、
M1 隐式“嗓子干”餐饮 mock。

### 所需公共契约
`DiningCandidate` 类型化字段（price/rating/open_hours/unknown、source/validity、coordinates）；
`RouteCorridor`/near 查询；`BookingIntent`（建议 vs 确认，禁止真实交易）；跨域组合任务。

### 测试方案
- 正常/价格边界/评分缺失/空结果/中文关键词/排序/limit；
- 到达时间/营业时间窗口（未来实现）；无位置时明确 unknown；
- 不得声称预订；与停车/导航组合；mock/live 来源标签。

## 6. 补能（Energy：充电/加油）

### 当前真实实现
- `energy_charging_search`：live AMap text_search（keywords 充电站 + near），只返回 distance/rating/cost/typecode；
  `connector/min_available` 在 live 被明确提示未过滤；非 live fixture 12站/6城，含快慢桩/可用数/价格/接口。
- `energy_station_detail`：live 必须 UI target，不能裸 ID；mock 可按 ID；详情来自已知 attributes。
- `energy_fuel_search/detail`：live 加油站 POI；油价/枪位标注未知（`FUEL_NOTE`）；mock 28站/14城。
- **没有任何 SOC/电池/可达性/补能需求/候选评分/路线规划**；这是“站点搜索”而非能源算法。

### 可复用能力
- 缺失字段标注 unknown（live）；UI target 防伪造；来源/降级；fixture 包含完整 mock 字段供演示；
- 工具参数（city/near/connector/min_available/sort/limit）和稳定排序可复用。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| ENE-A01 | P0 | 无车辆 SOC/容量/能耗/安全余量/可达性 | 无能源模型；NEW-10/TRIP-04 |
| ENE-A02 | P0 | 无补能需求/电荷/充电时间/费用计算/候选筛选 | `energy.py` 只搜索；NEW-11/TRIP-05 |
| ENE-A03 | P0 | 高德未返回空闲桩/功率/价格/状态时，只能整条未知；当前无类型化 unknown 字段 | `_amap_attributes` 只返回 distance/rating/cost/typecode；TRIP-07 |
| ENE-A04 | P1 | live connector/min_available 被忽略但查询接口仍接受；用户可能以为已过滤 | `energy.py:232-237`；需明确“未过滤/未知” |
| ENE-A05 | P1 | 无路线绕行/预计驾驶时间/到达安全电量/用户偏好评分 | 无契约/算法；TRIP-06 |
| ENE-A06 | P1 | 无充电站可用状态/营业时间/接口兼容性验证；无法宣称“可立即充电” | 高德字段限制；必须未知 |
| ENE-A07 | P2 | 加油价/枪位也是未知；mock fuel 价格可能被误当实时，需 TTL/来源标注 | `energy.py` 的 FUEL_NOTE/fixture；BIZ/演示风险 |

### 数据来源与限制
- 车辆参数（SOC/容量/能耗）是模拟；路线距离/时间来自真实 AMap（未来 live）；
  站点可用性/功率/价格/空闲桩/接口是高德**可能不提供**的字段，未知，不允许模型补造；
- mock fixture 的 price/available 仅演示，不是实时数据。

### 行业可增加功能
可达性硬约束、按到达 SOC/绕行/时间/费用/可靠性/偏好排序、充电时间/费用估算、
多候选失败替代、充电站状态未知降级、沿途补能、低电量主动提醒/确认执行。
（参考 Tesla Trip Planner 的“到达电量/充电时间/充电站停靠”产品思路；本方案只做工程简化模型，
不宣称量产级续航预测。）

### 跨域联动
车辆（SOC/容量/能耗/位置）、导航/行程（路线/绕行/legs）、天气（能耗修正）、
停车/餐饮/电影（停靠时间）、主动事件（低电量/路线不足/站点不可用）。
业务模块不得自行改 SOC；充电/补能动作必须进入统一确认/执行入口。

### 所需公共契约
`EnergyState/EnergyEstimate`、`RouteLeg`、`ChargingStationCandidate`（unknown 字段）、
`ChargingConstraint`、`ChargingPlan`、`JourneyPlan`；站点数据来源/有效期；错误语义；
`Vehicle` 扩展（SOC/容量/能耗）；事件/确认。

### 测试方案
- 正常/临界余量/恰好安全余量/低于余量/无可达站/容量未知/能耗未知/路线缺失；
- 多候选归一化评分/用户偏好冲突/价格未知/可用状态未知/站点不可用/服务失败；
- 多事件连续/动态重规划；模型不得补造未知字段；补能动作未确认不得写状态。
- 本轮算法原型已覆盖部分（见 algorithm/evidence）；正式实现测试在 F2/F3。

## 7. 电影票务（Cinema）

### 当前真实实现
- 100% mock fixture：7 movies/6 cinemas/17 showtimes；`cinema_movies` 按 rating 排序；
  `cinema_showtimes` 按 movie/city/prefer_time 过滤；`cinema_seats` 确定性 SHA256 约80%可用；
  `cinema_book` 模拟锁座，返回 seat item/booking ID/总价，明确“不真实支付/出票”。
- 无真实影院 API/交易；无持久化锁座状态；同一 show/seat 重复调用会返回同一 block。

### 可复用能力
- 确定性可用座位、行/列/座号稳定 ID；UI target/座位选择；模拟锁座语义清晰；
- 电影/排片/影院 fixture 可扩展；无支付/不得声称购买。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| CIN-A01 | P1 | cinema fixture 无经纬度，无法做影院导航/停车/行程联动 | `cinema.json` cinema 字段只有 id/name/city/address；MEDIA-06 |
| CIN-A02 | P1 | `cinema_book` 不持久化锁座/不幂等；重复调用同 block，无法取消/过期/重选 | `cinema.py:279-308`；MEDIA-06/07 |
| CIN-A03 | P1 | 无电影开场时间与行程/晚餐/到达时间约束匹配；`prefer_time` 只是简单 start 过滤 | `CinemaShowtimes`；TRIP/cinema 联动缺 |
| CIN-A04 | P2 | 无影院设施/停车/交通/评分/距离等真实应用信息 | fixture 有限；行业功能 |
| CIN-A05 | P0 | 票务必须明确模拟、不交易；当前文字清楚，但契约无 booking 状态/防止重复购买模型 | `cinema_book` 文本；需任务契约明确 |

### 数据来源与限制
- 全部自造 mock；无真实交易/出票/支付/座位锁定；不能承诺可购；赛事要求 Mock 合规。

### 行业可增加功能
电影+晚餐+停车组合、开场时间/到达时间约束、影院位置/导航、选座确认/超时释放、
“锁座模拟/待确认/已取消”状态、无障碍座位、票价/费用明细、票务合规声明。

### 跨域联动
行程（开场时间/到达/停车）、餐饮（晚餐）、导航/地图、支付禁止、主动提醒（出发时间）。

### 所需公共契约
`CinemaCandidate` 增加坐标/影院 ID/时间/价格/来源；`BookingIntent/BookingState`（模拟状态、幂等、
有效期、取消）；座位选择与 UI 稳定 ID；`JourneyStop` 关联电影。

### 测试方案
- 电影/排片过滤、同场次/座位确定、相邻座位边界、无相邻座位、重复锁座幂等/明确模拟；
- 不产生真实订单/支付；与行程时间/位置组合；UI 座位指代；
- 16:9/窗口尺寸前端另测。

## 8. 停车（Parking）

### 当前真实实现
- `parking_search`：live AMap text_search 停车场；只暴露 distance/rating/cost/typecode；
  非 live fixture 12/6城，含总/空位/价格/24h。
- `parking_detail`：live 要 UI target，mock 可按 ID；详情 attributes 渲染未知字段。
- 无停车预约/无空位实时保证；mock 的 available_spaces 是 fixture 数据，非实时。

### 可复用能力
- 缺失字段不伪造（live `_amap_attributes` 无 available_spaces/total_spaces）；
- 详情 UI target 防裸 ID；排序/limit；来源/降级。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| PAR-A01 | P0 | live 无空余车位/营业状态/价格时未类型化 unknown；用户可能以为有数据 | `parking.py:99-106`；BIZ-07 |
| PAR-A02 | P1 | AMap `cost` 被映射为 `price_cny` 并显示“元/小时”，但 provider 的 cost 语义未必是停车小时价 | `parking.py:99-106,198-199`；可信价格风险，需明确 unknown/字段语义 |
| PAR-A03 | P1 | 无“建议 vs 真实预约/保留车位”；没有停车任务状态 | 无工具；BIZ-08 |
| PAR-A04 | P1 | 无与导航/餐饮/电影/行程联动（目的地停车场、到达时间） | 无跨域接口 |
| PAR-A05 | P2 | 无停车费用上限/时长/充电桩/无障碍/入口信息；真实应用价值有限 | fixture 字段有限 |

### 数据来源与限制
- live：高德停车场 POI（名称/地址/可能 cost/rating/distance）；空位/营业/可靠价格未知；
- mock：12个自造停车场；available_spaces 不是实时；不得声称可预约。

### 行业可增加功能
到达时预估空位（必须标注推算/未知）、价格时段/上限、停车+充电、停车+餐饮/电影、
导航到停车场入口、预约仅建议不真实保留、离场提醒/费用估算。

### 跨域联动
行程/导航（终点/到达时间）、餐饮/电影（停车）、能源（充电停车）、主动事件（无空位/价格高）。

### 所需公共契约
`ParkingCandidate`（available/total/price 的 unknown 语义、observed_at、source）、
`ReservationIntent`（建议/确认/模拟）、停车时长/费用；`RouteStop` 关联停车场。

### 测试方案
- 空位缺失/价格缺失/营业未知/无结果/超时/降级；价格字段语义测试；
- 禁止声称预约/空位；与导航/餐饮组合；任务状态幂等/取消。
- 真实高德 verification 另批，本轮不调用。

## 9. 行程规划（Trip）

### 当前真实实现
- `trip_plan`：live 需显式 origin；逐站 `text_search` + `amap.driving`；固定 `START_MINUTE=9*60`；
  到站=clock+travel；停留由 typecode/POI 类型估算；`TripPlan` 支持 destination/city/origin/stops(≤5)/days(1-3)；
  mock 5模板/城市中心；live `days` **实际未使用**。
- 输出 itinerary items + route items + 文本；缺失 stop 明确 partial；无能源/补能/时间窗/顺序优化。

### 可复用能力
- 真实 AMap POI/route 解析；origin 缺失时明确要求（不伪造）；partial stop 提示；
- route item geometry/distance/duration；稳定 ID；mock 模板用于演示；错误/degraded 语义。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| TRIP-A01 | P0 | 固定 09:00 出发；无用户指定出发/必须到达时间 | `trip.py:38,334`；TRIP-01/02 |
| TRIP-A02 | P0 | 无多目的地顺序/可选/不可变顺序约束；stops 全部固定中间点 + destination | `trip.py:313-353`；TRIP-03 |
| TRIP-A03 | P0 | 无能源可达性/安全余量/补能协同 | 无输入/算法；TRIP-04/05 |
| TRIP-A04 | P0 | 无补能站未知状态处理/不能宣称可立即充电 | 无能源；TRIP-07 |
| TRIP-A05 | P1 | live 忽略 `days`，无跨午夜/多日/时间冲突 | `_real_trip_plan` 未读 args.days；TRIP-08 |
| TRIP-A06 | P1 | 停留时长固定估算，不可用户指定；无营业时间/天气/交通动态 | `_stay_minutes`；TRIP-02 |
| TRIP-A07 | P1 | 逐leg串行 AMap 调用，无 route matrix/缓存/失败替代；无独立持续行程状态 | `trip.py:337-353`；MAP-06/07/NEW-12/13 |
| TRIP-A08 | P2 | 无用户费用/时间偏好、候选方案比较、无可行方案解释 | 无约束/评分；TRIP-06 |

### 数据来源与限制
- live：真实 AMap POI/route 距离/时间；停留/到站为代码估算，不是实时交通承诺；
- mock：5模板固定停留/距离；不能当作真实行程。

### 行业可增加功能
出发/到达时间窗、多目的地顺序/可选/必选、停留时间、充电/餐饮/电影/停车组合、
时间/费用/绕行偏好、多日跨午夜、动态重规划、无方案解释、地图/任务 UI 同步。

### 跨域联动
导航/能源/餐饮/电影/停车/天气/车辆（SOC/位置）/主动事件/持续任务。
**任何充电/车控写入必须进入统一安全和确认入口，业务模块不能直接改状态。**

### 所需公共契约
`JourneyRequest/Constraints/Stop/Plan`、`RouteLeg/Alternative`、`EnergyEstimate`、
`ChargingPlan`、`TaskRecord/TaskState`、`ScenarioEvent`；路线/站点来源与有效期；
无方案错误语义；前端任务/地图 contract。

### 测试方案
- 固定出发/到达/多停靠/顺序/可选/停留/跨午夜/能源不足/需要补能/无可行；
- 动态路线变化/新增停靠/取消/延误/地图失败；偏好冲突；
- 不写死 09:00；不伪造 SOC/充电/路线；与 UI/任务中心联动。

## 10. 车辆手册问答（Manual）

### 当前真实实现
- 自造14篇手册；`manual_search` 用 phrase/parts/bigram 对 title/keywords/body 做 count 评分；
  `manual_read` 支持 UI target/ID/section；空结果明确；全程 mock，不联网。
- 无真实厂商手册/版本/章节/文档来源元数据（只有 section/page/title/body/keywords）。

### 可复用能力
- 自造资料可合法演示；确定性检索；UI target；来源标注“自造模拟”；无需付费；
- 可扩展关键词/章节/诊断条目。

### 确认缺陷
| ID | 等级 | 缺陷 | 证据/影响 |
| --- | --- | --- | --- |
| MAN-A01 | P1 | 无来源版本/厂商/适用车型/生效日期/编辑审核；不能作为真实官方手册 | `manual.py`、fixture；TRIP-09 |
| MAN-A02 | P1 | 检索为字符命中，无同义/章节/相关度/无法回答置信度 | `manual.py:53-70`；TRIP-10 |
| MAN-A03 | P1 | 无与车辆模拟异常/故障码/低电量/充电联动的诊断路径 | TRIP-11；车辆异常 CAR-14 |
| MAN-A04 | P2 | 无引用原文片段/页码/长文档分块/权限 | 内容有限；行业功能 |

### 数据来源与限制
- 14篇自造 mock；不是厂商官方手册；不能用于真实安全维修建议；需明确免责声明。
- 无版权问题（自造）；真实手册需授权。

### 行业可增加功能
按车型/年款/章节检索、同义词/多语言、故障码→原因→处理方案、引用原文/页码、
车辆异常/低电量联动、无法回答→建议人工/4S，不编造。

### 跨域联动
车辆异常/车控/能源（故障灯/低电量）/行程（安全提示）/主动事件/手册阅读 UI。

### 所需公共契约
`ManualArticle`（source/version/model/applicable_years/section/page/updated_at）、
`ManualAnswer`（引用/置信度/无法回答原因）；与 VehicleFault/ScenarioEvent 关联。

### 测试方案
- 正常/同义/空结果/章节/ID/UI target/无效 target；不得编造内容；
- 与故障码/能源事件联动；来源/版本展示；不冒充厂商官方手册。

## 11. 十域跨域联动关系矩阵

| 上游/输入 | 下游/动作 | 当前是否已有 | V4 需要的接口 |
| --- | --- | --- | --- |
| 天气 | 车控（关窗/循环/除湿） | 部分条件 executor，无车窗 | 类型化条件/事件 + 统一执行 |
| 天气 | 行程/能源（出发窗口/能耗） | 无 | WeatherObservation/Forecast + EnergyInput |
| 导航路线 | 能源可达/补能候选 | 无 | RouteLeg + EnergyEstimate + ChargingCandidate |
| 车辆 SOC/位置 | 导航/能源/行程 | 无 | Vehicle 扩展 + Journey state |
| 餐饮/停车/电影 | 行程顺序/停留 | 无 | JourneyStop/POI 类型/时间窗 |
| 音乐/UI 选择 | 车控/媒体状态 | 部分 UI target / playing | PlaybackState + stable item IDs |
| 车辆异常/低电量 | 手册/主动提醒 | 无 | Fault/Event + Manual/Notification |
| 任务/规则 | 统一执行/安全确认 | 无 | TaskRecord/ScenarioRule/ActionPolicy |
| 地图/服务故障 | 降级/重规划/事件 | 部分 domain fallback | ProviderStatus/Error + Event |

## 12. 十域优先级建议（F2/F3）

**P0 先做（不改变评分闭环安全）**：
1. CAR-01/09/10/11/12/13/15/16：同一 Vehicle 扩展 + 初始读取 + 事务/撤销/记忆；
2. TRIP-01/02/03/04/05/07 + NEW-10/11/12/13：出发时间、停靠/顺序、能源可达、补能候选、
   未知站点、跨域行程、动态重规划；
3. 地图定位/来源（MAP-01/02）、天气观测时间/有效期（BIZ-01/03）、站点/停车/价格未知处理
   （BIZ-07、TRIP-07）；
4. 契约：来源有效期、能源/路线/候选、事件/任务、错误语义。

**P1 第二批**：AC/风量/座椅/车窗/氛围灯、音乐队列/播放状态、餐饮/停车/电影与行程联动、
天气预报、手册元数据/检索、A2/A5 配合 UI。

**P2 第三批**：异常模拟、车门/天窗、语音优先级/合法音频、更多行业功能；
必须保持零真实交易、Mock 标注和预算边界。
