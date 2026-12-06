# DriveMind V3 评测适配层与内部自测（DSH）

> 本目录是 DriveMind V3 的**赛事评测适配层与内部量化自测入口**，由 DSH 负责。
> 页面、CLI、Python 函数和自测批处理共享同一个运行时
> `drivemind.assembly.create_runtime` 与同一权威模拟状态，不存在第二套后端。
>
> 本目录产出的是**内部自测证据，不是组委会官方评分**。官方 T0/T/T2、统计窗口和正式协议
> 尚未公布，相关字段保持 `null`；Mock 业务数据由本项目自造；供应商未返回 usage 时记为
> 未知（`null`），不是 0。只有快路径确实没有模型尝试时才记 0。

## 1. 三个评测入口

| 入口 | 用途 | 位置 |
| --- | --- | --- |
| Python 函数 | 单轮/批量，返回回复、有序实际工具调用、input token、LLM 调用次数，支持故障注入 | `evaluation_adapter/adapter.py::evaluate_turn` / `evaluate_rows` |
| JSONL CLI | 逐行读取 query/UI/fault，逐行返回完整 `TurnResult` | `python -m drivemind.evaluate` |
| 内部套件 CLI | 运行 m6_a1/a2/a2_fault/a3/a4/a5 自测并输出原始 JSONL/指标/报告 | `python -m evaluation_adapter` |

### 1.1 最短可复现：JSONL 直接 query → reply

```powershell
@'
{"action":"reset"}
{"query":"把主驾空调调到24度"}
{"query":"再高两度"}
{"query":"查上海天气，如果下雨就开启除湿，否则播放音乐"}
{"query":"查北京天气","fault":{"kind":"model_timeout"}}
{"query":"查北京天气","fault":{"kind":"model_error"}}
{"query":"查上海天气","fault":{"kind":"tool_failure","tool":"weather_lookup"}}
'@ | Set-Content turns.jsonl -Encoding utf8

.venv\Scripts\python.exe -m drivemind.evaluate `
  --mode dev --catalog all10 --input turns.jsonl `
  --output answers.jsonl --summary summary.json `
  --ledger .drivemind/final-correction-eval-ledger.jsonl
```

- 每行输出一个 `TurnResult`；`reply` 是助手回复，`actual_calls` 是**按序实际调用**，
  `usage.input_tokens`/`usage.llm_calls` 是本轮真实/缺失用量，`outcomes` 含 `injected` 标记。
- `--summary` 汇总轮次、状态、路径、LLM 调用、input/output 合计；任一轮 token 缺失时合计保持
  `null`。正常退出码 0；出现 `failed`/`partial` 或非法输入返回 1。
- `reset` 行重置会话；同会话连续 query 复用 session，多说话人用 `speaker` 字段。
- 无有效模型密钥时不得冒充真实模型；CLI 在 dev 下走本地规划，真实模型调用必须显式给
  `--mode contest|live` 并具备凭据。

### 1.2 Python 函数示例

```python
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from evaluation_adapter.adapter import evaluate_turn

runtime = create_runtime(Settings(catalog="all10"))
answer = await evaluate_turn(runtime, "把主驾空调调到24度")
# answer["reply"] / answer["actual_calls"] / answer["input_tokens"] / answer["llm_calls"]

failed = await evaluate_turn(
    runtime, "查上海天气", fault="tool_failure", tool="weather_lookup")
timeout = await evaluate_turn(runtime, "查北京天气", fault="model_timeout")
error = await evaluate_turn(runtime, "查北京天气", fault="model_error")
```

`fault` 支持 `tool_failure`（需工具名）、`model_timeout`、`model_error`。注入故障会在
`Outcome.injected` 和 JSONL 账本中标记，与真实故障区分；注入故障不产生真实外部调用。

## 2. 内部套件 CLI（离线优先）

```powershell
# 数据集/套件状态
.venv\Scripts\python.exe -m evaluation_adapter --suite list

# 完全离线：只验证评测链、结构化指标和故障语义，不产生真实模型调用
.venv\Scripts\python.exe -m evaluation_adapter --suite a2_fault --mode dev `
  --out-dir reports/evaluation/final-correction/offline/a2_fault

# 单套件（真实模型须由负责人授权预算，见下）
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest `
  --allow-paid-calls --budget-cny 0.50 --max-requests 40 `
  --budget-ledger .drivemind/final-correction-budget.json `
  --out-dir reports/evaluation/final-correction/paid/a2
