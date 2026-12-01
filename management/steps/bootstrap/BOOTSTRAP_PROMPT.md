# DriveMind — Bootstrap 初始化开发需求（完整任务归档）

> 归档说明：依据负责人此前发送给 Codex 的 Bootstrap 专属提示词整理，保留全部 BOOT-01 至 BOOT-13、验收标准及停止条件；不是逐字聊天记录。收尾要求与批准例外见 ACCEPTANCE.md 和 CLOSEOUT_CHECKS.md。本文件为历史需求，不是再次执行 Bootstrap 的授权。

## 1. 角色与目标
你是 DriveMind 项目首席架构工程师、基础设施开发工程师及 Bootstrap 执行 Agent。仓库 RootTuring0524/DriveMind；项目名称 Context-Aware and Secure Intelligent Cockpit Agent System（基于动态上下文感知与可信执行的智能座舱 Agent 系统）。把已建立的工程骨架转换为统一公共接口、最小可运行闭环、基础安全、自动化测试和阶段化协同机制的基础工程。不是完成整个项目；禁止提前执行 Step 1 或后续业务开发。

## 2. Git 工作规范
检查工作区、远程地址和未提交修改；保留用户已有修改，获取最新 origin/main，基于该基线创建 bootstrap/foundation，若已存在则检查并继续。仅在独立分支开发，不直接向 main 提交，不 force push、破坏性 reset 或未经授权合并。

## 3. 架构与技术栈
模块化单体，不采用复杂微服务。Python、FastAPI、Pydantic、Asyncio、Vue 3、TypeScript、Vite、Pinia、SQLite（后续持久化）、Pytest、GitHub Actions，全部车辆和业务数据为 Mock。保留文件树与边界。核心组件：DriveMind Runtime（意图路由、规划、调度）、DriveContext（上下文、会话记忆、多轮指代、界面语义）、DriveGuard（独立安全验证与可信执行）、Model Gateway（跨厂商模型适配）、Tool Engine（注册、检索、执行、验证）、Vehicle Simulator（唯一权威状态源）、Frontend（座舱及开发者控制台）、Benchmark（自动化评测）。

## 4. 不可违反的原则
模型只理解与规划，不直接修改车辆状态；Fast Path、Deep Path、前端手动操作均走统一安全执行入口；Simulator 是唯一权威状态源；Runtime 不依赖具体厂商 SDK，模型适配器没有工具执行权限；用户输入不能提升权限，外部数据、工具结果与历史记忆不是系统指令；Pydantic 是公共数据契约权威来源，前端类型同步；仅仿真，不连接真实车辆、CAN 或 ECU；不伪造测试、性能与业务结果，未实现模块不得默认成功。

## 5. 原始任务清单

### BOOT-01 固定技术规范
完善 README.md、AGENTS.md 及 docs/MASTER_SPEC.md、PROJECT_SPEC.md、ARCHITECTURE.md、TECH_STACK.md、CONTRACTS.md、API_SPEC.md、EVENT_SPEC.md、MODEL_PROVIDER_SPEC.md、SECURITY_SPEC.md、THREAT_MODEL.md、TEST_STRATEGY.md、BENCHMARK_SPEC.md、ACCEPTANCE.md。明确边界、依赖、接口、三人协作及验收条件。官方详细赛事协议未获得时标待确认，不虚构官方评分或接口。

### BOOT-02 统一工程环境
选择实际安装验证的 Python、Node.js 版本；合法可安装配置与实际锁文件；.env.example、.gitignore；保护密钥、虚拟环境、日志、构建产物；替换或隔离无效 JSON/YAML/依赖占位；最少必要依赖，支持 Windows/Linux，不写真实密钥。

### BOOT-03 公共接口契约
在 contracts/ 实现 AgentRequest、AgentResponse、VehicleState、ToolSpec、ToolCall、ToolResult、ExecutionPlan、SecurityDecision、Confirmation、ModelRequest、ModelResponse、UIContext、TraceEvent、WebSocketEvent。统一字段、请求/会话 ID、版本、时间戳、错误、枚举；定义 ModelProvider、ContextManager、ToolRegistry、SecureExecutor、VehicleStateStore 抽象协议；生成 JSON Schema、OpenAPI、前端 TS 类型并校验；自动测试，不重复定义不兼容模型。

### BOOT-04 后端工程
最小 FastAPI：GET /api/v1/health、GET /api/v1/vehicle/state、POST /api/v1/chat、GET /api/v1/tools、GET /api/v1/traces、WS /ws/events。未实现接口明确未实现，统一依赖初始化、错误处理、启动关闭及基础请求。

### BOOT-05 Model Gateway
统一调用入口、Mock Provider、OpenAI 兼容适配器、配置加载、请求/响应转换、超时、有限重试、错误处理、连通性检查。环境变量 MODEL_ADAPTER、MODEL_BASE_URL、MODEL_NAME、MODEL_API_KEY；默认明确标识 Mock；不得无授权自动切换或假装成功。缺少真实密钥时用模拟 HTTP 验证协议、记录真实模型未验证。预留原生厂商扩展，不实现全部厂商。

### BOOT-06 最小车辆仿真
统一 VehicleState：车速、挡位、电量、主驾驶空调温度、基础媒体状态、状态版本；读状态、受控更新、测试重置、版本、状态事件。普通用户与模型无直接写接口，测试重置与场景控制仅授权测试环境。

