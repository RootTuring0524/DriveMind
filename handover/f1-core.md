# DriveMind V4 · F1 核心候选审查说明

候选以 `b32fcb3931aca8c7895ef780a9e629a1f3172e6c` 为直接父提交。其父为初赛产品 `e19aeb0bd088c17b5ded6de7d6e859c25617cbb9`。本地分支 `candidate/f1-core`，通过 `git rev-parse HEAD HEAD^` 和 `git diff --name-status HEAD^ HEAD` 核对交付。公共契约状态为 draft。Codex 实现并进行本地自动验证，独立人工审查、候选 CI、合并后 CI 和负责人冻结均待办。未引入新依赖或第三方源码。

## 依据及边界

以 management/final_v4/ 及最新授权为准。已核对 BACKLOG 与 task_state 全部 205 个 ID、优先级、主责、工作包和 pending 状态。W01/02/03/06/07/10/11/13 本轮只接入基础能力。W04/05/12/15 由 DSH 准备，W08/09/14/16 由 ZCode 准备，W17 总控负责。旧 S5/S6 的预算、阶段授权不能用于本轮。未改动任何冻结数据、测试预期、正式台账或旧报告。

原 M1–M6 分别为理解 12、组合 12、记忆 10、界面 8、播报 6、令牌及来源 12；A1–A5 各 8，涵盖稳态、工具与故障、快路径、域扩展和界面指代。本轮保护原入口和证据链。历史 m6-29 多余搜索、sem-04 安全澄清、sem-06 顺序编码差异、a2-13 重测、历史费用差异及最终 ASR / Windows 全量验证均保留原状态。详见 handover/v3-final-evidence-review.md 及 reports/evaluation/final-correction/retest-20261206/summary/final-report.md。未重算官方分数。

## 实际架构审查和取舍

|位置|基线证据与风险|候选处理及剩余边界|
|---|---|---|
|drivemind/core/runtime.py、state.py|turn 在会话锁里复制多个 deque 并手动发布，第二条写链容易漏复制、覆盖并发状态|提取 Session.draft/commit，普通轮次和 ScenarioHub.dispatch 共用同一把锁和同一份 Vehicle。异步等待仍占用会话锁，避免并行覆盖。只支持单进程单事件循环。不同会话车辆相互独立。|
|core/registry.py、executor.py、recovery.py|原工具有域、参数和 handler，合法参数不代表授权。ToolContext 原来直接暴露工作会话|新增 policy_for，默认只读。隔离工具上下文，结果复验、写字段白名单、旧值和 revision 检查后才发布 Operation。撤销和重做继续按原说话人、字段和历史核验。注册的 Python 代码是可信代码，隔离防误写，不提供任意插件沙箱。独立构造的离线 Session 无 grant 只在临时副本模拟。|
|core/language.py、routing.py、memory.py、ui.py|快路径本地解析，慢路径可扩目录重规划一次，UI 验证 view_id/revision 和实际条目顺序。最近 3 条与相关 3 条会送入模型，历史上限 128。模型可能提出参数合法但未经用户要求的写入|保留原目录、提示、记忆和 UI 解析。独立比较本轮本地解析与模型提议的有序写效果、参数、依赖及天气条件。忽略步骤 ID 差异。未匹配的写入拒绝，独立查询仍可执行。模型能理解但本地语法不能证明的复合写可能需要用户拆分明确指令，后续应以具体确认扩展。新任务不注入模型上下文。|
|core/ledger.py、scenarios.py|原 JSONL 按轮次写入，直接混入事件会污染评测分母。仅内存去重在进程重启后有重放风险|任务证据另写到原 ledger 路径追加 .tasks.jsonl，脱敏、追加、flush/fsync 后发布模拟状态。侧账保留请求 ID、快照、trace，业务拒绝保留拒绝码。权限校验前、请求格式和去重冲突不作为工具调用。重启丢弃会话和能力令牌，旧请求失效，不重放日志。磁盘故障中止发布，崩溃窗口里的日志不能证明跨进程车辆状态。未引入数据库。|
|api.py、scenario_api.py|原 turn 无独立同源检查和重试标识。浏览器语音转文字与手动文字都走 turn|增加同源校验，dev 模拟接口限本机 Host、16 KiB POST 和专属会话令牌。保留普通 V3 会话 ID 用法，旧会话无真实身份认证。部署仅回环地址，禁止暴露公网。|
|config.py、assembly.py、services/model.py|原 DeepSeekPlanner 把 URL、密钥、能力和 JSON 解析绑在一起|复用 Planner 和 create_runtime 的显式注入，保留系统证书、默认供应商与模式。增加管理员精确绑定、结构化输出能力开关、拒绝重定向/重复字段/截断、错误状态和缺失 usage。没有自动切换、探测或后台请求。|
|drivemind/evaluate.py、evaluation_adapter/adapter.py、runner.py|CLI 和 Python 调用同一 Runtime，有隔离故障注入、实际调用与完整 outcomes 两种口径|不增加 HTTP 故障接口，不修改评测数据。原业务工具总数 base3 为 9、all10 为 26。新增规则走独立类型，避免增加目录噪声。|

