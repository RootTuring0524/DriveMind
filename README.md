# DriveMind V3.0

DriveMind 是运行在浏览器里的智能座舱模拟器。S2 公共基线覆盖主驾空调、音量、天气和模拟音乐。对话页面与评测 CLI 共用同一运行时。

## 启动

需要 Python 3.12 和 Node.js 24。默认 dev 模式使用本地规划和固定业务数据，首次安装依赖需要网络。日常启动可复用已安装依赖。

**Windows PowerShell**

    .\scripts\start-v3.ps1

脚本按需安装依赖、构建页面、启动后端并等待健康检查，然后打开默认浏览器。需要重新安装时加 `-Install`，仅启动服务时加 `-NoBrowser`。Windows 实机验收待完成。

**Linux**

    sh scripts/start-v3.sh

默认页面地址为 `http://127.0.0.1:8773`。健康接口为 `GET /api/v3/health`，本地 API 契约可从 `/openapi.json` 查看。启动端口可通过 Linux 的 `DRIVEMIND_PORT` 或 Windows 的 `-Port` 指定。

在页面依次输入：

1. “把主驾驶空调调到24度”
2. “再高两度”
3. “查上海天气，如果下雨就开启除湿，否则播放音乐”
4. “查杭州天气，然后播放音乐”

固定天气下，模拟车辆温度从 24°C 变为 26°C，上海的小雨触发除湿，杭州查天气后启动模拟播放。结果卡片显示数据来源。浏览器提供中文语音时，可以点击“播报”。

## 运行模式

| 模式 | 模型 | 业务 |
| --- | --- | --- |
| dev | 本地语法规划，用于开发和验收闭环 | 固定天气、模拟车辆和音乐 |
| live | 已配置的 DeepSeek Flash | 高德天气优先。不可用时，已覆盖城市可以回落到标注降级的固定天气，降级天气不触发条件操作 |
| contest | 已配置的 DeepSeek Flash | 固定业务数据。S2 提供开发 fixture，正式数据及协议待组委会确认 |

本机配置可复制 [.env.example](.env.example) 为已忽略的 `.env`，或从安全环境注入。DeepSeek 模型 ID 以账户可用的 Flash 模型为准。高德 Web Key 仅由服务端使用。百炼和地图前端配置已留入口，S2 页面使用浏览器语音，地图渲染及云音频后续接入。模拟音乐更新车辆媒体状态。

## CLI 与验证

Linux 使用 `.venv/bin/python`，Windows 使用 `.venv\Scripts\python.exe`。示例 CLI 接收 UTF-8 JSONL，stdout 返回同一运行时的结构化结果。可将下面内容写入 `turns.jsonl`。

    {"action":"reset"}
    {"query":"把主驾空调调到24度"}
    {"query":"再高两度"}
    {"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
    {"query":"查北京天气","fault":{"kind":"model_timeout"}}

Linux 运行：

    .venv/bin/python -m drivemind.evaluate --mode dev < turns.jsonl

Windows PowerShell 可用 `cmd /c ".venv\Scripts\python.exe -m drivemind.evaluate --mode dev < turns.jsonl"` 将文件字节送到 stdin。每个 CLI 进程有独立的模拟会话。多场景可提供 `session_id`，或使用 reset 重新初始化当前别名。故障种类为 `model_timeout`、`model_error`、`tool_failure`。工具故障需传工具名，例如 `"fault":{"kind":"tool_failure","tool":"weather_lookup"}`。执行失败或部分完成时退出码为 1，故障注入验收应同时核对返回码和故障字段。

CLI 的 `ui` 可传产品接口的 `view_id`、`revision`、`visible_ids` 和可选的 `selected_id`。固定输入文件可用 `"view":"latest"` 代替会话生成的 ID 与版本，CLI 将它解析为同一个 `TurnRequest`。以下示例按页面顺序重排两条结果，随后通过序号定位除湿结果。

    {"action":"reset"}
    {"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
    {"query":"第一个","ui":{"view":"latest","visible_ids":["s2","s1"]}}

结构化条目用 `步骤ID.业务ID` 表示。评测可更换 `visible_ids` 顺序、提供选中项或查询最低价，并在 `ui_target` 验证实际命中。详情见 [公共接口](ARCHITECTURE.md#公共接口)。

JSONL 账本默认保存于 `.drivemind/ledger.jsonl`。包含已脱敏请求、实际提交给模型的 messages、原始 usage、调用尝试、计划、实际调用、结果和车辆操作。外部请求尝试、Mock 计划和注入拦截分别记录。供应商缺失的 Token 保持 null，快路径没有模型尝试时记零。请在演示或交付前排除环境文件、账本和本地依赖目录。

运行测试及契约检查：

    .venv/bin/python -m pytest -q tests/v3
    .venv/bin/python scripts/generate-v3-contract.py --check
    npm --prefix frontend run build
    PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e

可省略 Chromium 路径，并在 frontend 目录用 `npx playwright install chromium` 安装 Playwright 管理的 Chromium。后续协作边界见 [架构](ARCHITECTURE.md)，移植来源见 [versions.md](versions.md)，当前验收与交接见 [HANDOVER.md](HANDOVER.md)。