```

- 真实调用**必须同时**显式传 `--allow-paid-calls`、`--budget-cny` 和 `--budget-ledger`；
  禁止无保护地使用 `--suite all --allow-paid-calls`，必须逐套件运行。
- `--dry-run` 只做离线上限估算，不发任何请求；`--check-balance` 只读核对余额。
- 输出目录默认 `reports/evaluation/s3-backend/`（旧记录），本轮新证据建议写到
  `reports/evaluation/final-correction/`，不得覆盖旧证据。
- 产出：`report.json`/`report.md`、`cases-<suite>.jsonl`、`metrics-<suite>.json`、
  `ledger-<suite>-<catalog>.jsonl`。

| 套件 | 数据集 | 度量 | 无真实模型时 |
| --- | --- | --- | --- |
| `m6_a1` | `m6_a1_30.jsonl` | 30 轮逐轮 messages/usage/input token、第 10/15/29/30 轮原始轮号、后 25 轮最大值、10 条记忆探针 | `blocked`/仅证据链 |
| `a2` | `a2_50.jsonl` | 50 条十域/跨域/干扰指令的有序工具选择正确率与整任务完成率 | `blocked` |
| `a2_fault` | `a2_fault.jsonl` | 10 条工具故障/模型超时/错误：实际注入、如实告知、独立步骤完成、冻结预期通过分列 | `blocked` |
| `a3` | `a3_fast.jsonl` | 12 条快路径零 LLM、`TurnResult.latency_ms` mean/p50/p95/max；10 条衔接探针需真实模型 | `partial` |
| `a4` | `a4_group.jsonl` | 同一 10 条指令在 base3/all10 的真实 usage 与正确率配对对照 | `blocked`（不把 chars/4 当 usage） |
| `a5` | `a5_ui.jsonl` | 组件级 seed 视图的 UI 指代解析（序号/重排/属性/选中项） | `component` |

状态含义：`measured` 真实配置下测量；`blocked` 缺少真实模型/凭据/授权，**不产出官方口径**；
`component` 仅组件级；`partial` 部分指标可测、部分缺失。真实浏览器 A5 由 ZCode 端到端负责，
scripted 组件不得冒充浏览器成绩。

## 3. 预算、故障与账本口径

- 任何真实调用前核对实际余额、剩余授权与无并发；不自动充值、不换模型、不关闭 TLS。
- `usage.llm_calls` 是实际外部模型请求尝试次数，不等于账单；供应商未返回 usage 保持
  `null/unknown`，缓存命中不从实际 input 扣除，真实零调用记 0。
- 故障注入：`tool_failure` 需给 `tool`；三类故障都记录注入标记。A2 故障报告把
  “实际注入确认”“如实告知失败”“独立步骤完成”“冻结预期通过”分列，不把如实告知当成任务完成。
- 数据、分母、失败记录和旧 `reports/evaluation/s5/` 原始证据只读；不得改冻结用例或预期来掩盖缺陷。
- 真实高德/百炼只在 live 模式、有本地凭据时启用；contest 使用真实 DeepSeek + 自造 Mock 业务；
  地图/云语音不可用时明确降级，不伪造实时结果。

## 4. 数据集与验收矩阵

数据目录 `datasets/` 为项目自造，不是官方题库；`FROZEN.json` 记录原/冻结 SHA256。
本轮 B 组验收矩阵见 [`ACCEPTANCE_MATRIX.md`](ACCEPTANCE_MATRIX.md)（M1–M6/A1–A5 全部评分
子项，逐项列输入、预期、实际结果、证据路径和通过/失败/未测）。该矩阵不声称官方满分，
真实量化复测须等总控集成通过后、在预算与并发授权下另起新目录执行。

## 5. 最短离线验证（建议先跑）

```powershell
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
.venv\Scripts\python.exe -m pytest -q
```

最终交付 CI 由总控合并后运行；本 README 不把本地自测写成官方成绩或最终全量浏览器验收。