## 所有权和依赖

- Codex 负责 `drivemind/contracts.py`、`contracts_v4.py`、`core/`、`language/`、`api.py`、`scenario_api.py`、`config.py`、`assembly.py`、`services/model.py`、`scripts/generate-v3-contract.py`、生成的 `frontend/src/v3/contracts.ts` 和 `tests/v3/test_f1_*.py`。本次对 base_tools.vehicle_status 仅增加来自权威 Vehicle 的结构化温度回执，后续业务实现交 DSH。契约变更通过核心统一生成。
- DSH 维护其余业务 services、领域 fixture、extension_domains、drivemind/evaluate.py 和 evaluation_adapter。工具经 Registry.register 注册，参数继承 Wire，返回 ToolResult，禁止自行修改 Session、根据文本提取数值或新建车辆状态。新增写入先由核心明确策略、字段及授权。行程通过 JourneyPlan 对接，算法、路径获取和十域业务不在 F1 全量开发范围。
- ZCode 维护 Vue 页面、services/api.ts、语音、互动、浏览器测试及实机准备。使用 `import type { components, paths } from './contracts'` 和 `components['schemas']['ScenarioSnapshot']` 等类型。任务状态来源为服务端快照，显示动作以 confirmation.action 为准。令牌限内存，禁止放 URL、埋点或模型上下文。总控保留管理文件、审查、CI 授权和集成。
- 依赖方向为 FastAPI → Runtime / ScenarioHub → Session + Executor → Registry → ToolContext / handler。V4 类型复用 V3 Wire、Location、RouteItem、Vehicle、Operation、Outcome、Usage。DriveSense 投递事件，DriveFlow 检验规则，DriveTask 管生命周期，DriveGuard 检查授权并提交。DriveJourney 消费带版本的遥测并提供行程候选，DriveProfile 预留 owner 作用域，F1 不保存长期偏好。

## HTTP 及类型契约

完整校验定义见 [V4 Pydantic](../drivemind/contracts_v4.py) 和 [V3 Pydantic](../drivemind/contracts.py)。模型禁止额外字段。UUID 采用字符串，时间用带时区 ISO 8601，业务窗口左闭右开；未知用 null。以下 v4 接口仅 dev，JSON 同源调用。创建后每次发送 `X-Scenario-Token`，路径或请求体使用创建时返回的 session_id。每个新会话分配独立模拟车辆。模拟主驾身份没有现实认证含义。

