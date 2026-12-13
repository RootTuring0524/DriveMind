# F4 CLOSEOUT FINAL — DSH 后端联合整改报告（Round 2）

- 仓库：`RootTuring0524/DriveMind`
- 分支：`feature/v4-f4-closeout-dsh`
- PR：#51（target `candidate/v4-f4-final`，未合并）
- 共同基线：`a878a2d286e3980b193687fced831326a10026a9`
- 本轮代码 HEAD：`0bf944d59b8054c40299e59c6e55a56d6e30be68`
- 报告/证据提交：本轮最终 docs/evidence commit（见最终回复/PR head）
- 上一轮已审查 HEAD：`7ac367b0839be270a5b1e58ae03aa060501c7600`
- ZCode 已审查 HEAD：`410c544db2eaaf81192c278ba6d29beffd321bbd`

## 1. 审查问题逐项销项

### P0-1 停靠实例 ID 契约 — 已修复

- `JourneyStopIntent` 增加可选 `stop_id`（旧客户端兼容），`place_id` 只表示地点身份。
- `scenario_api.py` 不再使用 `stop_id=stop.place_id`；未传实例 ID 时按实例序号生成稳定 ID。
- 同一地点多次停靠保留独立 `stop_id`、时间窗、停留时间；重复显式 `stop_id` 返回 422 `Duplicate stop instance`。
- `/journeys/change` 未传 stops 时保留旧 `stop_id`；传 stops 时保留合法旧实例 ID。
- 测试：`test_stop_instance_ids_are_independent_of_place_identity`、`test_journey_edit_preserves_stop_instances`。
- 公共契约和 `frontend/src/v3/contracts.ts` 已重新生成。

### P0-2 相对车控安全与接口 — 已修复/已交接

- 继续只复用 `passenger_temperature_delta_c`、`fan_delta_pct`；服务端以最新可信 Vehicle 解析。
- 未知当前值：
  - 快路径 outcome code = `unknown_state`；
  - 慢路径（模型提议）同样返回 failed/`unknown_state`，不生成确认卡、不按 0/24 猜测。
- 座椅/车窗/氛围灯没有相对参数，前端必须显式绝对目标或禁用；不得默认 0/24 后提交绝对命令。
- 字段级权限、混合字段原子拒绝、parked_only、确认绑定/版本重校验保持。
- 交接：`handover/v4-f4-closeout-dsh/API-HANDOFF.md` §8.2。
- 测试：`test_relative_uses_latest_state_and_missing_state_is_unknown`（fast + slow）。

### P0-3 DriveJourney 产品入口 — 已接通

- 正常助手 `POST /api/v3/turn` 可识别综合行程语句（如“规划去云杉公园的行程”），调用现有 `journey_adapter.plan_intent` 并以 `CockpitSnapshot.journey` 发布。
- 普通“导航到……”不触发综合行程，继续普通导航工具；两套入口共享同一规划服务。
- 同一 `X-Request-ID` 幂等；不同内容同 ID 409；每会话journey turn 串行。
- 长停留/多站路线证据不覆盖未来出发时返回 HTTP 200 + `unknown` + `route_evidence_expired_at_departure`，保留路线/停靠预览，不伪造 verified。
- API 入口仍为 `/api/v4/journeys/plan|change|replan|cancel`；修订失败保留原计划并说明原因。
- 测试：`test_normal_assistant_journey_entry_and_navigation_separation`、`test_journey_plan_with_stops_does_not_500_and_stays_honest`、`test_journey_plan_and_edit_api_publish_stable_plan`。

### P0-4 取消有界/并发/模拟边界 — 已修复

- `cancelled_journeys` 改为有界 `deque(maxlen=64)`，但仅靠淘汰会重开旧 plan；新增单调 `Session.journey_epoch` 和可选 `JourneyPlan.lifecycle_epoch`。
- 取消：同 request_id 幂等；不同 request_id 再取消 409；取消后 epoch+1；旧 plan 晚到永远 `journey_cancelled`，即使 tombstone 被淘汰；取消后新 plan 允许。
- `simulate_drive`/`simulate_fault` 每会话串行锁，并发 drive 产生递增 sequence，不会双写同一序列。
- 初始 seed 仅 dev/contest；live 无 seed；首个客户端事件替换 seed 后关闭旧 sequence 重放窗口。
- 车控后的模拟 telemetry revision 刷新只在原观测仍新鲜且 provenance 可用时发生；过期 seed 不会恢复新鲜/parked。
- 异常注入/清除进入 `SimulationOutcome.anomalies`，含 mock manual。
- 测试：`test_journey_cancel_and_replan_api`、`test_simulation_drive_requests_are_serialized`、`test_stale_seed_is_not_revived_by_cabin_write`、`test_seed_replacement_and_ordered_event_guards`。

### P0-5 事实/任务 — 部分闭环

- 新增：普通 `parking_search` 产品结果后发布 `BusinessFact(kind="parking")`；仅模拟快照且有空位证据，provenance 明确 simulated，绝不把 mock 的 live-only unknown 冒充真实。
- 既有 energy/navigation facts、任务状态机、取消/恢复/重新授权、通知已保留。
- 未完成：天气风险/服务不可用/行程影响的 **AdvisoryFact 进入产品快照**仍缺；当前只有服务函数与任务条件，未构建可展示的 advisory feed。未把它写成已通过。
- 测试：`test_parking_search_publishes_parking_fact_on_product_path`。

### 测试文件所有权

