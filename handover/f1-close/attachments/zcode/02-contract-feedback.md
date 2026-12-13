# F1 公共契约反馈(前端/语音视角,供 Codex 契约冻结参考)

- 提出方:ZCode(W08 语音 / W09 UI / W14 任务UI / W16 实机)
- 依据基线:b32fcb3(产品树=e19aeb0),已实读 `drivemind/api.py`(全部 6 端点)、`frontend/src/v3/contracts.ts`(787 行生成契约)、`frontend/src/v3/*` 全部源码
- 性质:F1 契约状态为 draft,以下是前端消费端必需的最小字段与接口需求;均为**新增可选字段/独立接口**,不破坏 v3 /turn 兼容
- 最高优先级已标 ★(缺了则 W09/W14/W16 的 P0 项无法实现)

## 0. 总原则(与 CONTRACT.md 对齐)
1. 全部新模型走 Pydantic → OpenAPI → 生成 TS(`scripts/generate-v3-contract.py`),禁止手写漂移。
2. 所有权威状态(车辆遥测/任务/规则/确认/通知/行程)只来自服务端;前端零本地权威写。
3. 未知一律 `null` + `source` + `observed_at`,前端会为"真实/模拟/估算/未知/降级"做显式标注(状态色彩规范见 03 设计文档)。
4. 事件与用户请求共享同一状态、锁与事务(CONTRACT.md 已定);前端要求 **turn 响应与事件携带相同 revision**,用于去重。

## ★1. 会话快照(修复"刷新即全丢")— UI-14 / ROB-09 / CAR-15
现状:`onMounted` 只调 `GET /api/v3/health`;turns/view/vehicle/行程/任务全部丢失,刷新后前端是空壳。

需求:
```
GET /api/v3/session/{session_id}/snapshot   (或 GET /api/v3/state?session_id=…)
→ {
  schema_version, server_time,
  session_id,
  vehicle: VehicleTelemetry,          // 见 §2
  view: ResultView | null,            // 与 /turn 响应中的 view 同构
  journey: JourneyPlan | null,        // 见 §5
  tasks: { active: TaskRecord[], pending: …, history: TaskRecord[](最近N条) },
  rules: ScenarioRule[],
  notifications: Notification[](未读/未过期),
  confirmations: ActionConfirmation[](待决),
  speech: { asr: ServiceStatus, tts: ServiceStatus },   // 见 §7
  event_cursor: int                   // 最新事件序号,用于续传
}
```
- 无 session_id(刷新后 localStorage 仍留有)时可省略,前端凭 localStorage 恢复;`session_expired` 返回 410,前端按新会话处理。
- 该端点必须幂等、廉价(不触发 LLM、不触发外部服务)。

## ★2. 事件通道(车辆模拟推进、任务触发、通知都靠它)— ROB-09 / CAR-13 / NEW-02
现状:前端零事件通道;车辆状态只在每次 POST /turn 后变化;DSH 的模拟车速/位置/低电量事件前端永远看不到。
**重要事实(实读核实)**:v1 产品树已有完整先例可参考——`backend/main.py:86-117` 的 `@app.websocket("/ws/events")`(origin 校验+订阅 simulator 广播),前端 `frontend/src/services/websocket.ts`(自适应 ws/wss、onclose 后 1500ms 自动重连)+ `stores/vehicle.ts` 消费 `vehicle_state` 事件。v3 可直接沿用该 WS 模式扩展事件类型,或改 SSE;通道技术由 Codex 定夺,**必须补齐 cursor 续传语义**(v1 先例没有,断线重连后只能整页重载)。

需求(SSE 或复用 v1 WS 模式均可):
```
GET /api/v3/events?session_id=…&cursor=…        (text/event-stream;WS 则在首条消息握手)
  data: { event_id, type, occurred_at, revision, payload }
  type ∈ {
    vehicle.updated   { vehicle: VehicleTelemetry },        // 遥测任何变化
    journey.updated   { journey: JourneyPlan },
    task.updated      { task: TaskRecord },
    rule.updated      { rule: ScenarioRule, deleted?: bool },
    notification.created { notification: Notification },
    confirmation.updated { confirmation: ActionConfirmation, resolved?: 'executed'|'expired'|'rejected'|'stale' },
    service.health    { component: 'model'|'map'|'asr'|'tts'|'location', status, reason? },
    session.snapshot_required                              // 服务端要求前端重拉快照(重连/过期)
  }
```
- `event_id` 为会话内单调递增整数;断线重连带 cursor,服务端补发或返回 `session.snapshot_required`。
- 无网络/后端停机时前端按可见症状降级(顶部连接状态条),恢复后先 snapshot 再续事件。
- 竞态约束:同一变更不得同时以"turn 响应内嵌新状态"和"事件"两种形式造成 UI 双跳;前端按 `revision` 高者生效、相同 revision 忽略事件。请服务端保证 revision 与 event_id 一致推进。

