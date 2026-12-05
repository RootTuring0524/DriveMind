# reports/evaluation/s3-backend — S3 内部自测原始证据

> 本目录是 **dev / 内部自测**证据，不是组委会官方评分；官方 T0/T/T2、统计窗口、正式评测协议未公布，
> 报告里保持 `null`。真实外部服务调用 0 次，费用 0 元（未配置真实凭证，未发付费模型请求）。

## 内容

| 路径 | 说明 |
| --- | --- |
| `report.md` / `report.json` | 汇总报告（状态、指标、未知项、费用说明） |
| `cases-<suite>.jsonl` | 逐用例原始记录：回复、路径、状态、实际工具、usage、时延、失败原因 |
| `metrics-<suite>.json` | 套件原始指标（M6 token 曲线/内部观察、A3 时延、A4 两 catalog 对照、A5 UI 解析） |
| `ledger-<suite>-<catalog>.jsonl` | 运行时 JSONL 账本（脱敏 messages、实际 usage、故障注入标记） |
| `evidence/` | evaluate CLI、HTTP 冒烟、全量 pytest、契约检查、npm/前端构建日志与 evaluate 输入输出 |

## 套件状态（本次运行）

| 套件 | 状态 | 原因 |
| --- | --- | --- |
| `a2` | blocked | 无真实模型/未授权付费调用 |
| `a2_fault` | blocked | 同上 |
| `a3` | partial | 快路径时延/零 LLM 调用可测；8 条衔接探针需真实模型 |
| `a4` | blocked | 只给 messages payload 字符数与 chars/4 估算（不是真实 token） |
| `a5` | component | 组件级 UI 指代解析（脚本化 seed 视图） |
| `m6_a1` | blocked | 无真实模型 usage，不产出 token 曲线结论；仅保留证据链结构 |

## 重新生成

```powershell
.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode dev --out-dir reports/evaluation/s3-backend
```

真实模型口径（需负责人明确预算授权并配置 `DEEPSEEK_API_KEY`/`DEEPSEEK_MODEL` 后）：

```powershell
.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode contest --allow-paid-calls --out-dir reports/evaluation/s3-real
```

`--allow-paid-calls` 缺省为关闭：缺省运行时不会产生任何真实模型请求。证据中的 `blocked`/`component`
不得当作官方评分或真实 token 数据引用。
