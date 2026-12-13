# F1 契约反馈补充:六项核心需求的必要性/推荐方案/缺失后果

- 定位:02 号文档的字段清单已交,本文档按总控要求对六项逐一论证,供 Codex 公共契约审查与总控独立核查。
- 每项结构:**必要性**(对应决赛编号与现行缺陷证据)→ **推荐方案**(具体契约设计)→ **缺失后果**(若 F1 冻结不含此项,W14/W16 会发生什么)。
- 现行缺陷证据均来自实读源码(基线 b32fcb3),标注文件行号。

## 1. 权威状态快照及事件推送

**必要性**
- UI-14(刷新和连接恢复)、ROB-09(事件断线恢复及快照)、CAR-15(启动读取后端初始状态)、NEW-02(模拟事件分发的 UI 呈现)全部依赖。
- 现行缺陷(实读):`Cockpit.vue:298-303` onMounted 只调 `GET /api/v3/health`;无 snapshot 端点;全仓 grep 无 v3 SSE/WS。刷新后对话/车辆/行程/任务全部丢失,后端模拟的车辆状态推进(车速、SOC 下降)前端永远不可见——只在 POST /turn 后才变化。

**推荐方案**
- `GET /api/v3/session/{session_id}/snapshot`(幂等、廉价、零 LLM):一次性返回 vehicle/view/journey/tasks/rules/notifications/confirmations/speech/event_cursor/server_time(字段清单见 02 号 §1)。
- 事件通道 `GET /api/v3/events?session_id&cursor`(SSE 或复用 v1 WS 模式,见第 2 项);事件类型 vehicle/journey/task/rule/notification/confirmation/service.health/snapshot_required(02 号 §2)。
- turn 响应内嵌新状态与事件携带**相同 revision**,前端按高 revision 生效,防止双跳。

**缺失后果**
- 刷新即空壳,评委面前"恢复能力"直接失分(UI-14 无法验收);
- 行驻车切换、低电量提醒、任务触发全部不可见,W14 任务中心与 UI-06 主动提醒无数据来源;
- ROB-09 的快照语义无法实现,断线恢复只能整页重载。

## 2. WebSocket 游标续传及断线恢复

**必要性**
- ROB-05(服务恢复重连)、ROB-09。
- 事实核查:v1 树已有完整先例——`backend/main.py:86-117` `@app.websocket("/ws/events")`(origin 校验+simulator 订阅广播),前端 `frontend/src/services/websocket.ts:28-31` onclose 后 1500ms 自动重连。**但先例没有游标**:重连后从当前状态继续,断线期间的事件永久丢失,前端只能整页重载补偿。v3 若照搬,缺陷照搬。

**推荐方案**
- 每会话 `event_id` 单调递增;客户端连接时携带 `cursor`(最后收到的 event_id);
- 服务端:有缓冲 → 补发(缓冲窗口建议 ≥256 条或 60s);超出窗口 → 发 `session.snapshot_required` 事件,客户端重拉快照后继续;
- 事件语义要求:同一变更不得既在 turn 响应又在事件中造成 UI 双跳(以 revision 仲裁);事件推送失败不得阻塞用户请求(通道与请求解耦,共享锁与事务仍按 CONTRACT.md)。

**缺失后果**
- 任何一次网络抖动/后端重启后,前端状态与服务端权威状态静默分叉:任务触发丢失、提醒丢失、车辆状态过期;
- ROB-05"恢复重连"只有 TCP 层重连,没有数据层恢复,验收时一测即穿。

## 3. 持续行程与普通结果卡片的独立状态

**必要性**
- MAP-06(独立持续行程状态)、TRIP-01..08、UI-03(地图主区域)。
- 现行缺陷(实读):地图与结果卡片全部派生自 `last.answer.view`(Cockpit.vue:27-28、71-100)——用户问完路线再问一句天气,路线和补能站从地图上**直接消失**。行程没有独立生命周期,无法承载"出发/到达/停留/重规划"。

**推荐方案**
- `JourneyPlan` 一等对象(02 号 §5):自带 journey_id/revision/status(planning|active|paused|completed|cancelled|failed)/waypoints/route/energy/constraints;
- 前端地图分两层:持久层(journey)+会话层(当前轮 view.cards 临时 POI);会话层不清除持久层;
- 变更经 `journey.updated` 事件整体下发(带 revision),前端 diff 高亮重规划差异;离线时 `route=null` + 后端 `offline_sketch`(直线示意数据由服务端给,前端不自造);
- turn 涉及行程时返回 journey 引用;此后行程演进与 turn 无关。

**缺失后果**
- "持续行程"在 UI 上不存在,MAP-06/NEW-12/13 无法验收;
- 补能站、能量约束、到达 SOC 估算随对话轮次闪现消失,TRIP 系列全部落空;
- 地图退化为"最后一轮结果的渲染器",UI-03 地图主区域无实质内容。

## 4. 语音服务健康状态接口

**必要性**
- VOICE-03(失败后的恢复重连)、VOICE-10/11(兜底与来源标注)、M5 验收。
- 现行缺陷(实读):`Cockpit.vue:176-178` `ttsCloudDown.value=true` 与 `:271-281` `asrCloudDown.value=true` 均无复位路径,且混同四种错误语义(404 未部署/网络不可达/临时 5xx/格式问题)——**一次瞬时故障 = 整个会话语音降级**,唯一恢复手段是刷新页面。M5 若遇到一次上游超时,后续全部演示走浏览器兜底。

