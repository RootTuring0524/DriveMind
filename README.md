# DriveMind V3.0 · 智能座舱模拟器

DriveMind 在本机浏览器中运行。对话、结果卡片、车辆状态、地图及语音入口位于同一页面，评测使用同一个运行时。车辆、音乐和票务均为模拟操作。产品版本 `9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`，交付证据版本 `02e644f2591c3bb2d199efe055fa2877a3fd3c6e`。[冻结 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/47606570291)

## 座舱双模式

准备 Python 3.12 和 Node.js 24，在源码根目录执行。首次运行安装一份锁定依赖，每次启动共用一次前端构建。

**Windows PowerShell**

```powershell
.\scripts\start-v3-dual.ps1
# 自定义端口，手动打开浏览器
.\scripts\start-v3-dual.ps1 -LivePort 8873 -ContestPort 8874 -NoBrowser
```

**Linux**

```sh
sh scripts/start-v3-dual.sh
# 自定义端口，手动打开浏览器
DRIVEMIND_PYTHON=python3.12 sh scripts/start-v3-dual.sh --live-port 8873 --contest-port 8874 --no-browser
```

启动器确认两端的健康检查后打开 [Mock模式](http://127.0.0.1:8774/)。座舱顶部可切换到 [真实模式](http://127.0.0.1:8773/)。可在各自的 `/api/v3/health` 查看后端实际运行的 `mode`。端口须为两个不同的空闲端口，可在 1024 至 65535 之间选择。端口占用时更换端口重试。Ctrl+C 停止本次启动的两个实例。重装依赖用 `-Install` 或 `--install`。

- **Mock模式 · contest** 使用已配置的真实 DeepSeek 和自造 Mock 业务，供比赛评测。后台禁用真实业务地图、定位和云语音，可用文字或可用的浏览器语音。
- **真实模式 · live** 使用已配置的 DeepSeek、高德地图及天气、导航、餐饮补能查询和百炼 ASR/TTS。模拟车辆、音乐和票务继续标为模拟，服务不可用时界面会显示配置或降级信息。

两个模式用独立进程维护各自的会话、车辆状态及结果引用。每次切换打开目标模式的新会话，终止录音和播报，进行中的请求须先完成，旧指令不会重发。账本分别写到 `.drivemind/dual-<启动ID>/{live,contest}.jsonl`。两种模式均可能产生 DeepSeek 费用，其他真实服务也按使用者的供应商账户计费。只在本机配置凭证。纯离线体验按下一节启动 `dev`。

## 1. 安装与无密钥演示

解压源码 ZIP，在含 `README.md` 的目录运行命令。准备 Python **3.12**、Node.js **24**（含 npm）及现代浏览器。锁定环境使用 Python 3.12.14 和 Node.js 24.22.3。Windows 脚本依赖 Python Launcher，先用 `py -3.12 --version` 检查。首次启动需要访问 Python/npm 软件源，脚本会按锁文件安装并构建页面。依赖装好后，`dev` 的文字、模拟车控与固定天气演示可离线运行。

**Windows PowerShell**

```powershell
$env:DRIVEMIND_MODE = 'dev'
$env:DRIVEMIND_CATALOG = 'all10'
.\scripts\start-v3.ps1
```

脚本等待健康检查成功后打开默认浏览器。仅启动服务可加 `-NoBrowser`。如果本机 PowerShell 策略阻止脚本，请核验发布来源并按本机或组织的执行策略运行。

**Linux**

```sh
DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 sh scripts/start-v3.sh
```

打开 `http://127.0.0.1:8773/`。服务只监听本机，`/api/v3/health` 应返回 `status: ok`、`mode: dev` 和 `catalog: all10`。停止用 Ctrl+C。端口占用时，Windows 加 `-Port 8873`，Linux 在同一命令前设置 `DRIVEMIND_PORT=8873`，并打开相应端口。重装依赖可加 Windows 的 `-Install` 或 Linux 的 `--install`。Linux 可用 `DRIVEMIND_PYTHON=python3.12` 指定解释器。

在同一对话依次输入：

1. “把主驾驶空调调到24度”，观察温度卡片和车辆状态同步更新。
2. “再高两度”，温度变为 26°C。再输入“撤销刚才的温度调整”，温度回到 24°C。
3. “查上海天气，如果下雨就开启除湿，否则播放音乐”。固定天气下为小雨，除湿执行，播放步骤按条件跳过。
4. “第一个”，定位当前可见结果中的首项。
5. 在有本地中文合成语音的浏览器里点击“播报”。离线演示可始终使用文字。部分浏览器语音、地图底图及云语音需要相应服务或网络。

S4 已完成 Windows 实机验收。最终 S6 压缩包的干净 Windows 解压验收另行记录。[S4 实机证据](handover/s4-windows.md)

## 2. 运行模式与本地配置

| 模式 | 规划 | 业务及使用场景 |
| --- | --- | --- |
| `dev` | 本地规则与 Mock 规划 | 无密钥演示、开发及 CI。固定业务数据。语法覆盖有限，用十域目录启动也仍是本地语法。 |
| `contest` | 已配置的真实 DeepSeek | 赛事自测。业务使用项目自造 Mock 数据，模拟当前位置默认上海。地图和云语音不可用时可用文字与浏览器播报。 |
| `live` | 已配置的真实 DeepSeek | 产品默认。已配置的高德、百炼服务可用时使用真实数据或音频，失败明确标注降级。模拟车控、音乐和票务保持模拟。降级天气不触发依赖操作。 |

`DRIVEMIND_CATALOG=all10` 为默认十域。A4 同组对照可显式设为 `base3`，只保留车控、天气、音乐；用 `all10` 加入导航、餐饮、补能、票务、停车、行程和车辆手册。产品脚本默认用 `live/all10`。进程环境变量优先于 `.env`，切换模式时检查当前终端旧变量，重启服务生效。

复制 [.env.example](.env.example) 为本地 `.env`（Windows `Copy-Item .env.example .env`，Linux `cp .env.example .env`）。新建配置时仅在自己电脑填写所需值，密钥只通过本地文件或安全环境注入。保管 `.env`、账本和证书文件，交付包只保留空密钥模板。

| 配置 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL` | `contest` 和 `live` 的模型；ID 使用账号确认可用的模型（归档评测用 `deepseek-flash`）。`DEEPSEEK_THINKING` 默认 `disabled`。 |
| `AMAP_WEB_KEY` | 可选 live 服务端天气、路线及 POI。 |
| `AMAP_JS_KEY`、`AMAP_JS_SECURITY_CODE` | 可选 live 地图。JS Key 使用受限浏览器 Key，Web Key 和安全码留在服务端。地图代理仅供本机同源使用。 |
| `DASHSCOPE_API_KEY`、`DASHSCOPE_ASR_MODEL`、`DASHSCOPE_TTS_MODEL`、`DASHSCOPE_TTS_VOICE` | 可选 live 百炼语音。模板含 Paraformer/CosyVoice 模型 ID，按账号、地域和音色验证。FFmpeg 仅用于可选兼容转码，浏览器默认 WAV 路径无需随包提供二进制。 |
| `DRIVEMIND_{LIVE,DEV,CONTEST}_TIMEOUT_S`、`DRIVEMIND_LEDGER` | 模式默认分别为 60/8/8 秒；账本可指定本地文件路径，默认 `.drivemind/ledger.jsonl`。 |
| `SSL_CERT_FILE` | 需要可信 CA 覆盖时设为管理员核验的 PEM CA 包绝对路径。HTTPS/WSS 保持证书验证。 |

Windows 受管网络可在启动前执行 `$env:SSL_CERT_FILE = 'C:\certs\verified-ca-bundle.pem'`。启动时会校验所配置的证书包可读。先核对系统时间、代理、证书和模型配置，避免反复发起真实请求。

## 3. 评测接口及复现

产品 HTTP 入口为 `POST /api/v3/turn`，OpenAPI 在 `/openapi.json`。请求接受 `query`、可复用的 `session_id`，以及可选 `speaker`、`input_source`、`ui`。首轮省略会话 ID，后续使用响应中的会话 ID。响应含 `reply`、`outcomes`、有序 `actual_calls`、`usage` 与车辆状态。产品 HTTP 用于正常执行，故障注入走隔离 CLI 或 Python 适配。 [公共契约](ARCHITECTURE.md#公共接口)

### 零付费命令行核验

将以下两行保存为 UTF-8 的 `turns.jsonl`。

```jsonl
{"query":"把主驾温度调到24度"}
{"query":"再高两度"}
```

Linux 运行如下，Windows 将 `.venv/bin/python` 替换为 `.\.venv\Scripts\python.exe`，参数相同。

```sh
.venv/bin/python -m drivemind.evaluate --mode dev --catalog all10 --input turns.jsonl --output answers.jsonl --summary summary.json --ledger .drivemind/offline-demo.jsonl
```

温度落在 26°C，两轮均零模型调用。加 `{"action":"reset"}` 可重置当前 CLI 会话。另建 UTF-8 的故障输入文件，选用以下记录：

```jsonl
{"query":"查上海天气，如果下雨就开启除湿，无论如何把音量调到35","fault":{"kind":"tool_failure","tool":"weather_lookup"}}
{"query":"查杭州天气","fault":{"kind":"model_timeout"}}
{"query":"查杭州天气","fault":{"kind":"model_error"}}
```

换用故障文件并各用新输出路径执行同一 CLI。含 `failed`、`partial` 或非法输入时返回 1。工具故障在 `outcomes` 中标记 `injected`，独立音量步骤仍可执行。模型故障在账本尝试中标记注入，真实请求数为零。Python 可调用异步 `evaluation_adapter.adapter.evaluate_turn(runtime, query, fault=..., tool=...)`，或通过 `evaluate_rows` 批处理。 [适配层说明](evaluation_adapter/README.md)

### 真实模型加 Mock 业务

准备本地 DeepSeek 凭据后，显式选择 `contest/all10`。启动网页时把前面的 `dev` 替换成 `contest`。预算受控的批量评测使用 `python -m evaluation_adapter`，可先离线列出套件并计算预算。

```sh
.venv/bin/python -m evaluation_adapter --suite list
.venv/bin/python -m evaluation_adapter --suite a2 --mode contest --catalog all10 --dry-run --budget-ledger .drivemind/judge-budget.json
```

确有复测授权且已核对余额、报价、账户模型后，按套件逐个执行。下面只示例如何给 **单个用例** 设上限，费用以供应商账单为准。

```sh
.venv/bin/python -m evaluation_adapter --suite a2 --mode contest --catalog all10 --max-cases 1 --allow-paid-calls --budget-cny 0.50 --max-requests 2 --budget-ledger .drivemind/judge-budget.json --out-dir .drivemind/judge-run-a2
```

同一批各套件沿用预算账本，输出各用新目录。正式内部复现按归档记录选 `m6_a1`、`a2`、`a2_fault`、`a3`、`a4`、`semantic`；A4 套件自行配对两种目录，A5 的 scripted 套件用于组件复核。需要顺序的会话完整重放。网页与简易 JSONL/Python 入口没有批量预算守卫，显式选择 contest 后慢路径可收费。 [复测证据和命令](reports/evaluation/s5/retest-20261206/README.md)

`usage.llm_calls` 统计实际外部模型请求尝试。账本保留脱敏 messages、原始供应商 usage、thinking 与缓存数。多次外部调用汇总已知的输入与输出用量，任一分量缺失时对应合计为 `null`，缓存命中不从输入量扣除。确无模型尝试的快路径记 0。本地 Mock 或被注入中断的规划尝试可有 `model_attempts`，其 `llm_calls` 为 0，Token 仍可能为 `null`。外部尝试数不代表账单。S5 原始失败（含 a2-13 与 sem-04/06）随归档保留，官方阈值、实际评审题库与联网口径尚未确认。 [S5 冻结结果](handover/s5-final-retest.md)

## 4. 工程与许可证

发布脚本使用 Python 哈希锁和 npm lockfile，V3 入口是 `drivemind.api:create_app` 与 `frontend/src/v3/main.ts`。回归使用显式 `dev/all10`，运行 `python -m pytest -q`、`python scripts/generate-v3-contract.py --check`、`npm --prefix frontend run build`。使用虚拟环境解释器。浏览器测试可先在 `frontend` 下运行 `npx playwright install chromium`，再从源码根目录运行 `npm --prefix frontend run test:e2e`。

[开源来源与审核](versions.md) · [Apache-2.0 许可文本](third_party/cockpit-agent/LICENSE) · [源码包清单与审查](handover/s6-delivery-audit.md)
