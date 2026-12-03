# Step 2 R2 · 座舱、地图、语音与 base3 集中验收

## 安装及配置

Windows 上准备 Git、Python 3.12（包括 `py` 启动器）、Node.js 24、Chromium 或 Playwright Chromium、FFmpeg、FFprobe，以及可用麦克风和耳机。需要本机播报时，在 Windows 的语言设置安装可用的本机中文语音包。安装 FFmpeg 后重开 PowerShell，检查两个命令都在 PATH 上；也可以通过模板中的 `SPEECH_FFMPEG`、`SPEECH_FFPROBE` 填写绝对路径。

```powershell
winget install --id Gyan.FFmpeg --exact
py -3.12 --version
node --version
ffmpeg -version
ffprobe -version
powershell.exe -NoProfile -File scripts/setup.ps1
Set-Location frontend
npx.cmd playwright install chromium
Set-Location ..
```

Linux 使用 `sh scripts/setup.sh`，Python 路径为 `.venv/bin/python`。从仓库根目录复制模板。已存在配置时手动合并选项，保留用户原有设置。

```powershell
Copy-Item evaluation_adapter/step02-backend.env.example .env
Copy-Item frontend/step02-public.env.example frontend/.env.local
```

| 组件 | 选择及设置 |
| --- | --- |
| 大模型 | dev 固定 Mock。contest 或正式 live 配置 `V2_MODEL_PROVIDER=qwen`、支持 Function Calling 的 `MODEL_NAME`（如已授权的 `qwen-plus`）、`MODEL_API_KEY` 和受准入限制的 `MODEL_BASE_URL`。也可选择受允许的 DeepSeek、OpenAI 或 Kimi。 |
| 高德后端 Web 服务 | 仅正式 live 主机接线。将授权 Web 服务 Key 配置为服务端 `AMAP_WEB_SERVICE_KEY`，由 A4 注入 B 服务；提供现有网络授权中的 `amap` 和 `restapi.amap.com`。使用与前端 JS Key 分开的应用凭据。 |
| 高德 JS API | `VITE_DRIVEMIND_MODE=live`，提供 Web 端 `VITE_AMAP_JS_KEY`、`VITE_AMAP_ALLOWED_HOSTS`（精确主机名，逗号分隔）和 `VITE_AMAP_SECURITY_SERVICE_HOST=/_AMapService`。高德管理台同时登记实际域名。通过部署反代提供同源路径，代理端配置 `AMAP_JS_SECURITY_CODE`。使用 HTTPS；只有本机回环允许 HTTP。 |
| ASR | DashScope 选择 `SPEECH_ASR_PROVIDER=dashscope`、`SPEECH_ASR_MODEL=paraformer-realtime-v2`、独立的 `SPEECH_ASR_API_KEY`。保留 `SPEECH_ASR_PROVIDER=openai` 与 `gpt-4o-mini-transcribe`。禁用选 `disabled`。WebM、Ogg、WAV 经服务器校验；DashScope 使用 FFmpeg 转成 16 kHz 单声道 PCM。 |
| 云 TTS | 设置 `SPEECH_TTS_PROVIDER=dashscope`、`SPEECH_TTS_MODEL=cosyvoice-v1`、`SPEECH_TTS_VOICE=longxiaochun`、独立的 `SPEECH_TTS_API_KEY`，前端设 `VITE_SPEECH_PLAYBACK_MODE=cloud`。该模型和音色是官方 SDK 的示例组合，可按授权替换为匹配的 CosyVoice 模型和音色。默认采用该组合，实际可用性需在供应商账号中核实。 |
| 本机 TTS | 服务器设 `SPEECH_TTS_PROVIDER=local`，前端明确选 `VITE_SPEECH_PLAYBACK_MODE=local`。需要 A4 登记播报任务，云服务出错时保留文字和失败状态。要关闭播报，服务器和前端均设 `disabled`。 |

