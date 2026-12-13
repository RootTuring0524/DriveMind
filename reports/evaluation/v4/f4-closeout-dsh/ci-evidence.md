# CI / E2E 证据（F4 CLOSEOUT DSH）

本文件记录本轮 DSH 分支实际 GitHub Actions 结果；不把本地无法启动的 Playwright 断言为通过。

## 已归档运行（最终代码提交 23e0e83）

| 项 | 值 |
| --- | --- |
| 仓库 | `RootTuring0524/DriveMind` |
| 分支 | `feature/v4-f4-closeout-dsh` |
| 代码提交 | `23e0e83e12e001d99a284a1955806395ea35c843` |
| PR | #51，目标 `candidate/v4-f4-final`（最终证据 HEAD `56bd16c7ae1cdfa054a99736bc6785f157cc824b`） |
| 工作流 | DriveMind V3 CI |
| run 1 | [#49106326489](https://github.com/RootTuring0524/DriveMind/actions/runs/49106326489)，**success** |
| run 2 | [#49106323263](https://github.com/RootTuring0524/DriveMind/actions/runs/49106323263)，**success** |
| pytest | success |
| `scripts/generate-v3-contract.py --check` | success |
| `npm --prefix frontend run build` | success |
| `npm --prefix frontend run test:e2e`（Chromium） | success |
| 归档证据/交付脚本离线检查 | success |

本地 `npx playwright test` 受 DSH shell 中 `@playwright/test` duplicate-package loader 报错影响（trivial test 也复现），因此本地不宣称 E2E 通过；GitHub Actions 在干净环境实际通过。该边界写入最终报告。

## 最终提交

最终代码提交 23e0e83 的两次 CI run（49106326489 / 49106323263）均 success；所有 job step（pytest、contract check、frontend build、Chromium E2E、离线证据检查）均 completed success。本文件不把本地 Playwright 环境故障当产品失败。
