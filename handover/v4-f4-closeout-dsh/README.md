# F4 CLOSEOUT DSH — 交接索引

- 分支：`feature/v4-f4-closeout-dsh`
- 起点：`a878a2d286e3980b193687fced831326a10026a9`（tree `0b83f0c8e235a82050e93c07ee2696f48115f155`）
- Round 2 最终代码提交：`0bf944d59b8054c40299e59c6e55a56d6e30be68`；最终证据 HEAD 见 PR #51/最终回复
- PR：#51（Draft）→ `candidate/v4-f4-final`
- Round 2 CI：run `49110539120` / `49110533884`，0bf944d 上 **success**（pytest、contract check、frontend build、Chromium E2E、离线证据检查）

## 本目录

| 文件 | 内容 |
| --- | --- |
| `API-HANDOFF.md` | 给 ZCode 的新增/变更 API、类型、错误码、接入建议 |
| `backlog-audit.md` | 205 项逐项审计矩阵（原 ID 全保留；独立审计） |
| `reports/evaluation/v4/f4-closeout-dsh/closeout-report.md` | 上一轮整改/测试/安全/费用/未解决报告 |\n| `reports/evaluation/v4/f4-closeout-dsh/final-round2-report.md` | **Round 2 最终整改报告（当前交付）** |
| `reports/evaluation/v4/f4-closeout-dsh/backlog-status.csv` | 205 行机器可读状态 |
| `reports/evaluation/v4/f4-closeout-dsh/audit-findings.md` | 审计 Top 缺口（含本轮修复后的增量记录） |
| `reports/evaluation/v4/f4-closeout-dsh/a4-expanded-f4-closeout/` | A4-expanded 实际离线重跑 + manifest |
| `reports/evaluation/v4/f4-closeout-dsh/ci-evidence.md` | CI/E2E 证据 |

## 范围/边界

- 只修改 DSH 负责的 core/services/API/生成契约/DSH 测试/证据；未改 `main`、`integration/v4-final`、`candidate/v4-f4-final`，未合并、未 force push、未改 `management/final_v4/task_state.yaml`。
- 真实模型/高德/百炼/支付/票务/语音全部未调用，费用 0；模拟数据明确标注。
- 官方阈值、真实服务、Windows A5、语音等仍按未授权/未验证处理，详见 closeout-report。
