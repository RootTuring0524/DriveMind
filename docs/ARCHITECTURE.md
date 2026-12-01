# 模块边界

`backend/bootstrap.py` 在 FastAPI 生命周期内装配依赖。API 将结构化请求和服务端确定的本机模拟权限传给 Agent Runtime。Runtime 将 UI 上下文和工具元数据传给 Model Gateway，再把结构化提案交给 DriveGuard。

DriveGuard 在模拟器事务内校验白名单、参数和权限，根据当前状态复检并验证候选结果。Vehicle Simulator 保有唯一车辆状态及版本。提交成功后为 WebSocket 订阅者发布快照。座舱通过 HTTP 读取初始状态并通过 WebSocket 接收更新。

ContextManager 当前传递单次请求的 UI 元数据。Fast Path、Deep Path、持久化、语音及高级界面模块留待后续阶段。新增车辆控制入口必须复用 SecureExecutor。
