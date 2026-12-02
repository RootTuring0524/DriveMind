# S2-C 语音与评测装配交接

归属 A4 · Step 2 R2 · 2026-12-02

- C 在 `backend/speech` 实现语音服务及入站校验，以 `SpeechAdapter(provider).ingress()` 提供现有 `V2Ports.speech`。A 的 HTTP 与 WS 路由保持原样。集中验收时由 A 在正式主机装配 ASR 服务端凭据、语音授权及组件生命周期。
- 本地开发和赛事 CLI 通过明确的回环工作台调用现有 A HTTP 与 Runtime，再接入 B 工具。不启用 live。正式环境的沙盒工厂、权限、商业模型与高德授权由 A 的部署装配维护。
- 如需严格核对 TTS 回执的播放 ID 是否由当前 Runtime 响应发出，请在正式装配将 `SpokenReply.playback_id` 登记到受信服务。现有 C 回执服务验证会话内顺序与终态，有界保存。浏览器独立执行真实播报。
- 待集中验收用 Windows 实际设备、中文语音包和授权 ASR 密钥验证发送、播放、停止及打断。当前浏览器虚拟麦克风和供应商替身仅为接口回归证据。
