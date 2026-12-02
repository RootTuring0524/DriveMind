# WebSocket 事件

连接 `/ws/events` 后，服务端发送当前状态。每个 `WebSocketEvent` 都包含 `type=vehicle_state`、UTC `timestamp` 和完整 `VehicleState`。成功修改时版本加一，拒绝、失败和只读请求不发布变化快照。

多步计划的每次成功写入各自增加版本。中途拒绝时，服务端保留此前成功步骤的版本与状态。

慢订阅者最多保留一个待发快照，可能跳过中间版本。重连时从服务端取得当前快照。进程重启时版本从零开始。提交命令使用 HTTP。

## 0.3.0 候选双向流

候选 `/ws/v2/events` 定义车辆状态、UI 结果集、媒体回显及转写事件，客户端回传实际播放回执。UI revision、media revision 和语音 sequence 各自独立。候选流仍待后续实现，现行 `/ws/events` 按本页原协议运行。[候选事件定义](../contracts/generated/v2/openapi.json)

初始连接、重连和实时车况事件都传完整 v2 车辆快照。用 `stream_id` 区分模拟器重启或沙盒重置，同流按 `version` 递增。客户端可携最近游标发送 `vehicle_subscribe`，用候选历史接口补查已提交操作。初始化、控车结果和历史使用同一空调、除湿与除雾字段。

音乐订阅和回执与 TTS 分开。音乐命令发出时为 pending，实际播放器回执经会话、播放器及命令绑定验证后才进入媒体状态。[详细交接](../management/steps/step_02/CONTRACT_DRAFT.md)
