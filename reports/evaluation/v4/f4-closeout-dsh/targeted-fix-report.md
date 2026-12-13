# F4 CLOSEOUT — 最后两项针对性修复报告

- 分支：`feature/v4-f4-closeout-dsh`
- PR：#51（target `candidate/v4-f4-final`，未合并）
- 修复起点：`08e38502727556a34e5ef70e33c93dd316605fb8`
- 本轮代码提交：`fbf4e6469d55791ef6a149b322da4c87a4441437`
- 最新 HEAD：本轮最终报告/证据提交（见 PR head / 最终回复）

## 1. 修复行程取消与异步规划竞态

问题：`journey_adapter.plan_intent` 原在异步路线获取完成后才读取 `session.journey_epoch`，旧规划可能在取消后获得新 epoch。

修复：

- 在 `plan_intent` 进入异步 place/route 获取**之前**捕获 lifecycle epoch。
- `plan_edit` 在开始 stage/异步规划前捕获 epoch，并显式传给 `plan_intent`。
- 自然语言入口 `ScenarioHub.journey_turn` 在调用 `plan_intent` 前捕获 epoch。
- 最终 `ScenarioHub.set_journey` 在 session 锁内原子校验 `JourneyPlan.lifecycle_epoch` 与当前 session epoch；取消会递增 epoch，旧 plan 永远 `journey_cancelled`。
- 覆盖 plan / change / replan / 自然语言四入口。

新增可控异步阻塞→取消→释放测试（`BlockingRouteSource`）：

- `test_cancel_during_plan_route_reports_conflict_and_no_plan`
- `test_cancel_during_change_route_returns_conflict_and_no_plan`
- `test_cancel_during_replan_route_returns_conflict_and_no_plan`
- `test_cancel_during_async_plan_does_not_publish_pre_cancel_plan`
- `test_cancel_during_async_change_and_natural_entry_keeps_cancel_authoritative`

均断言：取消后旧结果不发布，session.journey 为空，响应明确 conflict/cancelled/stale。

## 2. 修复修改/重算失败响应语义

- 新增 `JourneyFailure` 公共错误体：
  - `status`: `failed|conflict|stale|cancelled|needs_clarification|unknown|infeasible`
  - `explanation`、`plan_id`、`journey`（如可用）、`candidates`。
- `/api/v4/journeys/change`、`/replan`：
  - 成功：HTTP 200 + `CockpitSnapshot`（保持旧成功响应兼容）。
  - 失败：HTTP **409**（conflict/stale/cancelled/failed）或 **422**（needs_clarification/unknown/infeasible），body `{"detail": JourneyFailure}`；不再返回静默 200 快照。
  - 失败时原行程保留（取消除外），不发布替代计划。
  - `plan_edit` 仅在状态 `planned` 时发布；infeasible/unknown 不替换旧计划。
- `/journeys/plan` 保持 200 + `JourneyPlanOutcome.status` 显式状态。
- 生成 `frontend/src/v3/contracts.ts` 包含 `JourneyFailure` schema。
- ZCode 交接：`handover/v4-f4-closeout-dsh/API-HANDOFF.md` §8.7（必须处理 409/422，展示 explanation，不得自动重试或误判成功）。

## 3. 验证

| 项 | 结果 |
|---|---|
| 全量 pytest（dev/all10，writable mirror） | **884 passed, 1 warning in 256.07s** |
| closeout 测试 | **24 passed** |
| 契约生成/检查 | 通过 |
| TypeScript/Vite build | 通过 |
| 定向竞态/失败语义 | 通过 |
| Chromium E2E / 全量 CI | **success**（run 49114512137 / 49114508000，代码 fbf4e64；pytest、contract check、frontend build、Chromium E2E、离线证据检查全部 success） |

- 全量日志：[pytest-race-fix.txt](./pytest-race-fix.txt)
- 未新增 205 审计/非必要功能；未修改正式分支；未合并 PR。
- 天气主动通知等非核心缺口保持原状，交总控判断。