## ★3. VehicleTelemetry(车辆/能源中心的数据底座)— CAR-01..16 / UI-04
现契约 `Vehicle` 仅 {revision, temperature_c, volume, climate∈3值, playing},无法承载决赛车辆中心。建议扩展(全部可空,未知不猜):

```jsonc
VehicleTelemetry {
  revision: int,                       // 单调递增,所有写入口共同推进
  drive_state: "parked" | "driving",   // CAR-12;前端据此切换行/驻车信息密度
  speed_kmh: number|null,              // CAR-13,driving 时有效
  position: { longitude, latitude, crs: "gcj02"|"wgs84",
              source: "simulator"|"browser"|"manual"|"unknown", observed_at }|null,  // MAP-01/02
  energy: {
    soc_percent: number|null,          // CAR-09
    battery_capacity_kwh: number|null, // CAR-10
    consumption_kwh_per_100km: number|null,
    range_km: number|null,             // CAR-11(估算值,前端标"估算")
    range_basis: "estimated"|"unknown",
    charging: { status: "idle"|"charging", target_soc, eta_minutes }|null
  },
  climate: {
    ac_on: boolean,
    driver_temp_c: number,             // CAR-01 主副驾独立
    passenger_temp_c: number,
    fan_speed: int|null,               // CAR-02 0–7
    mode: "comfort"|"fan"|"dry",       // 兼容旧枚举
    recirculation: "on"|"off"|"auto"|null   // CAR-03
  },
  seats: { driver: {heat:0|1|2|3, ventilate:0|1|2|3}, passenger: {…} },  // CAR-04
  windows: { front_left:0-100, front_right:0-100, rear_left:0-100, rear_right:0-100 }, // CAR-05
  ambient_light: { on: boolean, brightness: 0-100 },                        // CAR-06
  volume: 0-100,
  media: { playing: boolean, track_title: string|null, artist: string|null,
           queue_position: int|null, source: "mock"|"real" },              // MEDIA-02/03
  sources: { [field_group]: "simulator"|"real"|"cache"|"mock" },  // 分组级来源
  observed_at: string                                   // 遥测整体观测时间
}
```
- 旧 `Vehicle` 字段全部保留(temperature_c/volume/climate/playing 映射进新结构并继续下发),旧评测兼容。
- 若部分字段 F1 阶段 DSH 未实现,允许 `null` + capability 列表(见 §9),前端按能力渲染,不做假开关。

## ★4. 确定性车控入口(快捷控件不能再用自然语言绕 /turn)— PATH-05 / SAFE / UI
现状:VehiclePanel 快捷控件拼中文句子走 `/api/v3/turn`(如"再低一度"),依赖 NLU 措辞、可能在 3→10 域评测中误入慢路径,且每击产生一条对话气泡污染界面。

需求:
```
POST /api/v3/vehicle/control
{ session_id, action: "climate.set_temp"|"climate.fan"|"climate.mode"|"media.play"|"media.pause"
  |"media.volume"|"seat.heat"|"seat.ventilate"|"window.set"|"ambient.set",
  params: {...}, request_id: uuid, ui?: ViewReference }
→ { status: "applied"|"rejected"|"confirmation_required",
    vehicle: VehicleTelemetry, revision,
    confirmation?: ActionConfirmation, error_code?: string, reason?: string }
```
- 必须复用 Executor + ActionPolicy + session 锁(与 /turn 同一权威入口,只是零 LLM 确定性路径)。
- `action` 枚举 = ActionPolicy 白名单键;未授权/未知 action 返回 `rejected`,不允许前端发明能力。
- request_id 幂等:重复提交返回首次结果(防双击重复写)。
- 该入口同样产生对话侧的执行记录(trace),但不向前端强制生成对话气泡;前端把车控操作渲染为"车控记录"轻量条目。

## ★5. JourneyPlan(持续行程,地图不依赖最后一轮)— MAP-05/06/07 / TRIP / UI-03
现状:地图条目仅来自 `last.answer.view.cards`,下一轮无地图结果时路线直接消失(已实测源码确认,Cockpit.vue:71-100)。

