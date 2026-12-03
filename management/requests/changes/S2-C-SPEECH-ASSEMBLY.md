# S2-C 语音、地图与评测装配交接

归属 A4 · Step 2 R2 · PR #17 审查修正。接口变更待负责人批准。

## 语音装配

- 正式主机用受控的 `httpx.AsyncClient(follow_redirects=False, trust_env=False)` 构建 `speech_providers(client)`，将返回的 ASR、TTS 注入同一个 `SpeechAdapter`。使用 `speech.ingress()` 装配现有 `V2Ports.speech`，关闭主机时等待 `await speech.close()`。服务商各自读取服务端环境变量。
- A4 需在可信 Runtime 生成 `ChatResponse.speech` 后、响应序列化前调用 `speech.issue_playback(session_id, reply)`。只登记本次已授权会话及可信回复，前端、公开路由和语音识别文本都不能自行登记 ID。登记、取音频、现有 WS 回执和 HTTP 停止须共享同一服务实例。让会话归属由服务端身份绑定验证，覆盖录音上传、取消、编辑转写、取音频、回执和停止。重连无需销毁全会话，断开的浏览器任务要释放，服务端取消需与明确的所有权和任务生命周期绑定。
- **申请新增 A4 二进制入口** `GET /api/v2/speech/playback/{playback_id}/audio?session_id={session_id}`。冻结版 `SpokenReply` 继续只有 `playback_id` 和 `spoken_text`。浏览器只能提交会话及播放 ID，禁止接收任意待合成文本。验证身份及播放归属之后调用 `await speech.synthesize_playback(session_id, playback_id)`，以 `AudioClip.mime_type`、`AudioClip.audio` 返回 `audio/mpeg`，附 `Cache-Control: no-store` 和 `X-Content-Type-Options: nosniff`。沿用结构化 `PortError`，处理客户端断开取消上游合成。登记缺失、重放、过期、超限或供应商失败均应拒绝，不触发本机播报。
- C 已实现上述入口的前端消费、服务端合成方法和响应替身验证。本 PR 未装配新路由或自动登记。现有 A 路由受工作台回环模式保护，不支持正式身份鉴权。未完成登记时，后端会拒绝播报回执，包括本机 TTS。集中验收必须先完成登记再检查端到端回执。
- A4 使用现有 `vehicle_subscribe.after` 返回权威快照。C 在同一连接先绑定音乐再请求该快照。保留 B 的绑定释放和 Guard 复检。B 新连接仍可以返回历史状态，断线前的音频资产需要重新选择并取得新回执。

## Live 高德与评测

- A4 按 `AMapTransport`、`TravelServices` 与现有授权配置接入 B 的高德 Web 服务。只接受正式环境提供的 live 授权和批准的高德域名。
- 部署提供与座舱同源的 `/_AMapService`。按官方 JS API 2.0 安全代理文档配置地图样式、矢量底图和 Web 服务固定上游，在代理端注入 JS API 安全密钥，限制路径、域名和方法。域名登记在高德应用的 JS 白名单，服务端 Web 服务 Key 单独配置。代理不可按客户端参数选择主机，不记录带签名或密钥的原始查询。
- 工作台仅支持回环上的 dev 与 contest。真实模型 contest/base3 沿用冻结评测数据、隔离工厂、协议和审计，以正式授权 Key 验证；业务仍使用固定 fixture。Live 高德、Windows 麦克风及云 ASR/TTS、正式三方权限与语音装配均需另做验收。商业音乐授权继续待决定。

[负责人验收手册](../../steps/step_02/C_ACCEPTANCE_RUNBOOK.md) · [高德 JS API 安全代理说明](https://lbs.amap.com/api/javascript-api-v2/guide/abc/prepare)

## 2026-12-03 · A4 集中装配交付

本轮授权实现二进制交付路由。正式入口为 `python -m backend.step02`；由受信聊天结果自动登记，录音转写经一次性校验后进入 chat，二进制入口按同一浏览器登录和会话验证。正式主机安装受限同源高德代理，工作台和评测继续复用独立业务装配。裁决 live 服务权限由负责人在实机运行确认。冻结契约、正式阶段状态保持原样。上文保留原交接内容。[集中验收手册](../../steps/step_02/C_ACCEPTANCE_RUNBOOK.md)
