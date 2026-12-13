# F1 语音交互改进方案(W08,零费用设计稿;实施等 F2 授权)

审计基础:实读 `frontend/src/v3/services/speech.ts`(164 行)、`wav.ts`(71 行)、`Cockpit.vue` 语音段(152-296 行)、`api.ts` 语音端点(80-141 行)、`drivemind/services/speech.py` 出站 WS(百炼 Paraformer realtime-v2 / CosyVoice,仅凭证配置时启用)。

## 1. 已确认的核心缺陷:云语音"一次故障永久闩死"

现行实现(Cockpit.vue):
```
ttsCloudDown = true   ← 任何 postTts 返回 null(网络失败/404 未部署/5xx/非 audio 响应)
asrCloudDown  = true  ← 任何 postAsr 非 ok(missing 网络不可达 / unavailable 临时故障)
两者均无复位路径,仅页面刷新恢复 → 违反 VOICE-03
```
且混同四种语义:`not_configured`(404/未配置,永久)、`network_unreachable`(本地断网,可恢复)、`service_unavailable/timeout`(上游瞬时,可恢复)、`unsupported_format/size`(请求问题,换格式即可)。**浏览器兜底后用户几乎不可能再回到云端链路。**

## 2. 改进设计:语音服务状态机

### 2.1 状态定义(每通道独立:ASR / TTS)
```
unknown ──首次探测──> available
available ──调用失败──> degraded(立即切浏览器兜底,UI 标注"播报:浏览器")
degraded ──后台退避探测成功──> available(自动恢复,toast 告知)
degraded/not_configured ──探测返回 404/未配置──> not_configured(停止探测,显示配置指引)
探测节拍:30s → 60s → 120s → 300s(封顶),页面后台(tab hidden)暂停
```
- 探测 = `GET /api/v3/speech/status`(契约反馈 §7)或快照 speech 字段,轻量、无费用;
- not_configured 不重试,显示"云端语音未配置(dev 模式正常)"而非"故障";
- 恢复后下一次用户操作自然回到云端链路,无需刷新。

### 2.2 录音状态机(VOICE-04)
```
idle → starting(权限申请,可取消) → recording(波形+计时) → recognizing(可取消) → sent
                                          └→ cancel → idle(设备释放,零上传)
recording 自动停止:60s 上限,最后 5s 倒计时提示(现无上限,5MB≈160s 才事后报错)
starting 超时 8s 未获权限 → 显式失败文案(现静默返回 null)
```

### 2.3 播报与打断(VOICE-06/07)
- 播报通道唯一:`CloudTTS → audio 元素`;兜底 `speechSynthesis`;两者互斥并统一 `stopSpeaking()`;
- **麦克风抢占打断**:任何录音开始 → stopSpeaking()(现实现已停播报,保留);播报中点击麦克风直接开始录音(现有 busy 闸门禁止,需放开为"打断并录音");
- 优先级:`critical 提醒播报 > 用户主动"播报" > 普通回复自动播报`;提醒播报前 duck 音乐(见 2.5);
- 识别纠正(VOICE-05):识别完成后,转写文本先填入输入框并显示"识别结果:…(发送/修改/重说)"确认条,2.5s 无操作或用户点发送才执行——避免错误识别直接触发车控;连续交互模式下可跳过确认(可开关)。

### 2.4 连续交互与资源释放
- 会话级麦克风使用计数;每次录音结束(cancel/stop/error)必然 `release()`(现实现正确,保留+回归);
- 连续对话模式:识别→执行→播报→自动再开录音(可关闭);打断方式:点麦克风=重新录音,ESC=退出连续模式;
- 页面隐藏/失焦超 30s 自动取消进行中的录音与探测,防后台占麦。

### 2.5 音乐与语音协调(MEDIA-05)
- 音乐为模拟音频(合法素材)由 `<audio>` 播放;TTS 开始 → 音乐音量降至 20%;播报结束恢复;critical 提醒可暂停音乐;
- 实现于前端音频总线(单文件 `speech/player.ts`),不影响权威状态。

### 2.6 分段时延统计(VOICE-09)
```
voiceMetrics = { asr_upload_ms, asr_server_ms(processing_ms,契约新增), agent_ms(turn.latency_ms), tts_server_ms(X-TTS-Latency-Ms), tts_play_start_ms }
```
- 采样存内存 ring buffer(最近 20 轮),展示于技术详情抽屉(驾驶员不可见,UI-12)。

### 2.7 离线与兜底(VOICE-10/11)
- 链路降级序列:云端 ASR → 浏览器 ASR(标注"浏览器识别,结果由本机浏览器引擎提供") → 文字输入引导;
- **合规注意**:Chrome SpeechRecognition 实际会把音频送往 Google 服务器——并非纯本地。设计上:(a) UI 明确标注来源为"浏览器引擎"而非"本地";(b) 离线环境浏览器 ASR 必然失败,主兜底是文字输入(输入框永远可用,现有实现正确);(c) 赛事环境若断网,语音功能显示"离线模式:语音不可用,请使用文字",诚实降级;
- 浏览器 TTS(speechSynthesis)在 Windows 走本机语音引擎(Huihui 等),真离线可用,是可靠兜底;
- 评测语境(M5):来源标签云端/浏览器/模拟必须可见(VOICE-11,现有 chip 已具备,保留)。

## 3. 契约依赖(汇总自 02 号文档)
1. `GET /api/v3/speech/status`(或快照 speech 字段 + service.health 事件);
2. ASR 响应 `processing_ms`;TTS 响应 `X-TTS-Latency-Ms`;
3. `Notification.speak_text`(提醒播报);
4. `POST /api/v3/dev/simulate` kind=speech_fault(离线 E2E 模拟云语音故障/恢复,零费用)。

## 4. 测试计划(详表见 06 号文档 §3)
- 状态机单元测试(降级/恢复/封顶/后台暂停);
- E2E:stub 5xx → 断言立即降级+标注;stub 恢复 → 断言探测后自动回云;取消录音 → 设备释放(现有 wav.spec 保留);60s 超时自动停止;打断播报 → 音频停止+录音开始。
- 全部走 page.route 打桩与 fake media device,**E2E 永不触发真实云端与浏览器云识别**(F1 合规红线)。
