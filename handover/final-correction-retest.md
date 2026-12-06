# DriveMind V3 最终整改真实量化复测交接（DSH）

- 分支：`test/v3-final-correction-retest`
- 最终候选：`b2235cd77df5396e3c71c4e41e2244eda6ee1ebb`
- 前置/最终 CI：47648616642 / 47648688529 均成功
- 复测模式：contest + 真实 `deepseek-flash` + thinking disabled + 自造 Mock 业务
- 结论：**内部真实自测，不是官方评分**；官方 T0/T/T2、题库、窗口未知，不称满分

## 1. 预算与余额

| 项 | 实际值 |
| --- | --- |
| DSH 本轮硬上限 | **0.34 CNY** |
| 预算账本估算 | **0.31224078 CNY** |
| 请求 / 调用 | **93 / 93** |
| unknown usage | **0** |
| input / output tokens | **124,525 / 4,031** |
| cache hit / miss | **98,301 / 26,224** |
| 复测前余额（只读） | **21.72 CNY** |
| 复测后余额（只读） | **21.38 CNY** |
| 是否充值 | **否** |

- 全部付费调用显式 `--allow-paid-calls --budget-cny 0.34 --budget-ledger ... --max-requests ...`，
  逐套件串行、同一预算账本、新证据目录；未覆盖旧数据。
- 共享本轮新增费用上限 0.4 CNY，DSH 估算使用 **0.31224078**，剩余约 **0.08776 CNY**；
  ZCode 必要真实服务验收需等待总控确认后在剩余预算内进行。
- 估算与余额两位小数变化 0.34 存在四舍五入/计费时点差异；实际账单以供应商控制台为准，
  `spent_cny` 不是发票。

## 2. 真实执行结果

| 套件 | cases | passed | 实际关键值 | 证据 |
| --- | ---: | ---: | --- | --- |
| m6_a1 | 40 | **39** | 30 轮；第10/15/29/30 input=**1647/1962/1289/0**；后25轮最大 **2219**；provider usage 20、unknown 0；memory **10/10**；失败 `m6-29` | `retest-20261206/m6_a1/` |
| a2 | 50 | **50** | 有序工具 **50/50**；整任务 **50/50**；跳过 0；LLM 45；**a2-13 通过**（3 条 850/1600/3200m 升序） | `retest-20261206/a2/` |
| a2_fault | 10 | **10** | 注入确认 **10/10**；如实告知 **10/10**；有独立步骤用例完成 **5/5**；数据集预期 **10/10** | `retest-20261206/a2_fault/` |
| a3 | 22 | **22** | 快路径 **12/12 零真实 LLM**；内部 mean/p50/p95/max=**0.373/0.280/0.861/1.250 ms**；衔接 **10/10** | `retest-20261206/a3-rerun/` |
| a4 | 10 | **10** | 配对 **10/10**；均值 **697.2/697.2**；增幅 **0.00%**；工具/任务正确率 **100%/100%** | `retest-20261206/a4/` |
| semantic | 6 | **4** | 工具/任务 4/6；`sem-04`、`sem-06` 失败保留 | `retest-20261206/semantic-rerun/` |
| a5 | 10 | 未在本轮付费复测 | Codex final-core 已记录本地真实浏览器 **10/10**（8 定位+2 安全拒绝），组件套件 10/10 单列；最终 ZCode 实机待核验 | `handover/final-core.md`、`frontend/tests/v3/final-delivery.spec.ts` |

### 2.1 a2-13 重点复核

真实 A2 中 `a2-13` 已 `ok=true`：`view_items=3`，三条 Mock 加油站距离 **850 / 1600 / 3200m**
升序，reply 含“模拟地标：人民广场（上海）”，不再 `no structured items`。该修复已在合成版本
真实模型路径验证；业务仍是自造 Mock，不冒充真实高德站点。

### 2.2 A1 输入稳定性

- checkpoints 与旧 S5 复测一致：**1647 / 1962 / 1289 / 0**（第10/15/29/30轮），
  后25轮最大 **2219**，provider usage 轮次20、unknown0；
- 内部 14–16 / 28–30 窗口均值 **1803.00 / 946.67**，绝对差 **-856.33**，比例 **-47.49%**；
- 官方 T0/T/T2 与15/30统计窗口未知，**不把 -47.49% 说成官方阈值达标**；只报真实绝对差。
- 第29轮完整会话 input=1289，2 tools/schema 1021 chars；第30轮为真实快路径 0 调用。

