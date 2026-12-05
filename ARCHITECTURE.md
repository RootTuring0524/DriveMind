# DriveMind V3 公共架构

## 数据路径

    Vue / API                    JSONL CLI（独立场景）
          └────────── TurnRequest ──────────┘
                           Runtime.turn
                 会话锁 → 快路径或模型规划
                → 顺序执行器 → 统一工具注册表
                → 仿真提交 / 天气适配 / 模拟音乐
                → 结果、作业前后值、界面快照、JSONL

每个会话是一辆独立的模拟车辆。该会话只有一份权威状态，快慢路径与评测使用同一锁、事务和执行规则。模型输出提案，执行器校验工具、参数、顺序和依赖。工具可暂存一次车辆变更，返回可校验的结果后才提交新版本及前后值。一个步骤出错时，成功依赖和天气条件各自决定下游是否执行，与故障无关的步骤继续。实时天气不可用时，显式降级的结果只用于展示。

## 公共接口

- `drivemind/contracts.py` 定义 `TurnRequest`、`Plan`、`Step`、`Condition`、`ToolResult`、`Outcome`、`TurnResult` 和 `Fault`。步骤 ID 唯一，`requires` 只引用前面的成功步骤。天气条件引用前置天气工具。条件不成立和条件未知分别返回 `condition_false`、`condition_unknown`。
- `POST /api/v3/turn` 接受 query 和可选 session_id、speaker、input_source、ui。响应包含来源、可播报文本、车辆版本、卡片视图、按顺序的 outcomes 与 actual_calls。actual_calls 只包含实际进入处理器的步骤。故障注入仅由隔离 CLI 调用，无产品 HTTP 故障接口。
- `ResultView` 使用 view_id、revision 和卡片 ID。前端上报实际可见的 ID 顺序及选中项，运行时拒绝过期、跨会话或未知 ID。S2 提供验证和传递入口，列表按属性选择及全量指代评分待后续。
- `Registry.register(Tool(name, domain, description, parameters, run))` 统一注册。parameters 是严格约束的 Pydantic 模型，run 是异步处理器，接收 `ToolContext`，返回具有来源的结果。工具失败应返回安全错误码，业务模块不得新增一份车辆状态。base3 只开放车控、天气、音乐。all10 注册范围加导航、餐饮、补能、电影票务、停车、行程、手册问答，S2 仅装配三个基础域。
- `Planner.plan(messages, attempt)` 是规划协议。DeepSeek 通过明确配置的模型 ID 请求结构化 JSON，Mock 使用本地语法。正常联网优先真实模型和高德。live 模式模型失败可降级到可识别的单一动作，复杂指令明确报告未完成。天气失败的固定场景由结果来源标记。
- `Ledger` 使用本地 JSONL 存储每轮证据。模型尝试单独记录 outbound、injected、status、完整脱敏 messages 和供应商 usage。llm_calls 统计外部 HTTP 调用尝试，不能据此推断供应商已经计费。成功、失败、跳过或注入分别写入。usage 汇总实际外部返回的 Token，缺值保持 null，缓存命中不扣减。访问账本限定为当前开发环境，生产留存和更广的隐私脱敏需要负责人审核。

## 三个 Harness 的责任

| 负责人 | 目录与接口 | 测试和交接 |
| --- | --- | --- |
| Codex | `drivemind/core/`、`drivemind/contracts.py`、`drivemind/api.py`、`drivemind/config.py`、`drivemind/language/`、`drivemind/services/model.py`，以及生成的 `frontend/src/v3/contracts.ts`。维护会话、快慢路由、执行和证据语义。 | 运行核心回归及契约生成检查，审查写入及调用账本，按确认后的基线 SHA 总集成。 |
| DSH | `drivemind/services/` 中除 model.py 的业务适配器、后续各域模块、`drivemind/evaluate.py` 和批量评测。通过 Registry、ToolContext 和 TurnRequest 接入。 | 批量 3→10 域对照、业务 fixture 与来源、商用服务受控验证及各类故障。报告原始结果、调用数量和费用依据。 |
| ZCode | `frontend/src/v3/` 中除生成类型的 Vue 页面、卡片、地图、录音、播放与界面快照，`frontend/tests/v3/` 及 Windows 启动联调。 | 浏览器端到端测试、干净 Windows 启动、语音降级、视图重排与拒绝过期引用。 |

核心负责人管理公共契约，业务和 UI 通过已确认的生成类型联调。未来收到 S3 授权后，三个工作分支从负责人批准的公共 SHA 建立。交接附源提交、复现命令、测试输出、已知失败及服务费用。当前根目录旧后端、旧前端和历史文档用于代码溯源及回归，V3 入口是 `drivemind.api:create_app` 和 `frontend/src/v3/main.ts`。