|方法与路径|请求|成功响应|
|---|---|---|
|POST /api/v4/sessions|空体|ScenarioAccess，含 token、snapshot、policies|
|GET /api/v4/sessions/{session_id}|路径 UUID|ScenarioSnapshot，刷新、超时或丢失响应后重读|
|POST /api/v4/rules|ScenarioRule|ScenarioSnapshot，按 rule_id 找到 task_id|
|POST /api/v4/events|ScenarioEvent|ScenarioSnapshot，收取候选及真实只读结果|
|POST /api/v4/commands|TaskCommand|ScenarioSnapshot，检查状态和 trace，不能只凭 HTTP 200 判断执行成功|
|POST /api/v3/turn|原 TurnRequest，场景会话也要带令牌。已有会话可选 X-Request-ID UUID|原 TurnResult，含 vehicle、operations、actual_calls、usage。相同请求重试返回原回执，之后用快照对齐最新状态。|
|CLI / Python|python -m drivemind.evaluate --mode dev 或 await evaluation_adapter.adapter.evaluate_turn(runtime, query, ...)|原 JSONL TurnResult 或 normalize 后的字典|

### 字段与生命周期

1. ScenarioSnapshot 返回 session_id、vehicle、latest、tasks、traces（最近 32 条）。vehicle.revision 是写入版本，view.revision 为界面轮次，任务 version 独立递增，事件 sequence 为会话内严格递增正整数。不要混用。latest 是最后接受的观测，过期后仍可显示历史时间。
2. ScenarioEvent 填 event_id、session_id、kind=telemetry、vehicle_revision、sequence、telemetry。VehicleTelemetry 必填 observed_at 和 source，模拟入口只接受 simulator，观测有效 60 秒，拒绝未来、过旧、倒序及不匹配车辆版本。soc_pct 为 0–100%，capacity_kwh 为 kWh，consumption_kwh_per_100km 为 kWh/100km，motion 为 parked/driving，speed_kmh 为 km/h。position.point 包含 longitude、latitude 和 wgs84/gcj02，position 标明来源、时间及可选精度米。各次是完整观测，缺失不从旧值推断。
3. ScenarioRule 填 rule_id、session_id、owner=driver、expires_at（未来 7 天内）、all_of、action，默认 enabled=true、authorization=confirm_each、cooldown_s=60。最多三个不同谓词 AND，支持 soc_below.threshold_pct 严格小于、motion.equals、time_window.start/end。动作只允许 set_temperature.value_c（16–30°C 整数）或 adjust_temperature.delta_c（非零 ±14°C 内）。只在收到新事件时判断，不轮询。未知、非驻车、车速非零均不发写候选。
4. TaskRecord 含 task_id、rule、state、version、updated_at、confirmation、notification、reason。draft → active 或 paused；active → triggered → pending，读失败或越界可转 failed；pending → running → completed/failed。active、pending 可暂停；paused 恢复到 active 后等待新事件。active、pending、paused 可取消或过期。拒绝回 active 并冷却。终态不可恢复。中间态在事务内。新的遥测或车辆写入使已有 pending 过期，需重新创建单次任务。到期在下一次读或操作时检查。
5. ActionPolicy 给出 tool、risk、permission、scenario 和 fields。当前仅 temperature_set 可 confirm_parked。相对动作共用一次 vehicle_status 的结构化 temperature_c，验证来源、降级标记和权威值，求绝对目标。ActionConfirmation 绑定 confirmation_id、task_id、session_id、owner、action、event_id、sequence、vehicle_revision、expires_at，取 30 秒、观测期、规则期、时间窗口的最早截止。Notification 用 notification_id、task_id、text、priority、expires_at 和 suppress_until，当前正常优先级，只在 pending 且有效时提示。
6. TaskCommand 必填 session_id、task_id、version、request_id、decision。confirm/reject 必须带 confirmation_id，pause/resume/cancel 不可带。禁止重传动作和参数。确认前和处理器返回后复核时效。撤销已完成模拟写入由同说话人使用原 V3 撤销，不用 cancel 代替。竞争按会话锁串行，以先提交者为准。
7. ExecutionTrace 含 trace_id、session_id、task_id、event_id、source、code、latency_ms、outcomes、operations、usage。批量评估时 task_id 可空，按快照各 task.reason 判断。只统计 invoked，失败或未授权不生成虚假 Operation。事件本地零模型调用。V3 ledger 继续按模型尝试记录完整脱敏 messages、usage 和实际 HTTP 状态，未知 Token 为 null。任务记录与 V3 通过 session_id 和车辆版本关联。
8. JourneyPlan 和 ProviderConfig 是内部协作类型，生成 TS 时通过 Pydantic 的 JSON Schema 补齐，无开放写接口。JourneyPlan 绑定 plan_id、session_id、vehicle_revision、telemetry_sequence、depart_at、arrive_by、reserve_pct、required_stops、candidates、selected_id。每个候选使用带 source/provider/geometry/distance_m/duration_s 的 RouteItem，via 给出 place_id、location、dwell_s、charging、arrive_by；estimated_kwh、remaining_pct 可未知。violations 和 unknowns 由 DSH 填充。选定路线必须存在、满足顺序、总时限、余量、已知能源及无未决项。逐段可达性、站点可用性与分段截止由后续算法验证，不能把候选当作预约或已启程。
9. 管理员在受控 Python 装配中构造 ProviderConfig(provider, protocol, base_url, model_id, key_ref, json_object, thinking, timeout_s, max_tokens)，使用关键字参数。兼容模式 protocol=openai_chat，传入 ModelGateway(profile, settings, approved={provider: (base_url, key_ref)}, transport=模拟传输)，再作为 create_runtime 的 planner。base_url 是 HTTPS 前缀，后接 /chat/completions；专用 DRIVEMIND_MODEL_*_KEY 引用，禁复用原凭据。能力不支持 JSON mode 时关闭 json_object，仍严格解析 Plan。DeepSeek 保持官方地址、既有模型、thinking 开关、750 输出上限和默认 JSON object。HTTP 状态在 attempt.http_status，原 model_error、model_timeout、invalid_model_plan、model_not_configured 保留。无 UI 动态配置，真实调用须另批。

