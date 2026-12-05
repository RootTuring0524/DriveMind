# DriveMind V3 · S4 核心与公共配置交接

统一基线 `15adae30d97fd218113155952baed2ccc8da7167`，基线集成 CI `47537146454`。代码提交 `221624b39e077929ddd9cd1e34e9e946ddab96d9`，分支 `fix/v3-s4-core`，PR 目标 `rebuild/v3`。本轮由 Codex 编写及验证，人工代码审核待 PR。

## 配置与协作

- Windows 和 Linux 启动脚本共用 `drivemind.api:create_app`。产品从环境加载时默认 `live/all10`，环境变量可覆盖 `.env`。CI 显式为 `dev/all10`，赛事运行显式指定 `contest`，A4 显式比较 `base3` 与 `all10`。直接构造 `Settings()` 的本地默认供既有测试和注入式调用使用。
- `.env.example` 保留空密钥和 DeepSeek 账户模型提示，列出批准的 `paraformer-realtime-v2`、`cosyvoice-v3-flash`。后台与前端可继续沿用现有语音 HTTP 合同和 `create_speech(settings)`。锁文件已含 `websockets`，这次开发沿用现有依赖。
- 地图配置仍从 `GET /api/v3/map/config` 取得，浏览器设置同源 `serviceHost`。配置与代理使用现有回环地址。代理校验 Fetch Metadata、Origin 或 Referer 的同源证据，只接受 `GET /_AMapService/v4/map/styles` 与 `GET /_AMapService/v3/vectormap`，各自转发固定高德 HTTPS 上游。禁止重定向和缓存，不转发浏览器 Cookie，只注入服务端配置的 JS 凭据。私密字段出现在上游响应中时拒绝转发，HTTPX 的两条上游请求日志移除查询参数。
- DSH 可将加油站注册到 `Domain.ENERGY`，餐饮继续注册到 `Domain.DINING`。注册签名和 `ToolContext.ui_target` 沿用集成基线，按需加载自动纳入同域工具。业务测试仍由 DSH 维护。核心测试使用基线中的真实装配与模拟餐饮处理器，加油站以独立本地处理器验证公共接入，测试不依赖 DSH 尚未推送的实现。
- ZCode 可沿用回环启动地址和已生成类型。若真实 SDK 需要超出当前白名单的路径，需报告脱敏请求路径、方法、上游和响应类型，由负责人决定是否扩展。当前专项分支没有真实 SDK 网络证据。

## 实际验证

| 复现命令或验证项 | 结果 |
| --- | --- |
| `DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 .venv/bin/python -m pytest -q` | 498 项通过，1 条既有 Starlette TestClient 弃用警告。覆盖两域动态加载、base3 隔离、指代、故障、账本和已有撤销回归。 |
| `DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 .venv/bin/python scripts/generate-v3-contract.py --check` | 通过，现有 OpenAPI/TypeScript 合同一致。 |
| `npm --prefix frontend run build` | Vue 类型检查及 Vite 构建通过。 |
| `DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 13 项通过。 |
| `DRIVEMIND_PORT=8876 sh scripts/start-v3.sh` | 清除模式和目录变量后，健康端点返回 live/all10 和十域。显式设置 dev/base3 后回环启动返回 dev/base3 和三域。 |
| 本地 Chromium 与 HTTPX 上游替身 | 两条同源代理请求返回 200，白名单外返回 404，从 localhost 页面请求 127.0.0.1 代理时服务端返回 403，浏览器拒绝读取。 |

本轮真实供应商调用 0 次，费用 0 元。Windows 实机、真实高德 SDK、真实百炼以及 S4 后端加油站适配仍待各负责方验证。真实服务端到端验收依赖各专项分支和负责人授权。

## D-009 至 D-011 补充交接

- `DRIVEMIND_{LIVE,DEV,CONTEST}_TIMEOUT_S` 各自控制本模式，默认 60／8／8 秒。规划按每次尝试、执行按每个工具步骤、语音与地图代理按单次请求使用同一配置。地图代理超时返回 504，其他上游 HTTP 错误继续返回 502。CI 继续显式使用 dev。
- DSH 协作依据为 PR #29 候选 `ed634aa7352b8f1cbf2af4d5a520eb1b6afb8dfc` 的交接。核心默认 live 上限为 60 秒，候选高德业务链在该默认下的内部预算仍为 30 秒（70% 且封顶 30 秒），留出降级时间。高德天气仍预留 20%。后续若需调整内部预算或自定义 HTTP transport，仍由 DSH 核对降级余量、可信 CA 与代理路径，再报负责人选择。
- DeepSeek 保持现有模型，`DEEPSEEK_THINKING` 默认 `disabled`，可设 `enabled`。账本记录实际请求的 thinking 字段，未发请求的尝试该字段为 null。配置的 `SSL_CERT_FILE` 在启动时检查，HTTPX 和 OpenSSL 使用该信任配置。README 已记录 Windows 设置。未改变证书校验策略。
- 核心测试明确以 UTF-8 读取账本。契约检查将生成文件放入临时目录，只忽略换行形式，内容差异仍失败。

补充回归实测 501 项 pytest 通过，1 条既有弃用警告。13 项 Chromium E2E、前端构建、契约检查通过。非 UTF-8 默认编码下两份核心测试共 16 项通过。临时 CRLF 合同通过检查，加入内容差异后检查返回非零。10 次 live 模式模拟车控均为零模型尝试，运行时计时平均 0.403 ms、最大 0.964 ms。Windows 实机未运行，真实供应商请求与费用均为 0。
