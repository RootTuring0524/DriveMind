# CI / E2E 证据（F4 CLOSEOUT DSH）

本文件记录本轮 DSH 分支实际 GitHub Actions 结果；不把本地无法启动的 Playwright 断言为通过。

## 已归档运行（代码提交 e522d47）

| 项 | 值 |
| --- | --- |
| 仓库 | `RootTuring0524/DriveMind` |
| 分支 | `feature/v4-f4-closeout-dsh` |
| 代码提交 | `e522d47dfec0e4bac553efedc4238bf194662efb` |
| PR | #51，目标 `candidate/v4-f4-final`（Draft） |
| 工作流 | DriveMind V3 CI |
| run 1 | [#49104744477](https://github.com/RootTuring0524/DriveMind/actions/runs/49104744477)，**success** |
| run 2 | [#49104692013](https://github.com/RootTuring0524/DriveMind/actions/runs/49104692013)，**success** |
| pytest | success |
| `scripts/generate-v3-contract.py --check` | success |
| `npm --prefix frontend run build` | success |
| `npm --prefix frontend run test:e2e`（Chromium） | success |
| 归档证据/交付脚本离线检查 | success |

本地 `npx playwright test` 受 DSH shell 中 `@playwright/test` duplicate-package loader 报错影响（trivial test 也复现），因此本地不宣称 E2E 通过；GitHub Actions 在干净环境实际通过。该边界写入最终报告。

## 最终提交

最终整改提交会重新触发同一工作流；最终回复中更新实际 SHA/run id/conclusion，不沿用 e522d47 的结果冒充最终 SHA。
