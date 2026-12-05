# 评测适配层与内部自测（DSH / S3）

本目录是 DriveMind V3 的赛事评测适配层与内部量化自测入口，由 DSH 负责（S3）。
产品页面、评测入口与自测批处理共享**同一个运行时** `drivemind.assembly.create_runtime`
和同一套权威模拟状态，不存在第二套后端。

> 本目录产出的是**内部自测证据**，不是组委会官方评分。官方 T0/T/T2、统计窗口和正式协议
> 尚未公布，所有相关字段保持 `null`；Mock 业务数据由本项目自造；真实模型 usage 缺失时记为
> 未知（`null`）而不是 0；只有快路径确实零模型调用时才记 0。

## 1. 三种评测入口

| 入口 | 用途 | 位置 |
| --- | --- | --- |
| Python 函数 | 单轮/批处理，返回回复、有序实际工具调用、input token、LLM 调用次数，支持故障注入 | `evaluation_adapter/adapter.py::evaluate_turn` / `evaluate_rows` |
| JSONL CLI | 逐行读取 `TurnRequest` 行，逐行返回完整 `TurnResult`；支持工具故障与模型超时/错误 | `drivemind.evaluate`（`python -m drivemind.evaluate`） |
| 内部套件 CLI | 运行 M6/A1、A2、A3、A4、A5 自测并输出原始 JSONL、指标 JSON 和报告 | `python -m evaluation_adapter` |

Python 函数示例：

```python
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from evaluation_adapter.adapter import evaluate_turn

runtime = create_runtime(Settings(catalog="all10"))
answer = await evaluate_turn(runtime, "把主驾温度调到24度")
# answer["reply"], answer["actual_calls"], answer["input_tokens"], answer["llm_calls"]
failed = await evaluate_turn(runtime, "查上海天气", fault="tool_failure", tool="weather_lookup")
```

`fault` 支持 `tool_failure`（需工具名）、`model_timeout`、`model_error`。注入故障会在
`Outcome.injected` 和 JSONL 账本中标记，可与真实故障区分；注入故障不计外部调用费用。

JSONL CLI 示例：

```powershell
@'
{"action":"reset"}
{"query":"把主驾空调调到24度"}
{"query":"再高两度"}
{"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
{"query":"查北京天气","fault":{"kind":"model_timeout"}}
'@ | Set-Content turns.jsonl -Encoding utf8
.venv\Scripts\python.exe -m drivemind.evaluate --mode dev --input turns.jsonl --output answers.jsonl --summary summary.json --ledger .drivemind/eval-ledger.jsonl
```

正常批返回 0；存在 `failed`/`partial` 或非法输入时返回 1。`--summary` 汇总轮次、状态、
路径、LLM 调用次数与 token 合计；token 合计只要有一轮缺值就保持 `null`。

## 2. 内部自测套件

```powershell
# 列出数据集状态
.venv\Scripts\python.exe -m evaluation_adapter --suite list
# 本地自测（不发起付费模型调用）
.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode dev
# 单套件
.venv\Scripts\python.exe -m evaluation_adapter --suite a3 --mode dev
# 真实模型（仅在负责人授权预算且已配置凭证后）
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --allow-paid-calls
```

输出目录默认 `reports/evaluation/s3-backend/`：

- `report.json` / `report.md`：汇总报告，包含每套件状态、指标、未知项和费用说明
- `cases-<suite>.jsonl`：逐用例原始记录（回复、路径、工具、usage、时延、失败原因）
- `metrics-<suite>.json`：套件指标原始值（如 M6 token 曲线、A3 时延、A4 对照）
- `ledger-<suite>-<catalog>.jsonl`：本轮账本（完整脱敏 messages、实际 usage、注入故障）

| 套件 | 数据集 | 度量 | 无真实模型时 |
| --- | --- | --- | --- |
| `m6_a1` | `m6_a1_30.jsonl` | 30 轮逐轮 messages/usage 与 input token 曲线；官方 T0/T/T2 未知只给内部观察值；30 轮后 10 条记忆探针 | `blocked`：只验证证据链（messages/usage 记录能力），不产出官方口径 |
| `a2` | `a2_50.jsonl` | 50 条十域/跨域/干扰指令的工具选择正确率 | `blocked` |
| `a2_fault` | `a2_fault.jsonl` | 10 条工具故障/模型超时/错误的如实告知与独立步骤完成率（内部口径） | `blocked` |
| `a3` | `a3_fast.jsonl` | 快路径 `TurnResult.latency_ms` 分位数、真实零 LLM 调用率、账本证据；记忆衔接需真实模型 | `partial`：快路径指标可测，衔接指标为 `null` |
| `a4` | `a4_group.jsonl` | 同一组指令在 base3/all10 下真实 usage 与选择正确率对照 | `blocked`：只给 messages payload 字符数及 `chars/4` 估算（明确标注估算） |
| `a5` | `a5_ui.jsonl` | 组件级：脚本化 seed 结果视图后本地 UI 指代解析（序号/重排/属性/选中项） | `component` |

状态含义：`measured` 真实配置下测量；`blocked` 缺少真实模型/凭证/授权，不产出官方口径；
`component` 仅组件级测量；`partial` 部分指标可测、部分缺失。

