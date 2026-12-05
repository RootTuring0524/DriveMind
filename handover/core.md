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
