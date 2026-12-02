# 模块边界与 V2.0 架构
> V2.0 规划审核稿（2026-12-02）。原则批准不等于开发授权。Step 1 completed/frozen，Step 2 未授权；以下均为拟实现要求，不是现有功能。

## 已实现 Step 1
`backend/bootstrap.py` 在 FastAPI 生命周期内装配依赖。API 将结构化请求和服务端确定的本机模拟权限传给 Agent Runtime。Runtime 将工具元数据、用户提示与最小上下文传给 Model Gateway，验证完整计划后依次调用 SecureExecutor。每步校验结果标识和安全决策，首个失败停止，剩余步骤标记为跳过，既有提交保留。

DriveGuard 在模拟器事务内校验白名单、参数和权限，根据当前状态复检并验证候选结果。Vehicle Simulator 保有唯一车辆状态及版本。提交成功后为 WebSocket 订阅者发布快照。座舱通过 HTTP 读取初始状态并通过 WebSocket 接收更新。

会话记忆最多 256 个会话，同一会话串行，成功温度目标的 TTL 为 30 分钟。相对温度只读当前权威状态并绑定版本，UI 选择仅作提示。相对解析使用独立的追踪来源，直接生成受保护的一步工具计划。A+B 装配将相对写入交给 DriveGuard，其在模拟器事务锁内复检期望版本并提交。过期调用拒绝且不会重试。Fast Path、Deep Path、持久化、语音及高级界面模块留待后续阶段。新增车辆控制入口必须复用 SecureExecutor。

## V2.0 目标
```mermaid
flowchart TD
 UI[Frontend / ASR / TTS] --> API[API / Evaluation]
 API --> CTX[DriveContext]
 CTX --> ROUTER[Router]
 ROUTER --> FAST[Fast Path 0 LLM]
 ROUTER --> DEEP[Deep Path / retrieval / Model Gateway]
 FAST --> RT[Bounded Runtime]
 DEEP --> RT
 RT --> GUARD[DriveGuard]
 GUARD --> REG[Tool Registry]
 REG --> SIM[Simulator]
 REG --> SVC[Live or Mock Services]
 SIM --> RES[Typed Result / Event]
 SVC --> RES
 RES --> CTX
 RES --> UI
 RES --> RT
 RT -.-> OBS[Usage Ledger / Trace]
```
A负责公共契约/API/Runtime/Context/Gateway/账本/装配；B负责注册/检索索引/Guard/Simulator/联网与Mock服务；C负责前端/语音/评测/UI语义。A负责路由及检索注入，C评测同Runtime。网络、模型、音频等待不得占车辆事务锁；写入在同锁复检版本、权限和候选状态。外部内容不授予指令权限；类型化条件禁止任意表达式eval。无工具正常对话、条件假、依赖失败分别表示；未知写入不重试，DENY不绕过。UI依据稳定结果ID+revision+可见顺序，过期澄清。真实音频须播放器回执。v1行为保留，v2由A0审批。
