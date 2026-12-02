# 模块边界

`backend/bootstrap.py` 在 FastAPI 生命周期内装配依赖。API 将结构化请求和服务端确定的本机模拟权限传给 Agent Runtime。Runtime 将工具元数据、用户提示与最小上下文传给 Model Gateway，验证完整计划后依次调用 SecureExecutor。每步校验结果标识和安全决策，首个失败停止，剩余步骤标记为跳过，既有提交保留。

DriveGuard 在模拟器事务内校验白名单、参数和权限，根据当前状态复检并验证候选结果。Vehicle Simulator 保有唯一车辆状态及版本。提交成功后为 WebSocket 订阅者发布快照。座舱通过 HTTP 读取初始状态并通过 WebSocket 接收更新。

会话记忆最多 256 个会话，同一会话串行，成功温度目标的 TTL 为 30 分钟。相对温度只读当前权威状态并绑定版本，UI 选择仅作提示。相对解析使用独立的追踪来源，直接生成受保护的一步工具计划。A+B 装配将相对写入交给 DriveGuard，其在模拟器事务锁内复检期望版本并提交。过期调用拒绝且不会重试。Fast Path、Deep Path、持久化、语音及高级界面模块留待后续阶段。新增车辆控制入口必须复用 SecureExecutor。