### 2.3 保留失败（未删除、未改预期）

- `m6_a1/m6-29`：预期 `music_playback`，实际 `music_search → music_playback`，`ok=false`；保留。
- `semantic/sem-04`：旧冻结期望要求 `volume_set`，最终产品按 D-014 安全策略澄清；保留并单列差异。
- `semantic/sem-06`：实际工具顺序 `weather_lookup → temperature_set` 正确，冻结期望形状导致失败；保留。
- 操作侧停止：`a3/`、`semantic/` 首次因 `--max-requests 60/80` 小于累计请求数触发
  `request_limit_reached`，**0 次模型调用**；原目录保留，正式结果来自 `a3-rerun/`、`semantic-rerun/`。
  这不是产品失败，操作错误如实记录。

## 3. M1–M5 / A5

- **M1–M5 基础功能**：Codex final-core 的 Chromium 回归（589 Python/34 Chromium，含真实浏览器+
  FastAPI+contest Mock 的 A5 10/10）覆盖同页/卡片/状态/语音/U I；旧 S5 浏览器证据保留。
- **M5 真实云语音**：本轮没有新增百炼付费调用；S4 负责人亲耳试听云 CosyVoice 证据和 S5 浏览器
  TTS 试听证据保留，不冒充实测。
- **A5**：Codex 本地浏览器 10/10 为摘要/本地证据，不是 ZCode 最终全量实机；最终 A5 由 ZCode
  核验；组件 10/10 单列，不冒充浏览器 E2E。
- **真实高德/百炼**：本轮真实量化是 contest 真实模型 + Mock 业务；没有执行真实高德/百炼调用，
  不把 Mock 业务冒充真实服务。

## 4. 证据与报告

- 汇总：`reports/evaluation/final-correction/retest-20261206/summary/final-report.md`
  - `report.md`/`report.json`（s5_report 自动生成）、`chart-data.json`
  - `token-curve.png`（真实30轮）、`a3-latency.png`、`a4-tokens.png`、`make_retest_charts.py`
- 原始套件：`retest-20261206/{m6_a1,a2,a2_fault,a3-rerun,a4,semantic-rerun}/`
  （cases/metrics/run/ledger/report）
- 预算/余额：`budget-ledger.json`、`balance-20261206T123012Z.json`、
  `balance-20261206T124534Z.json`、`balance-before.txt`、`balance-after.txt`
- 评分矩阵：`evaluation_adapter/ACCEPTANCE_MATRIX.md`（已更新为本轮最终实际数据/失败/未测）

## 5. 通过 / 失败 / 未测

- **通过（内部）**：A2 50/50、A2 故障 10/10（分列）、A3 22/22（12 快路径+10 衔接）、
  A4 10/10、M6 记忆 10/10、a2-13、M3 衔接、M4/M5 Codex 本地浏览器回归。
- **失败保留**：m6-29、sem-04、sem-06。
- **未测/不能判定**：官方 T0/T/T2/题库/窗口；A1 官方阈值；A3 浏览器端到端；A5 最终 ZCode；
  真实高德/百炼本轮未调用；Windows 最终实机/视频/ZIP 由 ZCode/负责人完成。

## 6. PR / CI

- 本分支基于 `b2235cd`；报告证据与矩阵已提交 PR：
  [#42](https://github.com/RootTuring0524/DriveMind/pull/42)，目标 `integration/v3-final-correction`；
  `state=open`、`mergeable_state=clean`，**未合并**
- 提交 SHA：`4942bf7309a866eae572ab290ce4d8b8217713af`
- 真实复测 PR CI：成功
  [47651578170](https://github.com/RootTuring0524/DriveMind/actions/runs/47651578170) /
  [47651541650](https://github.com/RootTuring0524/DriveMind/actions/runs/47651541650)
- 前置候选 CI：47648616642、47648688529 均成功
- 付费测试已经结束：DSH 估算使用 **0.31224078 CNY**，余额 21.38 CNY；共享本轮上限 0.4 CNY，
  剩余约 0.08776 CNY。**允许 ZCode 在总控确认后使用剩余预算开展必要真实服务验收**；
  视频/最终 ZIP/最终 PDF 仍由 ZCode/负责人完成。
- 未改产品/main、未自行合并、未更新 PDF、未充值/换模型/提交比赛。