**推荐方案(二选一,Codex 定夺)**
- 方案 A:`GET /api/v3/speech/status` → {asr, tts: available|not_configured|unavailable, checked_at};前端降级后按 30s→60s→120s→300s 封顶退避探测,成功自动恢复,not_configured 不重试。
- 方案 B(推荐):快照含 `speech` 字段 + `service.health` 事件推送(组件级 model/map/asr/tts/location)——无需新增探测端点,且恢复是**服务端主动通知**而非前端轮询;A 作为可选的轻量手动探测保留。
- 附:ASR 响应加 `processing_ms`、TTS 响应头加 `X-TTS-Latency-Ms`(VOICE-09 分段时延);`Notification.speak_text`(VOICE-07 提醒播报优先级)。

**缺失后果**
- 一次故障永久降级,M5 验收与实际演示存在翻车风险;
- "区分云/浏览器/模拟来源"(VOICE-11)有标注无恢复,用户卡在浏览器兜底不知何时恢复;
- 前端被迫轮询探测,若探测误触真实 ASR/TTS 调用还会违反零费用约束。

## 5. 确认令牌、任务状态、版本及错误码

**必要性**
- SAFE-03(确认绑定会话/动作参数/有效期)、SAFE-04(确认后复检最新状态)、SAFE-07(幂等)、NEW-07/08/09(任务生命周期/触发/幂等)、UI-13(取消重试)、ROB-03(模型故障如实区分)、ROB-04(超时)。
- 现行缺陷(实读):确认语义仅存在于对话文本;`postTurn` 无 client_request_id、无 AbortController、无超时(api.ts:64-77);TurnResult.error 是自由字符串,前端无法区分"可重试故障/安全拒绝/会话过期"。

**推荐方案**
- ActionConfirmation:`confirmation_id + created_at/expires_at(服务端强制) + action_display + params_fingerprint + bound{session_id,turn_id,action} + state_version + risk_level`;决策接口 `POST /confirmations/{id}/decision` 返回 executed|expired|stale|rejected,stale 附 latest_state 摘要(02 号 §9);
- TaskRecord:CONTRACT.md 草案已列 10 态,要求**服务端强制合法迁移**(非法迁移 4xx),并给 `next_eval_at`(等待触发倒计时)、`last_run.trace_id`、`progress`(复合任务)字段(02 号 §6);
- 版本:全部状态对象携带单调 revision;写入口(vehicle/control、rules、confirmations)接受可选 `if_revision` 或至少回显新 revision;
- 错误码:`TurnResult.error` 升级为 {code: model_unavailable|timeout|tool_failure|safety_rejected|session_expired|invalid_request, message, retryable};frontend 按 retryable 决定重试按钮,按 code 区分如实文案(ROB-03)。

**缺失后果**
- SAFE-03/04 无法闭环:过期/篡改确认仍可执行(安全红线);
- 双击/刷新重试造成重复执行与重复写(ROB-07 失败),M6 账本出现重复痕迹;
- UI 对故障只能显示原文,ROB-03"如实区分故障"与 UI-13"取消重试"无落点;
- 任务状态机若前端自行解释,W14 与 Codex 服务端语义漂移,A5 新卡片指代无法对齐。

## 6. 页面刷新和重复请求处理

**必要性**
- UI-14、ROB-07、SAFE-07;以及评测场景:评委/自动化工具在长会话中刷新页面是常态操作。
- 现行缺陷:刷新后 session_id 仅存于内存(turns 数组),localStorage 无恢复;无幂等键,网络层重试即重复 turn。

**推荐方案**
- 刷新恢复四件套:①localStorage 持久化 session_id + event_cursor;②启动时拉快照重建 UI;③TurnRequest/控制请求一律带 `client_request_id`(uuid,服务端 10 分钟幂等窗口);④确认/决策请求同样幂等(防双击确认造成双执行);
- 服务端幂等返回**首次结果**(而非 409),前端无需区分"成功"与"重复成功";
- 会话过期返回 410 + `session_expired` 错误码,前端按新会话重启流程(不静默丢历史,提示用户)。

**缺失后果**
- 刷新丢会话 + 重复请求双写,A2/ROB 系列测试直接暴露;
- 评委刷新一次,座舱空白,演示翻车;
- 自动化评测若带重试逻辑(网络抖动),会产生重复 turn,污染 M6 真实 usage 账本口径。

## 汇总:六项与决赛编号映射

| # | 需求 | 支撑编号 | 现行缺陷证据 |
|---|---|---|---|
| 1 | 快照+事件 | UI-14 ROB-09 CAR-15 NEW-02 | onMounted 仅 health;无 v3 事件通道 |
| 2 | WS 游标续传 | ROB-05 ROB-09 | v1 WS 先例无 cursor,重连即丢事件 |
| 3 | 行程独立状态 | MAP-06 TRIP-01..08 UI-03 | 地图派生自 last.answer.view |
| 4 | 语音健康接口 | VOICE-03/09/10/11 | cloudDown 永久闩死,无复位 |
| 5 | 确认令牌/任务状态/版本/错误码 | SAFE-03/04/07 NEW-07..09 UI-13 ROB-03/04 | 确认无绑定;error 自由串;无幂等 |
| 6 | 刷新+幂等 | UI-14 ROB-07 SAFE-07 | session 仅内存;无 client_request_id |