```jsonc
JourneyPlan {
  journey_id, revision,
  status: "planning"|"active"|"paused"|"completed"|"cancelled"|"failed",
  title, origin: Place, destination: Place,
  waypoints: [{ place: Place, stay_minutes, leg_index, purpose: "charge"|"dining"|"parking"|"stop" }],
  route: { distance_m, duration_s, traffic_status: "unknown"|"smooth"|"congested",
           geometry: { points, crs: "gcj02"|"wgs84" }, source, fetched_at }|null,  // 离线时 null
  energy: {
    start_soc: number|null,
    arrival_soc_estimates: [{ waypoint_leg_index, soc_estimate, sufficient: boolean| null }],
    charging_stops: [{ station_id, name, location, predicted_soc_in, charge_minutes,
                       price_cny| null, piles_available| null }],   // 未知一律 null,前端标"未知"(TRIP-07)
    safety_margin_percent
  }|null,
  constraints: { arrival_deadline: string|null, min_arrival_soc: number|null },
  alternatives: [RouteSummary](≤3),   // MAP 备选
  updated_at
}
```
- 语义:turn 中涉及行程的操作返回 `journey`(内嵌)+ `journey_id` 引用;此后行程演进经 `journey.updated` 事件推送,前端地图与"行程"页签常驻该对象,直到用户取消/完成。
- Place 需要 `{name, longitude, latitude, crs, address?, poi_id?}`;同名消歧(MAP-03)由后端负责,前端只显示 `disambiguation_hint`(如"上海市 · 浦东新区")字段——请加 `Place.display_context: string|null`。
- 重规划(MAP-07/NEW-13)以新 revision 的 journey 对象整体下发,前端做 diff 高亮(变更的停靠点/补能站)。
- 离线(MAP-09):`route=null` + `offline_sketch: {distance_m直线, duration_s估算, basis:"straight_line"}` 由后端给出(不许前端自造),前端绘制明确标注"本地示意"的直线示意图。

## ★6. TaskRecord / ScenarioRule(任务与场景中心)— UI-05 / NEW-04..09 / W11/W14
```jsonc
ScenarioRule {
  rule_id, name, enabled, owner: "driver"|"passenger"|"shared",
  conditions: [{ domain: "weather"|"energy"|"time"|"vehicle"|"location",
                 field, op: "lt"|"lte"|"gt"|"gte"|"eq"|"changed_to",
                 value, display_text }],        // display_text 由后端给,前端不自行反推 NL
  actions: [{ op, params, display_text, risk_level }],
  cooldown_seconds, expires_at|null, created_at,
  last_triggered_at|null, trigger_count, created_from: "nl"|"ui"
}
TaskRecord {
  task_id, title,
  state: "draft"|"pending"|"active"|"triggered"|"running"|"completed"|"failed"|"paused"|"cancelled"|"expired",
  rule_id|null, created_at, trigger: { type:"time"|"event", at|condition_summary },
  next_eval_at|null,           // "等待触发"倒计时必需
  last_run: { at, status, summary, trace_id }|null,
  attempts, idempotency_key,
  requires_confirmation: boolean,
  progress: { step_index, total_steps, current_step_text }|null   // 复合任务进度(CORE-06/07)
}
```
- 场景创建流:`POST /api/v3/rules/preview` {session_id, nl_text} → 结构化草稿+校验错误(不落库) → UI 展示条件/动作预览卡片 → 用户确认 `POST /api/v3/rules` {draft} → rule_id。也可经 /turn 创建(turn 返回 rule_draft 卡片),但落库仍需显式确认接口,防止"未授权不写"。
- 启停/删除:`POST /api/v3/rules/{id}/enable|disable`、`DELETE /api/v3/rules/{id}`;全部产生 `rule.updated` 事件。

## ★7. 语音状态探测接口(修复"一次故障永久降级")— VOICE-03/10/11 / W08
现状(已实读源码确认):前端 `asrCloudDown`/`ttsCloudDown` 一旦置 true **整个会话永不恢复**,且把"端点未部署(404)"、"网络不可达"、"临时 5xx"混为一谈(Cockpit.vue:177、280-281;api.ts postTts null);唯一恢复手段是刷新页面。

需求:
```
GET /api/v3/speech/status
→ { asr:  "available"|"not_configured"|"unavailable",   // unavailable 附 reason 枚举
    tts: "available"|"not_configured"|"unavailable",
    checked_at, mode }
```
- 前端降级策略改为:失败立即降级 + **后台指数退避探测**(30s/60s/120s/300s),探测成功即自动恢复云语音;不再永久闩死。`not_configured`(404/未配置)不重试探测,显示为配置问题而非故障。
- 建议把 `speech` 状态并入 §1 快照 + §2 service.health 事件,则探测端点可省;二选一即可。
- ASR/TTS 分段时延(VOICE-09):ASR 响应 JSON 增加 `processing_ms`;TTS 响应头增加 `X-TTS-Latency-Ms`(或 JSON 元数据)。前端在技术详情抽屉展示分段耗时。
- 打断播报(VOICE-06)是纯前端行为,无需契约;但主动提醒需要 `Notification.speak_text: string|null`,供 UI 在播报层区分"提醒播报/普通回复播报"优先级(VOICE-07)。

