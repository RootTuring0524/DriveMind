# DriveMind V3 · S3 核心交接

冻结基线 `f5c175362f43a9fd60cb1d67160f3ec97886d205`。负责人批准 S3-C01 至 S3-C05。以下是供 DSH 和 ZCode 联调的同源 API。

## 地图

- `GET /api/v3/map/config` 返回 `{status: "available" | "unavailable", provider: "amap", js_key: string | null, security_service_url: string | null}`，禁止缓存。仅 live 且同时配置 `AMAP_JS_KEY` 和 `AMAP_JS_SECURITY_CODE` 时返回可用。可用表示配置齐全，SDK 加载状态仍由浏览器判断。
- 浏览器在加载 SDK 前设置 `window._AMapSecurityConfig = { serviceHost: new URL(config.security_service_url, location.origin).href }`，使用 `js_key` 加载。安全码和 Web Key 留在服务端。代理首批只转发 `GET /_AMapService/v4/map/styles` 和 `GET /_AMapService/v3/vectormap`，商品数据、POI、路线继续从 DSH 工具的结构化结果渲染。新增路径需要真实浏览器请求证据。
- ZCode 在配置不可用或 SDK 加载失败时显示明确地图降级，并保留结构化路线与地点信息。页面应保留每条结果来源，不把 Mock 点位标为实时定位。高德官网在当前云环境返回代理 403，需在获授权的环境验证 SDK 实际使用的路径和内容类型。

## 云语音

- `POST /api/v3/speech/transcribe` 接收 multipart 字段 `audio`，单个非空文件，上限 5 MiB。接收 WebM、Ogg、WAV、MP3 与 MP4 音频，允许 MIME 参数。成功返回 `{status: "ok", provider: "bailian", transcript: string}`。ZCode 取得真实转写后，可由用户确认并用 `input_source: "transcript"` 提交标准 turn；文字输入始终可用。
- `POST /api/v3/speech/synthesize` 接收 `{"text": "..."}`，长度 1–300 字符，例如当前 turn 的 `speech`。成功直接返回音频字节及 `Content-Type: audio/*`。ZCode 停止播报时中止请求、暂停已有音频并释放对象 URL。失败可用浏览器播报或保留文本。
- 两个端点失败返回结构化 `{status: "unavailable", provider: "bailian", reason: string}`。主要状态为 503 未配置或服务不可用、413 超限、415 格式不支持、504 超时。FastAPI 请求校验使用既有 422 格式。业务入口仅在 live 模式接通供应商。
- DSH 在 `drivemind/services/speech.py` 提供同步工厂 `create_speech(settings)`，返回对象或 `None`。对象提供 `async transcribe(audio: bytes, media_type: str) -> str` 和 `async synthesize(text: str) -> tuple[bytes, str]`（音频内容、MIME）。适配器负责供应商连接、格式转换与凭据。可用 `ToolFailure("speech_unsupported_format")` 报告不支持的输入编码；其他错误统一为不可用，错误内容不回显。未接入适配器时 API 明确返回不可用。
- 负责人已授权唯一共享依赖变更 `python-multipart`，已加入哈希锁。DSH 若发现百炼不支持某个浏览器格式，应先确认转换或录音编码方案，并提供实际验证结果。

## 工具路由

沿用 `Tool(name, domain, description, parameters, run)`。DSH 注册到既有域即可。跨域请求合并相关域的 schema，未知请求发全量，模型引用了已注册但本次未展示的工具时先扩大到全量并重新规划，执行器只执行最终计划一次。UI 指代保持 `TurnRequest.ui`、`ToolContext.ui_target` 和结构化业务条目接口。

## 代码与验证

代码提交 `cbc7589dbb8fd56b42f19dfa160c5cc6d7450bb4`。工作分支 `feature/v3-core`，PR 目标 `rebuild/v3`。本轮沿用冻结基线的工具注册、会话锁、分句规则、确定性执行器与 JSONL 账本。既有上游分句与安全判断来源及许可证未变。新增核心代码和测试由 Codex 编写并运行，负责人对公共接口决策已审批，代码人工审核待 PR。

| 复现命令或检查 | 本轮结果 |
| --- | --- |
| `.venv/bin/python -m pytest -q` | 241 通过，包含基线 32 项 V3 和新增 20 项独立 S3 用例。Starlette TestClient 有一条既有弃用警告。 |
| `.venv/bin/python scripts/generate-v3-contract.py --check` | 通过。地图与语音 OpenAPI 和生成 TypeScript 一致。 |
| `DRIVEMIND_MODE=dev DRIVEMIND_LEDGER=/tmp/drivemind-s3-product.jsonl DRIVEMIND_PORT=8873 sh scripts/start-v3.sh --install` | 哈希锁安装、前端类型检查、Vite 构建、回环 HTTP 与座舱首页均通过。配置缺失时地图返回 unavailable，TTS 返回 503。 |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 1 通过。Chromium 调用产品 API 执行快路径车控与天气条件步骤。 |
| `.venv/bin/python -m drivemind.evaluate --mode dev --ledger /tmp/drivemind-s3-eval-ledger.jsonl` | 正常批退出 0，跨域执行并验证音量 36→30→36。注入批退出 1，天气失败时除湿跳过、独立音量步骤实际执行，另两行分别报告模型超时和报错。 |
| 上述产品 HTTP 服务的 10 次顺序请求 | 全走快路径，包含相对温度、音量、通风和除湿、撤销及重做。实际产品 `latency_ms` 平均 0.349 ms，最大 0.900 ms，均为单机运行时计时。10 个匹配 turn_id 的账本条目均无模型尝试，input/output token 为零。这是本地验证数据。 |
| 30 轮后再执行 10 次回归检查 | 测试覆盖按说话人归属召回、已提交前后值、天气地点指代和共享状态上的相对调整。每次规划最多注入 3 条近期及 3 条召回记录。会话内存保留 128 条，操作和撤销记录各保留 100 条。 |

CLI 输入样例与 HTTP 故障范围详见 `tests/v3/test_core_s3_*.py`。服务端模型账本按实际发出的 HTTP 尝试汇总供应商返回值。替身测试验证两次尝试汇总、缓存命中量单列、错误响应中已报告 usage 的保留及缺失值为 null。替身返回的 token 只用于校验汇总；本轮没有真实供应商 token 样本。

## 交接与剩余验证

- 下一步联调以本文件前半部分的地图、语音与现有 Registry 为合同。云语音业务适配器由 DSH 接入，高德地图和录音由 ZCode 接入。代理经过本地 HTTP 替身验证，真实 SDK 的请求路径和播放器行为待供应商环境验证。当前云环境没有已配置的 DeepSeek、高德、百炼变量，真实服务调用 0 次，本轮真实服务调用费用 0 元。
- 动态路由复用域元数据和界面来源。没有引入向量检索、二次独立运行时、平行 HTTP 契约或语音供应商实现。按需加载的 3→10 真实 token 差值、官方 A1 稳态及 T/T0/T2、真实长轮次模型表现仍待有授权的环境和 DSH 评测批提供原始证据。歌手切换及嗓子干触发餐饮可由模型基于接入后的业务工具规划，核心分支只具备基础音乐播放/暂停和扩展入口。
- S3-C01 至 S3-C05 均已由负责人选择。待负责人审核本 PR 和两个兄弟分支后安排集成；真实地图、百炼格式与 Windows 实机未验收。
