# DriveMind V4.0 · 评委快速运行指南

> 本指南面向 Windows 10/11。解压后双击根目录的 **一键启动.bat** 即可启动完整产品。
> 正式产品使用真实 DeepSeek、高德地图/POI/路线/天气与百炼 ASR/TTS；模拟车辆、音乐、
> 影片/票务及赛事题面要求的 Mock 业务会明确标注。未通过真实 API 时不冒充通过。

## 1. 首次准备（只需一次）

- Windows 10/11，现代浏览器（Edge/Chrome）。
- **Python 3.12**：安装时勾选 “Add Python to PATH” 与 py launcher；`py -3.12 --version` 应可运行。
- 首次启动需要联网安装 Python 依赖（以及可选的前端依赖；本包已带预构建前端，通常无需 Node.js）。
- 若公司/学校网络需要镜像，可先设置 `PIP_INDEX_URL` 或 `npm_config_registry`。
- 绝对路径、中文路径、含空格路径均支持；建议解压到可写目录。

## 2. 启动真实 API 产品

1. 解压 ZIP 到任意可写目录（路径可含中文/空格）。
2. 双击 **`一键启动.bat`**。
3. 首次运行会自动创建 `.venv`、安装缺失依赖、加载根目录 `.env`、启动后端、检查健康并打开浏览器。
4. 地址一般为 `http://127.0.0.1:8773/`；若端口被占用会自动尝试后续端口，控制台会打印实际地址。
5. **停止**：双击 **`停止.bat`**，或在本包启动的控制台按提示关闭。不要结束无关进程。

评委专用预配置包已在根目录包含 `.env`，无需申请或重新填写 API 密钥。
`.env` 仅在本机使用，不应上传、截图或转发；真实调用可能产生供应商费用。
安全源码包不含 `.env`，可双击 **`离线演示.bat`** 体验 dev 界面，或按 `.env.example` 配置后启动真实服务。

## 3. 验证真实 API 已经生效

启动后访问 `http://127.0.0.1:8773/api/v3/health`，应看到：

```json
{"status":"ok","mode":"live","catalog":"all10","configured":{"model":true,"map":true,"location":true,"speech":true}}
```

在产品中输入：

- `查一下上海天气` → 天气卡片来源应为 `real`（高德实时观测；不是未来预报）。
- `推荐上海的餐厅` → 结果来源应为 `real`（高德 POI）。
- `导航到上海外滩` → 路线应为 `real`；无可靠当前位置时会诚实要求城市/起点，不伪造路线。
- `把主驾空调调到24度` → 快路径、零 LLM 调用、模拟车辆状态更新。
- ASR/TTS 通过浏览器语音按钮或后端语音入口实际调用百炼；来源在界面/服务状态中区分。

真实调用失败时优先给出明确错误或降级标识，不把 Mock 结果标成 real。

## 4. 官方赛事评测入口

在源码根目录、已完成一次安装后运行（**contest = 真实 DeepSeek + 赛事 Mock 业务**）：

```powershell
.\.venv\Scripts\python.exe -m drivemind.evaluate --mode contest --catalog all10 `
  --input judge-turns.jsonl --output answers.jsonl --summary summary.json `
  --ledger .drivemind\judge-ledger.jsonl
```

`judge-turns.jsonl` 每行一个请求，示例：

```jsonl
{"query":"把主驾空调调到24度","speaker":"driver"}
{"query":"再高两度","speaker":"driver"}
{"query":"撤销刚才的温度调整","speaker":"driver"}
{"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
```

输出字段：`reply`、`speech`、`status`、`path`、`actual_calls`、`outcomes`、
`usage.input_tokens`、`usage.llm_calls`、`vehicle`、`operations`、`view`。
`usage` 缺失时为 `null/unknown`，不会伪填 0；真实零调用才记 0。
详细评测数据在 `.drivemind/judge-ledger.jsonl` 与 `summary.json`。

产品 HTTP 入口：`POST /api/v3/turn`；契约：`/openapi.json`。
赛事隔离/离线冒烟：`离线演示.bat`（dev，无真实模型调用）。
contest 仍用真实 DeepSeek，业务地图/语音/餐饮等按赛事要求 Mock，并在界面明确标注。

## 5. 包内关键文件

| 路径 | 说明 |
| --- | --- |
| `一键启动.bat` / `start.bat` | Windows 双击启动 |
| `停止.bat` | 停止本包启动的后端 |
| `离线演示.bat` | dev 离线/零外网演示 |
| `delivery/start.ps1` / `stop.ps1` | 启动/停止实现 |
| `frontend/dist/` | 预构建前端（无需 Node） |
| `drivemind/` | FastAPI 后端与统一运行时 |
| `evaluation_adapter/` | 评测适配层、冻结数据与 CLI |
| `tests/` | pytest 回归 |
| `.env` / `.env.example` | 评委本地配置 / 空模板 |
| `RELEASE_NOTES.md` | 版本、SHA、已知限制 |

## 6. 已知限制（如实）

- 车辆、音乐、影片/票务、车辆手册为模拟/Mock；不执行真实车控或交易。
- 高德天气只使用当前观测；不能冒充未来预报。
- 真实位置不可得时路线/导航必须要求城市或起点，不生成虚假路线。
- 赛事官方阈值、官方题库及最终提交规则以组委会通知为准；本包不宣称官方满分。
- 首次依赖安装需要网络；已安装依赖后可重复启动，网络/供应商故障时按界面标识降级。
- 真实调用费用由供应商账户计费；本包不做充值、不换供应商、不关闭 TLS。

如需帮助，请保存 `logs/server.stderr.log`（不含 `.env` 内容）并联系交付负责人。
