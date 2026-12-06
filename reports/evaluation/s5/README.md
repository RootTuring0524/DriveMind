# S5 真实量化评测 · 证据目录说明

> 本目录是 DSH 的 S5 内部自测证据，**不是赛事官方评分**。官方 T0/T/T2、正式题库与统计窗口
> 未公布，报告中保持 null；未返回 usage 不记 0；业务数据为 Mock/自造 fixture。

## 目录

| 路径 | 内容 |
| --- | --- |
| `run-metadata.json` | 运行元信息、价格来源、余额观察、预算计划/实际、结果摘要、复测约定 |
| `pricing-evidence.json` | DeepSeek 官方价格页面核实值（2026-12-06 抓取）与保守换算 |
| `balance-observations.json` | 只读余额核对记录（共享账户，含并发切片观察；无模型 token） |
| `preflight/` | 2 次真实预检（a2 前 5 条）+ 余额证据文件 |
| `baseline/` | **冻结真实基线**：m6_a1 / a2 / a2_fault / a3 / a4 / semantic / a5 各一目录 |
| `baseline/m6_a1/` 等 | 每目录含 `cases-*.jsonl`（逐条证据）、`ledger-*.jsonl`（完整脱敏 messages/usage/attempts）、`metrics-*.json`、`run-*.json`、`budget-*.json`、runner 的 report |
| `baseline-summary/` | 聚合报告 `report.md/json`、图表原始数据 `chart-data.json`、分析 `analysis.md`、核心缺陷候选 `core-issue-candidates.md`、统计核查 `statistical-audit.md` |
| `budget-ledger.json` | 预检预算账本（cap 7 CNY，2 次请求） |
| `budget-ledger-baseline.json` | baseline 共享预算账本（cap 5 CNY，104 次请求；每请求前预留、usage 返回后结算） |
| `regression/` | 若运行离线测试/评测回归，另建目录；不得覆盖基线 |
| `retest-20261206/` | **最终集成真实复测**（产品 SHA `9521a69…`）：独立目录/预算账本、原始 cases/ledger/metrics、summary 报告与 baseline↔retest 对比、analysis；不覆盖 baseline |

最终集成复测详情见 `handover/s5-final-retest.md` 与 `retest-20261206/summary/`。

## S5 后端专项补充修复（D-013 ~ D-015，离线，无真实调用）

- D-013：`drivemind/services/fixtures.py::resolve_query_city()` + `data/landmarks.json` 修复
  通用地标/城市解析；燃油、餐饮、充电 Mock 业务在地标附近查询下返回结构化结果。
- D-014：`fixtures.CURRENT_CITY/mock_current_city()` 作为 contest 模拟位置单一来源；仅 Mock
  分支使用并显式标注“模拟当前位置/模拟地标”；live 真实路径不变。自造 dining/fuel/weather
  数据覆盖全部 14 个 fixture 城市。
- D-015：只改 `drivemind/services/cinema.py` 的 movie/showtime 工具描述（同一文件归属 DSH），
  核心 prompt `drivemind/services/model.py` 仍归 Codex，无重叠修改。
- 离线测试：`tests/v3/test_backend_s5_mock_business.py`（16 项）；全量离线 pytest 通过。
- baseline 原始证据未被改写；a2-13 等失败在最终集成 SHA 后按复测方案验证，详见
  `handover/s5-evaluation.md` §4.1/§9。

## 关键约束

- **预算**：S5 内部切片 DSH 16 / ZCode 4 / Codex 0（合计不超过原 20，非平台硬限额）；
  实际账户余额低于内部切片，因此 baseline 采用 5 CNY **余额感知**硬上限（预检另用 7 CNY 账本），
  每请求前由 `evaluation_adapter/budget.py` 预留、settle 真实 usage；unknown usage 保留预留并标记，
  绝不当 0；未充值、未换模型。
- **模式**：contest + 真实 DeepSeek Flash + thinking disabled + Mock 业务；contest 超时独立配置
  （默认 8s）。真实慢路径延迟与超时按实际失败保留，不隐藏。
- **失败**：原始失败证据不删除；A2 故障注入中的 model_timeout/model_error 是注入故障，不是
  环境缺陷，聚合报告会排除它们以便真实环境问题可辨。
- **A5**：scripted 组件只作辅助证据；真实浏览器端到端由 ZCode 负责。
- **复测**：baseline 目录只读；后续复测写入 `retest-<date>/`，同一冻结数据集，记录产品 SHA 差异。
  本轮 DSH 未改产品代码，无 DSH 复测。

## 复现命令

```powershell
$env:SSL_CERT_FILE = "<系统 CA bundle；本机 TLS 拦截代理需要>" 
# 离线预算预检（不发请求）
.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --dry-run
# 只读余额
.venv\Scripts\python.exe -m evaluation_adapter --check-balance --mode contest --out-dir reports/evaluation/s5/preflight
# 真实套件（逐个 suite，必须带 --budget-cny 与共享 ledger；不要用 --suite all --allow-paid-calls）
.venv\Scripts\python.exe -m evaluation_adapter --suite m6_a1 --mode contest --allow-paid-calls `
  --budget-cny 5.0 --budget-ledger reports/evaluation/s5/budget-ledger-baseline.json `
  --out-dir reports/evaluation/s5/baseline/m6_a1
# 聚合报告
.venv\Scripts\python.exe -m evaluation_adapter.s5_report --runs-root reports/evaluation/s5/baseline `
  --out reports/evaluation/s5/baseline-summary --label baseline `
  --budget-ledger reports/evaluation/s5/budget-ledger-baseline.json `
  --balance reports/evaluation/s5/balance-observations.json
```