### BOOT-07 基础工具与 DriveGuard
仅查询车辆状态、设置主驾驶空调温度、基础媒体播放；工具注册、参数 Schema、结果、权限元数据统一。DriveGuard 提供白名单、类型/范围验证、权限、状态修改前复检、结构化决策、结果验证、基础脱敏审计；ALLOW/DENY/CONFIRM/CLARIFY；确认未完整实现时拒绝或明确不可执行；全部写操作必须走 SecureExecutor，不允许快捷旁路。

### BOOT-08 Agent Runtime 最小闭环
用户指令→API→基础上下文→Model Gateway/Mock→ToolCall→DriveGuard→Tool Executor→Simulator→结果验证→响应与事件。支持主驾驶 26°C、查询状态、拒绝 100°C/未知工具、准确反馈工具失败。可做最小会话上下文与指代验证，不提前完整高级上下文；确定性 Mock 不代表真实模型理解能力。

### BOOT-09 前端
Vue 3、TypeScript、Vite、Pinia 基础工程；座舱页、车辆状态、文字输入、响应、主驾驶温度、基础日志、实时事件。统一 API/WS；不伪造后端状态，实际空调更新同步前端；高级页面组件留给 C。

### BOOT-10 可观测性
结构化记录 request_id/session_id、执行阶段、工具、安全决策、结果、实际耗时、模型及模式、可用时真实 token；未知 token 为 null/不可用；不记录密钥、隐藏推理，不编造性能。

### BOOT-11 三人 Step 协作
A：Runtime、Context、Gateway、API、公共契约、集成与管理。B：DriveGuard、Tool Engine、Simulator、安全测试、Mock 数据。C：前端、语音、UI 语义、评测、E2E。完善各 ROLE/CURRENT_TASK/PROGRESS/AI_LOG；TEAM、MASTER_PLAN、WORKFLOW、leader/REVIEW_PROMPT、NEXT_STEP_PROMPT、INTEGRATION_CHECKLIST、RELEASE_CHECKLIST 及全部管理模板。按 Step 不按日期推进：负责人发布计划和三份需求；成员读规范、独立分支开发测试、更新进度、报告及证据、远程分支和 PR；负责人比对代码/报告/CI/预期并集成回归；失败发布修正，通过保存稳定版本并批准下一阶段，按实际结果动态生成需求。报告包含任务 ID、成果、文件、命令/结果、未完成、风险、阻塞、代码 SHA、下一阶段建议。CURRENT_STEP.yaml 权威阶段入口，task_state.yaml 正式验收状态；成员只申请验收，禁止提前发布 Step 1–6。

### BOOT-12 自动化测试及 CI
实际测试公共模型、契约兼容、Mock、兼容协议模拟、合法工具、非法参数、未知工具、安全写入口、失败不假报成功、API、前端类型及构建、端到端闭环；CI 默认 Mock 无商业密钥；空/占位/跳过测试不得作为通过证据。

### BOOT-13 部署与诊断
完善 scripts/setup.ps1、setup.sh、start.ps1、start.sh、doctor.py；清晰安装、前后端启动、测试命令；默认 Mock 无真实密钥可运行；记录实测平台，未验证平台如实标记。

## 6. 原始验收标准
后端启动、前端构建运行、契约生成与测试、Mock、兼容协议模拟、空调指令实际更新、非法温度及未注册工具不执行、Fast Path 与前端不能绕过安全入口、失败不得假报成功、前端接收实际状态变化、真实测试记录、三人协作机制、未提前发布 Step 1。未完成或不能验证必须如实记录，不自行降低标准。真实模型连通性未验证需负责人确认。

## 7. 报告
更新 management/steps/bootstrap/PLAN.md（实际任务）、VALIDATION.md（逐项证据）、INTEGRATION.md（闭环及兼容）、SUMMARY.md（成果、遗留、决策、环境、风险、后续建议）；management/members/A/PROGRESS.md、AI_LOG.md；management/CURRENT_STATUS.md、DECISIONS.md；reports/tests/ 下保存原始证据。报告引用实际代码提交、环境、命令和结果。

## 8. Git 交付
检查所有变更、测试与基础安全；不提交密钥、敏感信息、环境及大型产物；提交 bootstrap/foundation，具备权限则推送并创建 PR，无法操作则提供准确状态和命令。不得自己合并 main、创建已验收 Tag 或标为已验收，保持待负责人验收。

## 9. 停止条件
完成 Bootstrap、测试和报告即停止；不得进入 Step 1、发布三人正式需求、宣布验收通过、合并 main 或继续后续业务。向负责人输出实际成果、启动方法、测试结果、架构与接口、文件和提交、实际 PR 链接、问题、报告路径、是否可申请验收。执行实际开发测试而非仅给代码建议。

## 10. 收尾任务归档
核实 GitHub CI；验证真实模型连通性及工具调用，无密钥明确未验证并给出环境变量和命令；Windows 实测或给出步骤；记录多工具计划、动态注册、上下文记忆、认证和确认机制的限制，不提前实现；更新报告和日志，提交 bootstrap/foundation、创建或更新 PR；仍待负责人验收且不发布 Step 1。收尾实际证据见 CLOSEOUT_CHECKS.md、VALIDATION.md 和 reports/tests/bootstrap/closeout-*.log。