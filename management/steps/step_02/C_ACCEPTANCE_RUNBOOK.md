# Step 2 R2 · 三方集中验收手册

## Windows 安装与启动

准备 Git、Python 3.12（含 `py`）、Node.js 24、Chromium、可用麦克风及耳机。需要本机中文播报时，从 Windows 语言设置安装中文语音包。

```powershell
winget install --id Gyan.FFmpeg --exact
# 安装后重开 PowerShell，再执行下列命令
py -3.12 --version
node --version
ffmpeg -version
ffprobe -version
powershell.exe -NoProfile -File scripts/setup.ps1
npm.cmd --prefix frontend run build
Set-Location frontend
npx.cmd playwright install chromium
Set-Location ..
```

从仓库根目录复制模板到被 Git 忽略的 `.env`。已存在配置时合并需要的字段。生成一份操作员令牌，若需验收只读权限再生成独立的观察员令牌。令牌只填入本机私有配置。

```powershell
Copy-Item evaluation_adapter/step02-backend.env.example .env
& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

| 用途 | 实际配置入口 |
| --- | --- |
| 登录与会话 | `DRIVEMIND_OPERATOR_TOKEN` 必填，`DRIVEMIND_OBSERVER_TOKEN` 可选。浏览器登录后由服务器发放 HttpOnly、SameSite=Strict cookie，并为每个标签页新开独立会话。同一进程服务一辆仿真车；观察员有读权限，操作员才可写入或在非 live 环境使用评测沙盒。Cookie 有效期 8 小时。重启后重新登录。 |
| 模式与域 | `DRIVEMIND_V2_MODE=dev|contest|live`。dev 为 Mock 模型及固定业务；contest 使用已授权模型及固定业务；live 使用已授权模型、真实高德及显式选定的语音服务。`DRIVEMIND_V2_DOMAIN_PROFILE=base3|step2_extension`；完整地图路线及补能验收选 `step2_extension`。 |
| 大模型 | contest/live 填 `V2_MODEL_PROVIDER`、`MODEL_NAME`、`MODEL_API_KEY` 和供应商获准的 `MODEL_BASE_URL`。百炼千问可用已授权的 `qwen-plus` 和 `https://dashscope.aliyuncs.com/compatible-mode/v1`。 |
| 高德 | live 必须填写不同的 `AMAP_WEB_SERVICE_KEY`、`AMAP_JS_API_KEY`、`AMAP_JS_SECURITY_CODE`。Web Key 由 B 的服务使用；浏览器只获得 JS Key；同源 `/_AMapService` 由服务器发送安全码。高德控制台域名白名单须登记实际使用的主机。 |
| ASR | live 可配 `SPEECH_ASR_PROVIDER=dashscope`、`SPEECH_ASR_MODEL=paraformer-realtime-v2`、独立 `SPEECH_ASR_API_KEY`。OpenAI 改选 `openai` 与对应模型/Key。关闭选 `disabled`。若 PATH 不含工具，以 `SPEECH_FFMPEG` 和 `SPEECH_FFPROBE` 配绝对路径。 |
| TTS | live 云播报选 `SPEECH_TTS_PROVIDER=dashscope`、`SPEECH_TTS_MODEL=cosyvoice-v1`、`SPEECH_TTS_VOICE=longxiaochun`、独立 `SPEECH_TTS_API_KEY`。本机播报选 `local`，关闭选 `disabled`。配置失败或云请求失败时保留明确错误，不自动换供应商。 |

启动只需一个终端，生产构建由同一主机提供。默认打开 `http://127.0.0.1:8765/v2`。启动前的检查应输出 `configuration_valid` 和 `external_requests: 0`；通过后才开始实际第三方验证。

```powershell
& .\.venv\Scripts\python.exe -m backend.step02 --check
& .\.venv\Scripts\python.exe -m backend.step02
```

Linux 对应使用 `.venv/bin/python` 和 `sh scripts/setup.sh`。旧 `backend.main:app` 和课堂回环工作台保留原用途；正式入口在 live 下拒绝旧 v1 接口、合成音乐及评测写入。已有独立 Vite 工作台才使用 `frontend/step02-public.env.example`。正式入口由服务端提供模式、播报模式与浏览器公共地图配置，无需第二份前端配置。

如确需用 HTTPS 域名验收，将 `DRIVEMIND_PUBLIC_ORIGIN` 配成完整同源 HTTPS（无需末尾斜线），由本机受控反向代理将同源 HTTP 与 WebSocket 转发到回环 8765，保留原始 Host。后端不采信转发身份头。安全码、Web Key、模型与语音 Key 不得进入 `VITE_*`、Git 或日志。仅 JS Key 可交给浏览器。