仅 JS API 的浏览器 Key 可放入 `VITE_*`。模型、语音、Web 服务 Key 和高德安全码不得进入前端配置、截图、日志或 Git。Vite 环境变量变更后重启开发服务，生产环境需要重新构建。ASR/TTS 使用 DashScope 中国站 WebSocket 端点，不会自动切换区域、账号或服务商。[官方 DashScope ASR](https://github.com/dashscope/dashscope-sdk-python/blob/ab09df304ccba3f3b56ce0ff303cdfa2591ff39a/dashscope/resources/audio/asr.py) · [官方 DashScope TTS](https://github.com/dashscope/dashscope-sdk-python/blob/ab09df304ccba3f3b56ce0ff303cdfa2591ff39a/dashscope/resources/audio/tts.py) · [高德 JS API](https://lbs.amap.com/api/javascript-api-v2/guide/abc/prepare)

## 启动及验收

从仓库根目录开启两个 PowerShell。第一条启动已存在的回环 dev/contest 工作台，第二条启动座舱。Live 需先由 A4 部署正式主机及同源反代，工作台会拒绝 live 模式。复测工作台接收真实 ASR 可用显式语音配置，评测 CLI 不需要打开浏览器。

```powershell
& .\.venv\Scripts\python.exe -m uvicorn evaluation_adapter.workbench:create_workbench --factory --host 127.0.0.1 --port 8765
```

```powershell
npm.cmd --prefix frontend run dev
```

访问 `http://127.0.0.1:5173/v2`，Live 则访问正式部署的同源 `/v2`。

1. dev 与 contest 检查固定 Mock 地点和路线示意，浏览器不应请求高德脚本。Live 使用两个实际地点或手动输入起点与目的地，检查 POI、路线轨迹、视野和服务端距离/时长一致。撤销白名单、断开代理或缺少 Key 时，检查页面显示明确错误并且没有示意图冒充实时路线。
2. 连接耳机和真实麦克风，先暂停音乐，允许浏览器录音。读出中文控制指令，完成录音，核对实际转写；编辑温度后发送，确认真实 Runtime 收到编辑文本。另验拒绝麦克风权限、取消上传、超时、实际格式错误和 5 MiB/30 秒边界。取消后迟到的结果不应填回输入框。
3. 完成 A4 登记及音频入口后，触发语音回复，听取实际播报，核对 WS 同一 ID 的 `started → completed`。加载时取消、播放中停止或发新指令打断，检查无晚到播报、对象 URL 和录音释放；另一个已认证会话不能取音频或发回执。云失败应保留可读文字。单独切换本机模式，测试已安装的中文语音包。
4. 让车辆状态流切换并断开、恢复连接，确认采用当前服务端快照，旧流事件不会覆盖新状态。仅用合成或授权音频验证音乐重连、重新选曲和暂停回执。

## 正式 base3 命令

填好真实大模型配置后，使用固定 16 项数据集。输出留在仓库外再按归档流程保存；捕获退出码与真实调用账本，第十轮 Token 无供应商统计时保留未知。

```powershell
$env:DRIVEMIND_V2_MODE = 'contest'
$env:DRIVEMIND_V2_DOMAIN_PROFILE = 'base3'
$report = Join-Path $env:TEMP 'drivemind-step02-base3-contest.jsonl'
& .\.venv\Scripts\python.exe -m benchmark.base3 --profile contest --dataset benchmark/datasets/step02-base3.jsonl --output $report
Write-Output "base3 exit: $LASTEXITCODE"
```

原始 dev 为 7/16，保留 9 项失败与判定。真实模型分数、Windows 实测、live 高德与云语音、正式 A/B/C 接线均需负责人集中验收。合成 MP3 测试数据由 FFmpeg 产生 440 Hz 音调，没有使用商业曲库。

[A4 待装配及接口变更申请](../../requests/changes/S2-C-SPEECH-ASSEMBLY.md) · [原始 dev 逐轮证据](../../../reports/benchmark/raw/step02/base3-dev.jsonl)