### 重试与错误

相同 rule_id/event_id/request_id 加相同规范化内容返回当前快照，无二次执行，ID 在场景会话中不可跨类型复用。V3 显式幂等回执为每会话独立集合，限 128 条。最多 512 个运行时会话，其中场景最多 128，每会话 32 任务、4096 个已接受消息，额外保留终结命令容量。未设置淘汰，避免无提示丢失去重历史。V3 未带请求 ID 的旧调用保持原语义。

|HTTP|detail 与调用方处理|
|---|---|
|403|cross_origin、simulation_disabled、access_denied、source_denied、owner_denied、permission_denied。拒绝调用，检查模式、来源和会话。|
|404|task_missing，重读当前会话。|
|409|id_conflict、session_required、invalid_deadline、stale_telemetry、out_of_order、stale_state、deadline、version_conflict、invalid_transition、confirmation_invalid、outside_window 等。刷新快照重新判断，禁止自动重发确认。|
|413 / 422|过大或分块请求拒绝；FastAPI 字段校验错误按 detail 数组定位。|
|429|session_limit、task_limit、history_limit，停止提交。|
|5xx / 断线|先读取快照核实，再按同一 ID 重试。令牌失效时新建会话并向用户说明，禁止自动重建写入。|

## 后续审查点

- F1-R01。V3 冻结回归 test_core_s5_regressions.py 要求副驾可直接调整模拟主驾温度。保留该行为兼容性好，但无真实乘员鉴权；强制按座位拒绝会改变旧预期。建议 F1 保留旧行为，新增场景限模拟主驾。正式分区策略、身份来源和界面提示在 W03/W04 联调前由负责人决定。
- F1-R02。原存储决策为内存会话和 JSONL。当前恢复支持同进程刷新、暂停恢复及重启拒绝旧操作。持久重建跨进程车辆与任务能提升连续性，但须定义身份、加密、保留期和原子恢复。建议先保留当前边界，若扩大到跨进程，待总控明确授权，不自动恢复执行。
- F1-R03。当前模型慢路径对本地解析不能证明的写入保守拒绝。直接放宽会重新引入模型越权，建议后续 W01/W03 扩展通用确定性解析并为歧义操作增加明确二次确认。现有 per-step / per-attempt timeout 不能保证全轮时限。任务 journal 为同步磁盘操作，慢盘、长期内存和高频事件压力仍待测。
- 原始目标图、正式联网展示许可、官方 T0/T/T2 与评测协议、真实 API 验收预算、历史包凭据外传核查仍由负责人处理。无自动授权。