如验收网络要求代理，设置服务端 `DRIVEMIND_UPSTREAM_HTTPS_PROXY` 为运营方可信的公网出站代理，TLS 使用系统信任链。代理应拒绝连接内网与受保护网络。Linux 托管环境可在启动前执行 `export DRIVEMIND_UPSTREAM_HTTPS_PROXY="$HTTPS_PROXY"`。当前选项为空时使用原直连模式，高德继续连接经过公网校验的固定 IP。代理模式仍先校验公网 DNS，向代理提交固定的高德域名和允许路径，由代理负责最终路由。浏览器 SDK 使用浏览器自身的网络设置。代理认证和 API 密钥仅由服务端读取。

## 自动化回归

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m scripts.contracts.validate_contracts
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:e2e
& .\.venv\Scripts\python.exe -m pytest -q tests/e2e/test_step02_c_speech_review.py -k codec
& .\.venv\Scripts\python.exe scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output (Join-Path $env:TEMP 'drivemind-step01-mock.json')
```

通过条件为原有断言及集中装配新增断言全部通过、契约生成一致、Step 1 Mock 25/25，并在已安装 FFmpeg/FFprobe 的 Windows 或 Linux 验收机看到 WAV、WebM、Ogg 三项均通过。常规 CI 若未安装工具会标明跳过；机器有工具时实际运行三项。

## 集中验收通过条件

| 项目 | 操作及通过条件 |
| --- | --- |
| 登录、权限及 WS | 错误令牌、跨会话读取及观察员写入均拒绝；操作员双标签在 1440×900 和 1280×720 无横向溢出，实时采用权威车况与版本。退出登录后现有会话凭据失效。断线重连后同步当前流。换流仅用自动化测试实例触发，旧历史游标返回 409。 |
| 高德真实路线 | 用 live 登录并输入实际出发地与目的地，选择规划路线；地点解析、路线几何、底图、距离和耗时应来自高德且能在浏览器展示。核对开发者工具中底图经同源 `/_AMapService`，浏览器请求和响应没有安全码。空 Key、错误白名单或供应商失败显示明确错误，无 Mock 路线。另验天气、附近餐饮、加油及充电。 |
| Windows 麦克风与 ASR | 用真实麦克风录制中文指令，结束录音，核对转写；编辑温度再发送，观察实际执行前后的车辆版本和温度。另验麦克风权限拒绝、取消上传、无效格式和长度限制；取消后迟到的转写不能提交。 |
| Windows 云 TTS | 通过已转写的指令触发播报，听到实际音频；HTTP 只使用服务器登记的 playback ID，返回 `audio/mpeg` 与 `Cache-Control: no-store`。WS 应出现同一 ID 的开始及完成回执。验证合成中取消、播报中停止、新指令打断、注销释放、其他会话及重放拒绝。撤销云服务权限后只显示失败与文字回复，本机模式需显式切换。 |
| 模型、记忆及音乐 | 核对供应商真实调用和 Token，含单工具、跨域及普通对话和第十轮。陌生会话无法借用另一会话的相对温度历史。dev/contest 用合成曲目验证选曲、播放、暂停、实际回执、断线重绑及旧回执拒绝。Live 当前不提供商业曲库。 |

## 正式 base3

填写已授权的模型参数后执行。评测适配器与正式入口共享 A/B 运行装配；评测命令在单独的本机隔离实例内运行，contest 业务与地图固定，不读取 live 地图或语音服务。

```powershell
$env:DRIVEMIND_V2_MODE = 'contest'
$env:DRIVEMIND_V2_DOMAIN_PROFILE = 'base3'
$report = Join-Path $env:TEMP 'drivemind-step02-base3-contest.jsonl'
& .\.venv\Scripts\python.exe -m benchmark.base3 --profile contest --dataset benchmark/datasets/step02-base3.jsonl --output $report
Write-Output "base3 exit: $LASTEXITCODE"
```

保留全部 16 项原始判定、逐轮失败、实测调用次数及 Token。供应商未报告的数值保留为未知。dev 基线为 7/16，已有 9 项失败保留。真实模型、真实高德、Windows 麦克风与云语音通过条件需由负责人实机记录。[无密钥配置模板](../../../evaluation_adapter/step02-backend.env.example) · [原始 dev 逐轮证据](../../../reports/benchmark/raw/step02/base3-dev.jsonl) · [高德安全代理说明](https://lbs.amap.com/api/javascript-api-v2/guide/abc/prepare)
