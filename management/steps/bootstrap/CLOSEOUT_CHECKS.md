# Bootstrap 负责人复验

## GitHub Actions

在已登录并可访问 GitHub API 的终端查询 `bootstrap/foundation`，将 `headSha` 与拟验收的提交逐字核对，记录对应的运行链接及 `success` 结论。

```text
gh run list --repo RootTuring0524/DriveMind --branch bootstrap/foundation --workflow ci.yml --limit 10 --json headSha,status,conclusion,url
```

## 真实模型与工具调用

使用支持 OpenAI 兼容函数工具调用的真实模型。首次配置时将根目录 `.env.example` 复制为 `.env`。在本机文件或批准的密钥配置中设置以下变量，避免打印密钥或将其写入报告。

| 环境变量 | 配置值 |
| --- | --- |
| `MODEL_ADAPTER` | `openai_compatible` |
| `MODEL_BASE_URL` | 提供方的 HTTPS API 前缀，例如该提供方的 `/v1` 路径 |
| `MODEL_NAME` | 提供方的确切模型标识，且该模型支持函数工具调用 |
| `MODEL_API_KEY` | 提供方分配的真实密钥 |

1. 从仓库根目录运行连通性探测。Windows 执行 `& ".venv/Scripts/python.exe" -m scripts.doctor --check-model`，Linux 执行 `.venv/bin/python -m scripts.doctor --check-model`。返回码必须为 0，输出必须包含 `Model probe passed (openai_compatible)`。
2. 启动一个新的后端进程，Windows 执行 `./scripts/start.ps1 backend`，Linux 执行 `sh scripts/start.sh backend`。新进程从 22°C 和版本 0 开始。
3. 在另一个终端用下列 PowerShell 命令检查真实模型模式、工具执行结果及模拟器状态；可在 Windows PowerShell 或 PowerShell 7 中运行。只提交合成测试指令。

```powershell
$ErrorActionPreference = 'Stop'
$api = 'http://127.0.0.1:8765/api/v1'
$health = Invoke-RestMethod "$api/health"
if ($health.model_mode -ne 'openai_compatible') { throw 'Expected real compatible model mode.' }

$before = Invoke-RestMethod "$api/vehicle/state"
if ($before.driver_temperature_c -eq 26) { throw 'Start a fresh simulator before checking the state change.' }
$session = [Guid]::NewGuid().ToString()
$request = @{ session_id = $session; message = '将主驾驶空调调到26度' } | ConvertTo-Json -Compress
$utf8 = [Text.Encoding]::UTF8.GetBytes($request)
$reply = Invoke-RestMethod "$api/chat" -Method Post -ContentType 'application/json; charset=utf-8' -Body $utf8
if (
    $reply.model -ne 'openai_compatible' -or -not $reply.success -or
    $reply.tool_result.name -ne 'set_driver_temperature' -or -not $reply.tool_result.success -or
    $reply.tool_result.decision.decision -ne 'ALLOW'
) { throw "Expected an allowed temperature tool. Error code: $($reply.error.code)" }

$after = Invoke-RestMethod "$api/vehicle/state"
if ($after.driver_temperature_c -ne 26 -or $after.version -ne ($before.version + 1)) {
    throw 'Expected 26 Celsius and exactly one simulator state update.'
}
$trace = Invoke-RestMethod "$api/traces?session_id=$session"
$allowed = $trace | Where-Object {
    $_.request_id -eq $reply.request_id -and $_.mode -eq 'openai_compatible' -and
    $_.stage -eq 'tool' -and $_.tool_name -eq 'set_driver_temperature' -and $_.decision -eq 'ALLOW'
}
if (-not $allowed) { throw 'Missing matching ALLOW trace.' }
Write-Output "PASS: compatible provider, set_driver_temperature ALLOW, $($before.driver_temperature_c) -> $($after.driver_temperature_c) C, version $($after.version)"
```

在验收记录中保留提交、提供方及模型名、探测结果、请求 ID、决策和状态差值。只通过连通性探测时，单独记录工具调用未通过或未运行。

## Windows 实机

1. 使用 Windows x64 工作区，准备 Python 3.12（包含 `py` 启动器）和 Node.js 24。执行 `py -3.12 --version`、`node --version`、`npm.cmd --version` 核对工具链。使用干净的 Windows 检出，或确认现有 `.venv` 是该检出的 Windows Python 3.12 环境。
2. 在仓库根目录的 PowerShell 运行 `./scripts/setup.ps1`，确认退出码 0。执行 `& ".venv/Scripts/python.exe" -m pip check` 和 `npm.cmd --prefix frontend run build`，确认依赖检查和类型检查及构建均通过。
3. 在两个 PowerShell 窗口分别运行以下命令。第一窗口显式设置 Mock 模式供 Windows 平台验证。

   ```powershell
   $env:MODEL_ADAPTER = 'mock'
   ./scripts/start.ps1 backend
   ```

   ```powershell
   ./scripts/start.ps1 frontend
   ```

4. 在第三窗口执行 `Invoke-RestMethod 'http://127.0.0.1:8765/api/v1/health'`，确认 `status=ok`、`model_mode=mock`。浏览器打开 `http://127.0.0.1:5173`，确认座舱显示实时连接。发送“将主驾驶空调调到26度”，核对页面和 `Invoke-RestMethod 'http://127.0.0.1:8765/api/v1/vehicle/state'` 均为 26°C，再发送 100°C 确认被拒且版本保持。两个服务窗口分别按 Ctrl+C 停止。
5. 保存 Windows 版本、PowerShell 版本、提交 SHA、各脚本退出码，以及健康检查、构建和状态验证的结果。
