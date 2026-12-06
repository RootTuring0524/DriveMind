# DriveMind V3.0 · 智能座舱模拟器

DriveMind 在本机浏览器中提供对话、结果卡片、车辆状态、地图和语音。评测入口与座舱共用同一个运行时。

## 1. 一键启动

解压到可写目录，在含 `README.md` 的根目录运行。准备 Python **3.12**、Node.js **24**（含 npm）和现代浏览器。Windows 先用 `py -3.12 --version` 确认 Python Launcher 可用。首次启动需访问 Python/npm 软件源，脚本安装哈希锁定依赖、构建前端并启动一个回环服务。

| 平台 | 启动命令 |
| --- | --- |
| Windows PowerShell | `.\scripts\start-v3.ps1` |
| Linux | `sh scripts/start-v3.sh` |

健康检查确认实际模式后打开 [127.0.0.1:8773](http://127.0.0.1:8773/)。`/api/v3/health` 默认显示 `mode: live`、`catalog: all10` 和 `configured` 的布尔配置状态。默认启动显式选用 `live/all10`，终端或旧 `.env` 的模式、目录设置不会改变这次选择。Ctrl+C 停止本次启动的服务。PowerShell 执行策略按本机或组织要求处理。

| 操作 | Windows 参数 | Linux 参数 |
| --- | --- | --- |
| 改用空闲端口 | `-Port 8873` | `--port 8873`（也支持 `DRIVEMIND_PORT`） |
| 仅启动服务 | `-NoBrowser` | `--no-browser` |
| 重装依赖 | `-Install` | `--install` |
| 离线冒烟 | `-Mode dev` | `--mode dev` |
| 赛事 Mock 座舱 | `-Mode contest` | `--mode contest` |

Linux 可用 `DRIVEMIND_PYTHON=python3.12` 指定解释器。模型配置缺失时启动器和页面会给出指引；凭证无效会在相关调用中显示错误。相关服务只有在实际调用时才验证配置是否有效。

**发给授权评委的正式参赛 ZIP 已在根目录预配置 `.env`。** 解压后可直接启动，无需申请或重新填写 API 密钥。ZCode 在本地打包时使用负责人已配置的文件。请仅在获授权范围内使用该压缩包，并妥善保管配置与本地账本。GitHub 源码版提供空的 [.env.example](.env.example)。

## 2. 产品和比赛配置

| 模式 | 规划 | 业务 |
| --- | --- | --- |
| `live` | DeepSeek | 已配置的高德地图、天气、导航、餐饮、补能、停车和百炼 ASR/TTS。行程卡片标明实际数据来源。车辆、音乐、影片与票务为模拟，车辆手册是自造知识库。真实位置不明时提供城市或地址。 |
| `contest` | DeepSeek | 赛事评测专用，业务数据为项目自造 Mock；界面会标出模拟位置或结果。云地图与云语音关闭，文字仍可用。 |
| `dev` | 本地规则和 Mock 规划 | 开发和无密钥冒烟，支持文字、模拟车控和固定天气。 |

正式按赛事业务需使用 `contest`。真实服务座舱用于产品联调展示，供应商调用可能计费。`base3` 仅供 A4 对照，只启用车控、天气、音乐，`all10` 是完整目录。评测时通过 CLI 显式指定目录。

| 配置 | 用途 |
| --- | --- |
| `DEEPSEEK_MODEL`、`DEEPSEEK_API_KEY` | `live` 和 `contest` 的模型配置；归档评测用 `deepseek-flash`。`DEEPSEEK_THINKING` 默认 `disabled`。 |
| `AMAP_WEB_KEY` | `live` 的服务端天气、路线与地点查询。 |
| `AMAP_JS_KEY`、`AMAP_JS_SECURITY_CODE` | `live` 的地图底图。JS Key 使用受限浏览器 Key；安全码和 Web Key 留在服务端。 |
| `DASHSCOPE_API_KEY`、`DASHSCOPE_ASR_MODEL`、`DASHSCOPE_TTS_MODEL`、`DASHSCOPE_TTS_VOICE` | `live` 的百炼识别和播报。浏览器优先生成 WAV，FFmpeg 仅用于可选格式兼容。 |
| `DRIVEMIND_{LIVE,DEV,CONTEST}_TIMEOUT_S`、`DRIVEMIND_LEDGER` | 超时默认分别 60/8/8 秒。座舱默认账本为 `.drivemind/ledger.jsonl`。 |
| `SSL_CERT_FILE` | 需要自定义可信 CA 时，填写管理员核验的 PEM CA 包绝对路径，HTTPS/WSS 保持证书验证。 |

GitHub 源码使用者可复制 `.env.example` 为本地 `.env`。服务凭证和超时按进程环境优先、`.env` 次之加载。若出现已配置但调用失败，核对账户、模型、网络和证书。业务卡片依实际来源显示模拟、实时、缓存或降级，一次请求的业务数据来源与语音合成来源分别展示。

## 3. 评委命令行评测

正式入口为 `python -m drivemind.evaluate --mode contest --catalog all10`。在已执行安装的源码根目录，把下列内容保存为 UTF-8 的 `turns.jsonl`。每行一个对象；连续省略 `session_id` 会沿用同一会话。`speaker` 可选 `driver` 或 `passenger`，用 `{"action":"reset"}` 开始新会话。

```jsonl
{"query":"把主驾空调调到24度","speaker":"driver"}
{"query":"再高两度","speaker":"driver"}
{"query":"撤销刚才的温度调整","speaker":"driver"}
```

**Linux**

```sh
.venv/bin/python -m drivemind.evaluate --mode contest --catalog all10 --input turns.jsonl --output answers.jsonl --summary summary.json --ledger .drivemind/judge-ledger.jsonl
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m drivemind.evaluate --mode contest --catalog all10 --input turns.jsonl --output answers.jsonl --summary summary.json --ledger .drivemind/judge-ledger.jsonl
Get-Content answers.jsonl -Encoding UTF8
```

省略 `--input` 和 `--output` 可用标准输入输出。上述三轮应依次显示 24°C、26°C、24°C，均为零 LLM 调用。测试天气、音乐或跨域规划可在同一文件追加自然语言请求，`contest` 仍使用 Mock 业务，模型慢路径会请求 DeepSeek。

| 字段 | 读取方式 |
| --- | --- |
| `reply`、`speech`、`status` | 文本回复、短口语播报、成功/部分完成/失败/待澄清 |
| `actual_calls` | 实际调用的工具及参数，按执行顺序排列；`outcomes` 同时列出跳过、失败或注入的步骤 |
| `usage.input_tokens`、`usage.llm_calls` | 实际供应商输入 Token 总数和外部模型请求尝试次数；缺失 Token 为 `null`，缓存命中不扣减输入量 |
| `vehicle`、`operations`、`view` | 权威模拟车辆状态、实际提交的操作及当前结果快照 |
| `--ledger`、`--summary` | 逐轮 JSONL 留存完整脱敏 `messages`、原始 `usage` 和故障标记；summary 汇总轮数、状态、调用及已知用量 |

退出码 `0` 表示输入非空且没有失败、部分完成或无效行；`1` 表示出现以上情况之一。待澄清单独记录。产品 HTTP 使用 `POST /api/v3/turn`，查看 `/openapi.json` 可见正式字段；故障注入使用隔离的 CLI 或 Python 评测入口。

### 三类故障注入

将以下行保存为 `faults.jsonl`，沿用上面的命令，将 `--mode contest` 换成 `--mode dev`，并为输入、输出、摘要与账本指定新路径，以便零付费独立核验。

```jsonl
{"query":"查上海天气，如果下雨就开启除湿，无论如何把音量调到35","fault":{"kind":"tool_failure","tool":"weather_lookup"}}
{"query":"查杭州天气","fault":{"kind":"model_timeout"}}
{"query":"查杭州天气","fault":{"kind":"model_error"}}
```

第一个用 `outcomes[].injected` 核实天气故障；除湿因天气未知跳过，独立音量操作仍执行。后两行分别返回 `model_timeout` 与 `model_error`，账本中有注入标记，真实模型调用为零。批量受预算约束的真实复测使用 `python -m evaluation_adapter`，示例和原始证据见下列文档。 [评测适配层说明](evaluation_adapter/README.md) · [S5 冻结复测](handover/s5-final-retest.md)

## 4. 验证与许可

开发者可用 `python -m pip install -r requirements.txt` 在 Python 3.12 虚拟环境安装哈希锁依赖，前端用 `npm --prefix frontend ci`。CI 显式使用 `dev/all10`，负责 pytest、生成契约核对、Vite 构建和 Chromium E2E。浏览器测试先在 `frontend` 目录运行 `npx playwright install chromium`，再从根目录运行 `npm --prefix frontend run test:e2e`。

[来源与审查状态](versions.md) · [Apache-2.0 许可](third_party/cockpit-agent/LICENSE) · [最终整改交接与打包清单](handover/final-core.md)