### 预算与付费调用

`--allow-paid-calls` 是**显式授权开关**：只有同时满足 `--mode live|contest`、已配置
`DEEPSEEK_API_KEY` 与 `DEEPSEEK_MODEL`、并传入该开关时才会构造真实模型规划器。否则套件
在本地 Mock 配置下执行并标记 `blocked`，**不会**产生真实模型请求或费用。真实调用次数、
token 与费用以供应商账单和账本为准；本报告只记录尝试次数，不估算金额。正式批量真实评测
前需负责人确认预算。

## 6. S4 真实服务最小探测（`live_probe`）

S4 真实服务专项使用独立的最小探测脚本 `evaluation_adapter.live_probe`；它不属于自动测试，
只在负责人明确授权时执行一次每类服务的最小验证，并输出脱敏证据：

```powershell
# 只做配置与最坏情况预算检查，不发任何网络请求
.venv\Scripts\python.exe -m evaluation_adapter.live_probe --dry-run
# 真实最小探测（每类服务一次；需要 live 模式与本地 .env 凭证）
.venv\Scripts\python.exe -m evaluation_adapter.live_probe --allow-paid-calls --budget-cny 1.0 --timeout-s 45 --out reports/evaluation/s4-backend/live-probe.json
```

- 预算：项目 S4 探测共享池 20 元；本脚本默认只申请 DSH 的 1 元切片，脚本先计算最坏情况
  估算（按官方单价与请求数上限），超预算立即拒绝，不重试、不充值、不切换模型。
- 证据：模型 ID、请求次数、供应商 usage（token/字符数/音频秒数）、音频大小、路线米数/秒数、
  转写文本；**不含密钥、Authorization 头或 `.env` 内容**。真实账单仍以供应商控制台为准。
- 当前结果（2026-12-06 本机，脱敏）：DeepSeek `deepseek-flash` 单次规划成功（546/46 token）、
  高德天气/餐饮 POI/加油站 POI/驾车路线真实返回、CosyVoice `cosyvoice-v3-flash` 真实合成
  20 计费字符、Paraformer `paraformer-realtime-v2` 真实转写与合成文本一致。证据与多次尝试
  记录见 `reports/evaluation/s4-backend/`。
- 已知环境约束（需负责人/核心协调）：本机对外部端点使用 TLS 拦截代理，真实 DeepSeek 需要
  导出系统 CA（`SSL_CERT_FILE`）才能通过 TLS；产品默认执行上限已按 D-009 协调为 live 可配置
  60 秒（dev 8 秒、contest 独立配置），DSH 内部 AMap/天气预算按配置值 0.8 倍缩放、不再有固定
  30 秒内部上限，并为明确失败/降级保留 20% 余量。详见 `handover/s4-backend.md`。

### 缺失 usage 与计费证据口径（D-011）

- 供应商未返回的用量（如 Paraformer `billable_duration_s`、DeepSeek token）保持 `null/unknown`，
  **不得把缺失用量等同于零费用**；客户端超时也不能证明供应商未计费。
- Paraformer 费用估算：优先用供应商计费时长；缺失时使用独立记录的 `audio_seconds_sent`
  乘官方单价，并在 `estimate_basis` 明确标注为“按时长估算”。`free_quota_assumption` 记录
  免费额度假设（北京地域每月 36,000 秒）且注明未验证；`actual_bill_status` 固定为
  `pending_console_verification`，真实账单以供应商控制台为准。
- 既有历史探测证据不被改写；可用以下命令生成派生统计（不联网、不调用真实 API）：

```powershell
.venv\Scripts\python.exe -m evaluation_adapter.live_probe --summarise-dir reports/evaluation/s4-backend
```

该命令写出 `probe-accounting.json`，标注每个历史文件的实际请求数、音频时长、用量是否已知、
历史估算与“账单待核对”状态。

## 3. 数据集

数据集由本项目自造（`datasets/`），内容与口径见 `datasets/README.md`。它们不是组委会
官方题库，也不包含任何真实密钥或个人数据。数据集只引用工具名与可代码验证的期望（车辆
数值、有序工具、来源、零调用等），不把回复文本逐字写死。

## 4. 与核心团队的接口对齐

- 评测与产品共享 `POST /api/v3/turn` 对应的 `Runtime.turn`；CLI/Python 函数不做特殊分支。
- 语音 HTTP 入口（`/api/v3/speech/*`）与地图配置/代理由核心团队维护；DSH 只提供
  `drivemind/services/speech.py::create_speech(settings)` 适配器工厂（协议替身已验证，真实
  百炼调用待负责人配置凭证后在受控环境验证）。
- 扩展域工具通过 `drivemind/services/extension_domains.py::register_tools` 注册；评测在
  `catalog=all10` 下使用十域，`base3` 用于 A4 对照。

## 5. 已知限制

- 官方未公布 T0/T/T2、统计窗口与故障计分细则；本层不猜测，只给内部观察值。
- 当前分支未配置真实 DeepSeek/高德/百炼凭证，真实联网与真实 token 标注为未验证。
- 本地自测机器为开发环境；时延与 token 数值不代表赛事评审环境。
- `a5` 为组件级测量（脚本化 seed 视图），端到端模型指代需真实模型单独测量。
