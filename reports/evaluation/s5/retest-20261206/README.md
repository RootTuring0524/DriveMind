# S5 最终真实量化复测证据（`retest-20261206`）

- 冻结产品 SHA：`9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`（最终集成 CI 47604218691 成功）
- 分支：`test/v3-s5-final-retest`；模式：contest + 真实 `deepseek-flash`（thinking disabled）
  + Mock 业务 + 原 8 秒超时；同一冻结数据集（`evaluation_adapter/datasets/FROZEN.json`）。
- 内部自测，**不是官方评分**；T0/T/T2 保持 null。
- baseline 原始证据 `reports/evaluation/s5/baseline/` 未改写；本目录独立保存复测结果。

## 目录

| 路径 | 内容 |
| --- | --- |
| `run-metadata.json` | 产品 SHA、模式、预算 cap/费用、执行顺序、数据冻结与边界 |
| `balance-observations.json` | 复测前后只读余额、cap 计算、并发确认与账单口径 |
| `budget-ledger.json` | 独立复测预算账本（cap 2 CNY；100 次请求；每请求前预留/usage 结算） |
| `preflight/` | 2 次真实预检 + 余额证据 + dry-run |
| `preflight/a2/` | 预检 a2 前 5 条（2 次模型调用） |
| `m6_a1/ a2/ a2_fault/ a3/ a4/ semantic/ a5/` | 每个套件原始 cases、完整脱敏 messages ledger、metrics、run、budget、runner report |
| `logs/` | 各套件实际运行日志（无密钥） |
| `summary/report.md|json` | 最终报告（含 baseline vs retest 对比表、主指标、预算、数据散列、失败清单） |
| `summary/chart-data.json` | Token 曲线、A2/A2f 逐条、A3 时延/衔接、A4 配对、预算数据 |
| `summary/analysis.md` | 最终复测分析（含第 29 轮请求体对比、失败/策略差异、费用与未完成项） |

## 复现命令（脱敏，无密钥）

```powershell
$env:SSL_CERT_FILE = "<系统 CA bundle；本机 TLS 拦截代理需要，TLS 校验不关闭>"
$dir = "reports/evaluation/s5/retest-20261206"
# 只读余额 / dry-run
.venv\Scripts\python.exe -m evaluation_adapter --check-balance --mode contest --out-dir "$dir/preflight"
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --allow-paid-calls --budget-cny 2 --max-cases 5 --dry-run
# 2 次真实预检（纳入同一预算账本）
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --allow-paid-calls `
  --budget-cny 2 --budget-ledger "$dir/budget-ledger.json" --max-requests 200 `
  --max-cases 5 --out-dir "$dir/preflight/a2"
# 逐 suite（不要 --suite all --allow-paid-calls）
foreach ($suite in 'm6_a1','a2','a2_fault','a3','a4','semantic') {
  .venv\Scripts\python.exe -m evaluation_adapter --suite $suite --mode contest --allow-paid-calls `
    --budget-cny 2 --budget-ledger "$dir/budget-ledger.json" --max-requests 200 `
    --out-dir "$dir/$suite"
}
.venv\Scripts\python.exe -m evaluation_adapter --suite a5 --mode dev --out-dir "$dir/a5"
# 聚合 + baseline 对比
.venv\Scripts\python.exe -m evaluation_adapter.s5_report --runs-root "$dir" --out "$dir/summary" `
  --label retest --product-sha 9521a69d13a84f2edefe00e50ed43b4b27d6b7b7 `
  --budget-ledger "$dir/budget-ledger.json" --balance "$dir/balance-observations.json" `
  --compare-summary reports/evaluation/s5/baseline-summary/report.json
```

- 入口拒绝付费 `--suite all`；每套件独立子目录；达到 cap 或账户异常时停止，不充值/不换模型。
- 本轮 100 次真实模型调用（含预检 2），估算 0.32636 元，unknown usage 0；共享账户/相对余额
  记录见 `balance-observations.json`，实际账单以供应商控制台为准。