## 本地验证记录

Linux，Python 3.12.14、Node v24.22.3、系统 Chromium 156。复用现有 venv 和 node_modules，前端锁文件未变化。Python 按 requirements.txt 的 --require-hashes 补齐 python-multipart 0.0.34。仓库无本地 .env。运行验证时使用 dev / all10，清空模型、地图和语音凭据变量。Python 临时 sitecustomize 拒绝非回环 IP 连接，Chromium 临时启动包装限制外网并允许回环。原 Playwright 配置会启动 dev、live、contest 三个无凭据实例，使用模拟媒体和路由替身。未调用运行服务，未探测余额。复核包中附环境脚本、包装器和 HTTP 冒烟程序，在仓库根目录执行，临时文件路径见脚本。

|命令|观测|
|---|---|
|`.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt`|成功，补装锁定的 multipart|
|`.venv/bin/python -m pytest -q`|F0 基线 602 通过，接入后原 602 通过，最终 654 通过，均有 1 条 Starlette TestClient 的 httpx 弃用告警|
|`.venv/bin/python -m pytest -q tests/v3`|初次策略接入时 413 通过|
|`.venv/bin/python -m pytest -q tests/v3/test_f1_scenarios.py`|首轮 22 通过 1 失败，业务拒绝缺少 trace。统一审计记录后 23 通过。再加重试、取消、执行中到期、竞争任务 4 项，均包含在最终全量结果|
|`.venv/bin/python -m pytest -q tests/v3/test_f1_policy_gateway.py`|25 通过，包括兼容传输、缺失 usage、拒绝跳转、超时、参数、模型篡改、只读工具越权与行程约束|
|`.venv/bin/python scripts/generate-v3-contract.py` 与附加 `--check`|生成成功，临时重建逐字一致|
|`npm --prefix frontend run build`|vue-tsc --noEmit 和 Vite 生产构建成功|
|`npm --prefix frontend run test:e2e`|首轮外部包装器误拦 127.0.0.1 导致 11 个 ERR_NAME_NOT_RESOLVED，23 通过。修正回环例外后全量 34 通过，最终重跑 34 通过。未改测试|
|`.venv/bin/python -m evaluation_adapter --suite a3 --mode dev --out-dir /tmp/f1a3`|partial，22/22 本地用例，12/12 fast 零调用，内部均值 6.383 ms。continuity_measured=false，continuity_accuracy=null。无官方成绩推断|
|`printf '%s\n' '{"query":"将主驾温度调到24度"}' '{"query":"再高两度"}' \| .venv/bin/python -m drivemind.evaluate --mode dev`|两轮 fast，温度 24→26，版本 1→2，model_attempts=llm_calls=0|
|`.venv/bin/python /tmp/f1smoke.py`|启动回环 Uvicorn 18779，重复事件后 22°C v0，确认及重试后 24°C v1，V3 相对调温 26°C v2。服务已停止|
|`node release_materials/package/s6-final-ten-cases.mjs`|归档摘录 10 项校验，历史 5 次调用、7076/263 tokens 均为旧记录|
|`node release_materials/package/s6-final-a3a5.mjs`|历史 A3 中位数 132.5 ms、A5 Linux 10/10 归档一致，Windows 全量未运行|
|`node --check release_materials/package/judge-ui-check.mjs`|语法检查通过|
|`.venv/bin/python -m py_compile release_materials/package/build-candidate-final.py reports/evaluation/final-correction/retest-20261206/summary/make_retest_charts.py`|编译通过，未运行打包或改动历史报告|

冻结数据及管理台账无变化。模拟传输的 outbound 和 usage 用于验证协议统计，不能归作真实服务用量。本地测试不覆盖真实供应商、实车、Windows、云端语音、长时压力或远端 CI。