## 8. Notification(主动提醒与确认)— UI-06 / NEW-14..17
```jsonc
Notification {
  notification_id, priority: "critical"|"high"|"normal"|"low",
  category: "energy"|"weather"|"task"|"safety"|"media"|…,
  title, body, speak_text: string|null,
  created_at, expires_at|null, suppress_until|null,
  requires_confirmation: boolean, confirmation_id: string|null,
  related: { task_id?, journey_id?, turn_id? },
  state: "active"|"dismissed"|"rejected"|"expired"      // NEW-16 拒绝后抑制需回传
}
```
- UI 策略:critical=弹窗+打断播报;high=横幅+播报;normal=toast;low=任务中心角标。行驻车差异(NEW-15)由前端按 drive_state 降级展示,但 critical 永不静默。
- `POST /api/v3/notifications/{id}/dismiss` {decision:"dismiss"|"reject"} → 服务端记录抑制策略。

## 9. ActionConfirmation(确认闭环)— SAFE-03/04 / UI
现有确认在对话内进行;结构化确认需要:
```jsonc
ActionConfirmation {
  confirmation_id, created_at, expires_at,        // 服务端强制过期
  action_display: { title, params_summary },       // 人类可读,前端不拼参数
  risk_level: "low"|"medium"|"high",
  bound: { session_id, turn_id, action, params_fingerprint },   // SAFE-03
  state_version: int,                              // 确认执行前复检的最新状态版本(SAFE-04)
  source: "user_turn"|"rule"|"notification"
}
POST /api/v3/confirmations/{id}/decision {decision:"confirm"|"cancel"|"reject", request_id}
→ { status:"executed"|"expired"|"stale"|"rejected", reason?, vehicle?, task?, revision }
```
- `stale` 时返回 `latest_state` 摘要,前端展示"状态已变化,请重新确认"。
- 播报与 UI 都以 `action_display` 为准;`params_fingerprint` 防止确认时参数已被篡改。

## 10. 错误码与幂等(ROB-04/07 / UI-13)
- TurnRequest 增加可选 `client_request_id: uuid`;服务端 10 分钟窗口内幂等返回首次结果。
- TurnResult.error 建议结构化:`{ code, message, retryable }`,code 枚举:`model_unavailable|timeout|tool_failure|safety_rejected|session_expired|invalid_request`。前端按 retryable 决定"重试"按钮;按 code 区分"服务故障/模型故障/被安全策略拒绝"(ROB-03)。
- 服务端整轮总超时(CORE-08)必须存在,前端 fetch 才能依赖有限时长;前端侧另设取消按钮(AbortController),取消后 UI 复位并允许重新输入。

## 11. 稳定 ID 与视图排序(UI-15 / A5)
- 同一 `view_id` 的 revision 递增时:card key 与 item id 必须保持稳定;新增条目追加、不静默重排;条目消失必须可由后端从 visible_ids/selected_id 中解析(保持现 `步骤ID.业务ID` 方案)。
- 前端将继续上报真实渲染顺序 `visible_ids` + `selected_id`(现有 ViewReference 够用,勿破坏)。

## 12. dev 测试注入入口(离线 E2E 的前提)— ROB-10 / G1 零费用
- `POST /api/v3/dev/simulate` {kind:"vehicle_event"|"rule_trigger"|"notification"|"service_fault", payload} —— 仅 dev 模式注册,显式隔离入口(ROB-10),供浏览器自动化在**零外网**条件下触发低电量、任务触发、服务故障与恢复。W16 的断网/恢复用例依赖它。
- 现有 Mock 传输机制保留;禁止任何会触到真实 DeepSeek/高德/百炼的路径被 E2E 意外调用(E2E 用 dev+mock transport)。

## 13. 明确不需要(避免过度设计)
- 不需要前端本地业务数据模型(一切以服务端为权威);
- 通道技术不限定:SSE 或复用 v1 `/ws/events` 的 WS 模式都可接受(后者已有实现与重连先例),但 cursor 续传语义必须有;
- 不需要按字段级 source(分组级即可);
- 不需要前端做能源计算(全部由 DSH 算法在服务端产出,JourneyPlan.energy 直接给结论与未知标注)。

## 附:前端侧将同步做的配套(等 F1 冻结后实施)
- `services/api.ts` 扩展:snapshot/events/control/confirmations/rules/notifications 客户端;`client_request_id` 注入;AbortController 全覆盖。
- 状态层从"computed(last.answer)"迁到独立 store(事件驱动),Cockpit.vue 变纯视图。
- 语音层重写:状态机(空闲/录音/识别/播报)+ 探测恢复 + 打断 + 分段时延统计。
