# WebSocket 事件

连接 `/ws/events` 后，服务端发送当前状态。每个 `WebSocketEvent` 都包含 `type=vehicle_state`、UTC `timestamp` 和完整 `VehicleState`。成功修改时版本加一，拒绝、失败和只读请求不发布变化快照。

多步计划的每次成功写入各自增加版本。中途拒绝时，服务端保留此前成功步骤的版本与状态。

慢订阅者最多保留一个待发快照，可能跳过中间版本。重连时从服务端取得当前快照。进程重启时版本从零开始。提交命令使用 HTTP。

## 0.3.0 候选双向流

候选 `/ws/v2/events` 定义车辆状态、UI 结果集、媒体回显及转写事件，客户端回传实际播放回执。UI revision、media revision 和语音 sequence 各自独立。候选流仍待后续实现，现行 `/ws/events` 按本页原协议运行。[候选事件定义](../contracts/generated/v2/openapi.json)