- `frontend/tests/v3/f4-integration.spec.ts` 本轮 **未再修改**；ZCode 负责最终统一。PR #51 保留上一轮历史断言，不强制回滚。
- 后端测试/公共 Pydantic/API/生成 TS 由 DSH 继续负责。

## 2. 实际变更文件（相对 7ac367b）

- `drivemind/contracts_v4.py`：`JourneyStopIntent.stop_id`、`JourneyPlan.lifecycle_epoch`（可选，旧客户端兼容）、重复 stop 实例校验。
- `drivemind/core/state.py`：有界取消 deque、epoch、取消/journey turn receipts、journey/simulation 锁。
- `drivemind/core/scenarios.py`：取消幂等/epoch、journey_turn、simulation 串行、stale seed 不刷新、事实发布条件。
- `drivemind/core/confirmations.py`、`core/runtime.py`：相对未知 `unknown_state` 与消息。
- `drivemind/scenario_api.py`：stop 实例 ID 构建。
- `drivemind/services/journey_adapter.py`：综合行程自然语言解析、lifecycle epoch、证据异常兜底。
- `drivemind/services/business_facts.py`：模拟 parking fact 发布。
- `drivemind/api.py`：自然语言行程入口、parking fact 产品发布。
- `frontend/src/v3/contracts.ts`：重新生成。
- `handover/v4-f4-closeout-dsh/API-HANDOFF.md`：§8 增量交接。
- `tests/v3/test_f4_closeout_core.py`：新增/更新停靠、相对、自然语言、取消、模拟、parking 测试。

## 3. 测试与 CI

| 项 | 结果 |
|---|---|
| 全量 pytest（dev/all10，writable mirror） | **878 passed, 1 warning in 255.98s** |
| 新 closeout 测试 | 18 passed |
| 定向 core/services | 63 passed（本轮定向）；审计代理 35 passed 子集 |
| 契约检查 | 通过 |
| TypeScript/Vite build | 通过 |
| Chromium E2E | **CI 通过** |
| A4-expanded 最终代码 | 24 cases/48 records；B/C all10 16/16；usage confirmed_zero=8 / unknown=25 / provider_known=0；network_calls=0；paid_calls=false；safety violations=0 |

- 代码 HEAD `0bf944d` CI：run `49110539120` / `49110533884`，均 **success**；步骤 pytest、契约检查、frontend build、Chromium E2E、离线证据检查全部 success。
- 本地全量日志：[pytest-round2.txt](./pytest-round2.txt)（随最终证据提交）
- A4 证据目录与 manifest：`reports/evaluation/v4/f4-closeout-dsh/a4-expanded-f4-closeout/`（manifest 绑定 `0bf944d` + 5 文件 SHA256）
- 本地 Playwright 仍受 DSH shell duplicate `@playwright/test` 环境问题影响，未把本地失败冒充产品失败；CI 在干净环境通过。
- 历史 M1–M6/A1–A5、旧 A4/A4-expanded、sem-04/sem-06、m6-29、a2-13 未删除/未改写。

## 4. 205 项矩阵

- 原 205 项、原 ID/优先级全部保留：P0 153 / P1 46 / P2 6。
- 当前矩阵计数：**implemented 104 / partial 72 / not implemented 11 / blocked 4 / historical-preserved 10 / out-of-scope 4 = 205**。
- 本轮增量更新 26 行（CORE/PATH/MAP/TRIP/NEW/BIZ/CAR/SAFE/ROB/ENG 等），无状态升降；全部为真实证据/剩余依赖更新。
- 文件：
  - `reports/evaluation/v4/f4-closeout-dsh/backlog-status.csv`
  - `handover/v4-f4-closeout-dsh/backlog-audit.md`（§11 Round 2 addendum）
  - `reports/evaluation/v4/f4-closeout-dsh/audit-findings.md`（Round 2 摘要）
- 未修改 `management/final_v4/task_state.yaml`；正式状态由总控更新。

## 5. 真实调用/费用

- 真实 DeepSeek / 高德 / 百炼 / 浏览器云语音 / 支付 / 票务 / 音乐：**0 次**。
- 付费调用：**0**；未充值、未探测余额、未更换供应商、未运行 `doctor --check-model`。
- 所有测试使用 dev/fixtures/MockTransport；A4 `network_calls=0`、`paid_calls=false`。
- 未输出密钥；模拟来源明确标注；live 不上报模拟车辆数据。

## 6. 尚未完成 P0/真实阻塞

1. **AdvisoryFact 产品展示**：天气风险/服务不可用/行程影响仍缺少进入产品快照或通知的完整 feed；只有服务函数/任务条件。未冒充完成。
2. **长停留/多站路线**：只能 honest unknown/conditional，不是 verified；要 verified 需产品决定证据有效期/临近出发复核策略，属冻结证据语义变更候选。
3. **ZCode 联合验证**：已审查 ZCode 410c 报告并更新接口交接；将 ZCode 410c 前端源码叠加到本分支生成的 `contracts.ts` 上，`vue-tsc --noEmit` 与 `vite build` 均通过（临时只读验证，不改其分支）。未合并两分支、未在合成候选上重跑真实浏览器 E2E（本轮不修改其重叠测试文件）；需总控合成后统一跑 E2E。
4. **205 中 partial/blocked**：真实服务、真实语音、Windows A5、官方评测阈值按未授权/未验证处理。
5. **ENG-03/ENG-08**：管理权威状态/versions 仍待总控。
6. **A4 官方成绩**：仅离线确定性组件证据，`official_scoring=false`。

## 7. 边界声明

未合并 PR #51，未修改 `main`、`integration/v4-final`、`candidate/v4-f4-final`，未宣布 F4 完成，未进入 F5。
