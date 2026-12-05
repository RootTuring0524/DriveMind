# DriveMind V3.0

DriveMind 是运行在浏览器里的智能座舱模拟器，支持车控、天气、音乐、导航、餐饮、补能、电影票务、停车、行程和手册问答。对话页面与评测 CLI 共用同一运行时。

## 启动

需要 Python 3.12 和 Node.js 24。正常启动默认 `live` / `all10`。首次安装依赖需要网络，日常启动可复用已安装依赖。两个启动脚本使用同一套公共配置，进程环境优先于本地 `.env`。

**Windows PowerShell**

    .\scripts\start-v3.ps1

脚本按需安装依赖、构建页面、启动后端并等待健康检查，然后打开默认浏览器。需要重新安装时加 `-Install`，仅启动服务时加 `-NoBrowser`。Windows 实机验收待完成。

**Linux**

    sh scripts/start-v3.sh

默认页面地址为 `http://127.0.0.1:8773`。健康接口为 `GET /api/v3/health`，本地 API 契约可从 `/openapi.json` 查看。启动端口可通过 Linux 的 `DRIVEMIND_PORT` 或 Windows 的 `-Port` 指定。

要用固定业务数据复现下面的演示，可在启动前显式选择 `dev`。

```powershell
$env:DRIVEMIND_MODE = 'dev'
$env:DRIVEMIND_CATALOG = 'all10'
.\scripts\start-v3.ps1
```

```sh
DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 sh scripts/start-v3.sh
```

在页面依次输入：

1. “把主驾驶空调调到24度”
2. “再高两度”
3. “查上海天气，如果下雨就开启除湿，否则播放音乐”
4. “查杭州天气，然后播放音乐”

固定天气下，模拟车辆温度从 24°C 变为 26°C，上海的小雨触发除湿，杭州查天气后启动模拟播放。结果卡片显示数据来源。浏览器提供中文语音时，可以点击“播报”。

## 运行模式

| 模式 | 模型 | 业务 |
| --- | --- | --- |
| `dev` | 本地语法规划，用于开发及 CI | 模拟车辆和固定业务数据 |
| `live`（产品默认） | 已配置的 DeepSeek Flash | 已配置且可用的高德服务优先。天气降级后仅供展示，相关条件操作按条件未知处理。音乐和车控使用模拟数据 |
| `contest` | 已配置的 DeepSeek Flash | 固定业务数据，正式数据及协议待组委会确认 |

`DRIVEMIND_CATALOG=all10` 开启十域。A4 对照显式使用 `base3` 与 `all10`，其中 `base3` 只开放车控、天气、音乐。

可复制 [.env.example](.env.example) 为本地 `.env`，或从安全环境注入配置。DeepSeek 模型 ID 以账户可用的 Flash 模型为准。百炼示例列出已批准的 `paraformer-realtime-v2` 与 `cosyvoice-v3-flash`，地域、音色和账户可用性需实际核对。云语音不可用时，界面保留浏览器语音或文字输入。

地图在 `live` 下使用受限的浏览器 JS Key 和同源 `/_AMapService` 代理。代理仅服务回环地址的同源请求，JS 安全码与高德 Web Key 由服务端保管。地图不可用时，界面保留结构化结果卡片。

### 超时、模型和可信证书

`DRIVEMIND_LIVE_TIMEOUT_S` 默认 60 秒，`DRIVEMIND_DEV_TIMEOUT_S` 和 `DRIVEMIND_CONTEST_TIMEOUT_S` 各默认 8 秒。配置为大于零的有限秒数。超时适用于每次规划、每个工具步骤、语音请求或地图代理请求。高德业务适配器在步骤上限内预留降级时间。快路径仍直接执行本地操作。

DeepSeek 默认发送 `thinking: {"type":"disabled"}`。可设置 `DEEPSEEK_THINKING=enabled`，模型 ID 由 `DEEPSEEK_MODEL` 继续决定。实际发送的 thinking 参数与该次模型请求一起写到账本。

使用已验证的系统 CA。若 Windows 上的受管网络需要额外信任根，从管理员取得并核验 PEM CA 证书包。该包应包含请求所需的信任根。启动前在同一 PowerShell 会话设置绝对路径。

```powershell
$env:SSL_CERT_FILE = 'C:\certs\verified-ca-bundle.pem'
.\scripts\start-v3.ps1
```

也可在本地 `.env` 设置 `SSL_CERT_FILE`。配置的文件会在启动时校验为可读取的 PEM CA 包，所有 HTTPS/WSS 请求保留证书验证。

## CLI 与验证

Linux 使用 `.venv/bin/python`，Windows 使用 `.venv\Scripts\python.exe`。示例 CLI 接收 UTF-8 JSONL，stdout 返回同一运行时的结构化结果。可将下面内容写入 `turns.jsonl`。

    {"action":"reset"}
    {"query":"把主驾空调调到24度"}
    {"query":"再高两度"}
    {"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
    {"query":"查北京天气","fault":{"kind":"model_timeout"}}

Linux 使用 `--mode dev --catalog all10` 运行。

    .venv/bin/python -m drivemind.evaluate --mode dev --catalog all10 < turns.jsonl

Windows PowerShell 可用 `cmd /c ".venv\Scripts\python.exe -m drivemind.evaluate --mode dev --catalog all10 < turns.jsonl"` 将文件字节送到 stdin。赛事配置显式传入 `--mode contest`。每个 CLI 进程有独立的模拟会话。多场景可提供 `session_id`，或使用 reset 重新初始化当前别名。故障种类为 `model_timeout`、`model_error`、`tool_failure`。工具故障需传工具名，例如 `"fault":{"kind":"tool_failure","tool":"weather_lookup"}`。执行失败或部分完成时退出码为 1，故障注入验收应同时核对返回码和故障字段。

CLI 的 `ui` 可传产品接口的 `view_id`、`revision`、`visible_ids` 和可选的 `selected_id`。固定输入文件可用 `"view":"latest"` 代替会话生成的 ID 与版本，CLI 将它解析为同一个 `TurnRequest`。以下示例按页面顺序重排两条结果，随后通过序号定位除湿结果。

    {"action":"reset"}
    {"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
    {"query":"第一个","ui":{"view":"latest","visible_ids":["s2","s1"]}}

结构化条目用 `步骤ID.业务ID` 表示。评测可更换 `visible_ids` 顺序、提供选中项或查询最低价，并在 `ui_target` 验证实际命中。详情见 [公共接口](ARCHITECTURE.md#公共接口)。

JSONL 账本默认保存于 `.drivemind/ledger.jsonl`。包含已脱敏请求、实际提交给模型的 messages、原始 usage、调用尝试、计划、实际调用、结果和车辆操作。外部请求尝试、Mock 计划和注入拦截分别记录。供应商缺失的 Token 保持 null，快路径没有模型尝试时记零。请在演示或交付前排除环境文件、账本和本地依赖目录。

运行测试及契约检查：

    DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 .venv/bin/python -m pytest -q
    DRIVEMIND_MODE=dev .venv/bin/python scripts/generate-v3-contract.py --check
    npm --prefix frontend run build
    DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e

可省略 Chromium 路径，并在 frontend 目录用 `npx playwright install chromium` 安装 Playwright 管理的 Chromium。后续协作边界见 [架构](ARCHITECTURE.md)，移植来源见 [versions.md](versions.md)，当前验收与交接见 [HANDOVER.md](HANDOVER.md)。
