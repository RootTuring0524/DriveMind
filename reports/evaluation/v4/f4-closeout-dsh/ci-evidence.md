# CI / E2E 证据（F4 CLOSEOUT DSH）

本文件记录本轮 DSH 分支实际 GitHub Actions 结果；不把本地无法启动的 Playwright 断言为通过。

## Round 2 最终运行（代码提交 0bf944d）

| 项 | 值 |
| --- | --- |
| 仓库 | `RootTuring0524/DriveMind` |
| 分支 | `feature/v4-f4-closeout-dsh` |
| 代码提交 | `0bf944d59b8054c40299e59c6e55a56d6e30be68` |
| PR | #51，目标 `candidate/v4-f4-final`（最终证据 HEAD 见最终回复） |
| 工作流 | DriveMind V3 CI |
| run 1 | [#49110539120](https://github.com/RootTuring0524/DriveMind/actions/runs/49110539120)，**success** |
| run 2 | [#49110533884](https://github.com/RootTuring0524/DriveMind/actions/runs/49110533884)，**success** |
| pytest | success |
| `scripts/generate-v3-contract.py --check` | success |
| `npm --prefix frontend run build` | success |
| `npm --prefix frontend run test:e2e`（Chromium） | success |
| 归档证据/交付脚本离线检查 | success |

本地 `npx playwright test` 受 DSH shell 中 `@playwright/test` duplicate-package loader 报错影响（trivial test 也复现），因此本地不宣称 E2E 通过；GitHub Actions 在干净环境实际通过。该边界写入最终报告。

## 最终提交

Round 2 代码提交 0bf944d 的两次 CI run（49110539120 / 49110533884）均 success；所有 job step（pytest、contract check、frontend build、Chromium E2E、离线证据检查）均 completed success。本文件不把本地 Playwright 环境故障当产品失败。
