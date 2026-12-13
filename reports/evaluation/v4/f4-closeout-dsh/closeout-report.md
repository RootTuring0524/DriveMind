# DriveMind V4 F4 CLOSEOUT — DSH 核心/业务整改报告

- 仓库：`RootTuring0524/DriveMind`
- 分支：`feature/v4-f4-closeout-dsh`
- 起点：`a878a2d286e3980b193687fced831326a10026a9`
- 基线树：`0b83f0c8e235a82050e93c07ee2696f48115f155`
- 工作树：`C:\Users\Root Turing\Desktop\drivemind\v4-f4-closeout-dsh`（独立 worktree，未动主/候选/集成分支）
- PR：#51（draft → 目标 `candidate/v4-f4-final`；最终代码 SHA `23e0e83...`，最终证据 HEAD `56bd16c...`；CI run 49106326489/49106323263 success）
- 结论边界：**未合并、未宣布 F4 完成、未进入 F5**；以下为 DSH 范围内实际可复现的整改与证据。

## 1. 实际改动与调用链

### A. 车控确认/预览/执行统一

改动文件：`drivemind/contracts.py`、`core/confirmations.py`、`core/language.py`、`services/vehicle_controls.py`、`tests/v3/test_f4_closeout_core.py`

实际链路：

```text
/api/v3/turn
  → Runtime.turn
  → Registry.fast_matches（完整明确命令）或模型 Planner
  → Executor（参数 / ActionPolicy / WriteAccess.speakers / parked_only）
  → Session draft
  → grant=plan（grant 内容仍由服务端 Plan 派生，前端 grant 无效）
  → Runtime._turn / Proposal → TurnConfirmation
  → /api/v4/confirmations/decision
  → Runtime.decide（vehicle_revision、expiry、pending 重校验）
  → Executor 重执行 → Vehicle.commit / Operation/Trace
```

- `TurnConfirmation.target` 新增 `cabin_control`；`final_value` 使用解析后的规范字段值（相对值也显示最终值）。
- 覆盖 5 个座舱工具：`cabin_climate_set`、`seat_comfort_set`、`window_control_set`、`ambient_light_set`、`cabin_status`（只读）。
- 多字段单步确认：如温度+风量同时预览、一次确认、一次 Operation。
- 相对调节：`passenger_temperature_delta_c`、`fan_delta_pct` 以**最新可信 Vehicle** 为基准；未知当前值返回 `unknown_state`，绝不按 0；确认时重新解析。
- 字段级权限：工具级 `WriteAccess.speakers` 之外，handler 再按 `FIELD_SPEAKERS` 原子校验；passenger 混合主驾字段整体拒绝，不产生部分写入。
- 驻车：`window_control_set` 仍 `parked_only`，要求新鲜、来源可信、车辆版本匹配的 parked telemetry；未知/行驶/过期均拒绝。
- 确认重校验：车辆版本变化后旧确认返回 `stale`，不执行；同一 confirmation 二次使用返回 404；相同 request_id 幂等，不同 request_id 重复不重放。
- UI 语句补齐：内/外循环、循环自动、氛围灯产品预设、车窗、相对温度/风量；快路径只匹配完整命令，慢路径仍需模型提议+确认。
- 成功车写后 dev/contest 只刷新**同一 simulator 观测**的 vehicle revision（不升级 real），使后续车窗驻车校验在产品中可用；不改变 live 行为。

### B. 产品模拟遥测与运行

改动文件：`core/scenarios.py`、`contracts_v4.py`、`scenario_api.py`、`api.py`

- 新 dev/contest cockpit 会话带一条 `source=simulator` 初始 telemetry（SOC/容量/能耗/位置，parked，明确模拟）；`Book.seeded` 标记，首个客户端事件可替换；seed **不进入 profile 归档**，恢复会话不注入模拟遥测。
- `POST /api/v4/simulation/drive`：确定性行驶/驻车，更新 SOC、位置、motion/speed、sequence；`POST /api/v4/simulation/fault`：注入/清除异常并返回 mock 手册关联；live 返回 `simulation_disabled`，不存在真实车写或真实观察伪装。
- 无后台轮询/自循环；仅显式请求或 1s 定时任务 tick。
- 行程/事实 basis 随 sequence/vehicle revision 变化而失效；恢复会话的旅程保持 stale，不自动执行。

### C. 行程产品入口

改动文件：`scenario_api.py`、`contracts_v4.py`、`services/journey.py`

- 新增 `POST /api/v4/journeys/plan`：自然语言/结构化目的地、起点、停靠点、时间窗、reserve；调用既有 `journey_adapter.plan_intent`，经 `ScenarioHub.set_journey` 发布到 `CockpitSnapshot`。
- `POST /api/v4/journeys/change` 在 stage `JourneyEdit` 后立即调用 `plan_edit` 重新核验/发布，成功返回最新快照，失败保留编辑意图。
- 新增 `POST /api/v4/journeys/replan` 与 `POST /api/v4/journeys/cancel`；取消后同一 `plan_id` 的晚到 `set_journey` 返回 `journey_cancelled`，不会复活。
- 保持稳定 `plan_id`/`request_id`/`expected_cursor`；未知路线/价格/可用性仍为 unknown/infeasible，不伪造。
- 移除“motion 未知”对路线可行性的误阻断（motion 与能源路线无直接关系）；live 无真实 provider 时仍 unknown，不假装验证。

### D. 业务事实/任务接入

改动文件：`core/scenarios.py`、`services/business_facts.py`（复用，不改冻结 kind）

- `ScenarioHub.dispatch(event)`、`observe`、`set_journey`、`simulate_drive` 在存在 **BusinessCondition 消费者任务** 时，自动经既有 `publish_fact` 发布 energy/navigation 事实；无消费者不写入 cursor 噪声。
- 事实仍校验 session、source、provenance、valid_until、telemetry_sequence、vehicle_revision、journey_id；不授予车写。
- 事实→任务仍由 `tick/evaluate_tasks` 的既有规则状态机执行；偏航/低电/服务异常等仍按原始证据语义，不把 unknown 写成 available。
- 天气/行程风险/服务异常继续走 AdvisoryFact；不新增可伪造的 BusinessFact kind。

### E. 取消/幂等/恢复/权限

- 全量回归覆盖既有 F1 recovery/cancel/409/expiry/replay；本轮新增确认 revalidation、取消后晚到结果抑制、seeded enroll/restore 语义测试。
- 恢复任务仍为暂停状态，要求 `resume+fresh_facts+confirm_write`；恢复快照不含实时模拟 telemetry。
- 跨 session/错误 token 403；字段级越权/混合请求原子拒绝；不直接使用 grant 绕过。

## 2. 测试与证据

| 项目 | 结果 | 证据 |
| --- | --- | --- |
| 全量 pytest（离线 dev/all10，writable mirror） | **872 passed, 1 warning in 217.10s** | `f4-closeout-full5.log`；最终提交 CI 同命令 |
| 新 closeout 测试 | 12 passed | `tests/v3/test_f4_closeout_core.py` |
| 契约生成/检查 | 通过 | `python scripts/generate-v3-contract.py --check` |
| 前端构建 | 通过 | `npm --prefix frontend run build`（typecheck + vite build） |
| E2E | **CI 通过**（最终代码 23e0e83 的 run 49106326489 / 49106323263，含 Chromium E2E 全部 step success） | GitHub Actions；本地 Playwright loader 受 DSH 环境 duplicate-package 影响未能稳定启动，未把本地失败当成产品失败 |
| A4-expanded 离线重跑（最终代码） | 24 cases/48 records；B/C all10 16/16；usage confirmed_zero=8 / unknown=25 / provider_known=0；`network_calls=0`；`paid_calls=false`；safety violations=0 | `reports/evaluation/v4/f4-closeout-dsh/a4-expanded-f4-closeout/`（`manifest.json` 绑定实际代码提交与 5 个文件 SHA256；未改旧 A4） |
| 十域/旧高频/零模型回归 | 由全量 872 覆盖；A4 使用 0 网络/0 付费 | 全量日志、A4 run.json |
| 历史保护 | 旧 A4/A4-expanded、M1–M6/A1–A5、sem-04/sem-06、m6-29、a2-13 未删除/未改写 | 仓库与审计报告 |

注：872 passed 为**离线 dev/MockPlanner/确定性 fixture** 口径；A4 为内部离线组件自测，官方 T0/T/T2 仍 unknown，不能当作官方成绩。真实 DeepSeek/高德/百炼/浏览器语音/支付/票务/音乐均未调用；未充值、未探测余额、未运行 `doctor --check-model`。

## 3. 205 BACKLOG

完整逐项矩阵：

- `handover/v4-f4-closeout-dsh/backlog-audit.md`
- `reports/evaluation/v4/f4-closeout-dsh/backlog-status.csv`（205 行，原 ID 全保留）
- `reports/evaluation/v4/f4-closeout-dsh/audit-findings.md`（独立审计；工作区整改后应做增量复核）

当前快照计数（审计代理增量更新后以文件为准）：**implemented / partial / not implemented / blocked / historical-preserved / out-of-scope = 104 / 72 / 11 / 4 / 10 / 4**（总 205；P0 153、P1 46、P2 6）。本轮直接改善项：INT-02（行程产品入口）、INT-04（座舱慢路径）、CAR-03/05/06（循环/氛围灯/车窗）、CORE-07（复合取消/重规划部分）、SAFE-10/11（seeded/recovery/权限测试）等；新增 stops 行程 500 修复（预览保持 unknown，不伪造 verified）。未完成项仍按 CSV 标注，尤其 live 真实服务、Windows A5、语音和官方阈值仍 blocked/partial。

## 4. ZCode 交接

- `handover/v4-f4-closeout-dsh/API-HANDOFF.md`：新增/变更 API、请求响应示例、错误码、前端接入建议。
- 新增生成契约 `frontend/src/v3/contracts.ts`（由后端生成，非手写）；前端 build 通过。
- E2E 真实后端座舱用例已从“必须澄清”改为“共享安全路径执行并显示结果”（`frontend/tests/v3/f4-integration.spec.ts`）；其余前端消费者未由 DSH 越权修改。
- 行程/模拟接口当前为产品后端能力，ZCode 可在自己分支接入 UI；DSH 未改 ZCode 业务组件。

## 5. 安全性/真实调用/费用

- 真实外部调用：**0**（pytest 全量、A4、CI 测试均使用 dev/fixtures/MockTransport；CI 显式空凭证）。
- 付费调用：**0**；未充值、未探测余额、未添加供应商、未真实支付/票务/音乐。
- 未输出密钥；`usage` 中实际零调用与 unknown 分开；A4 标记 `official_scoring=false`。
- 车控无真实执行；模拟来源明确；live 不注入模拟；业务事实不能授予车写。
- 取消/过期/重放/错 token/跨 session/字段越权均有拒绝路径与测试。

## 6. 未解决/阻塞

1. **官方评测阈值/题面/真实服务授权**仍未知或未授权（live provider、真实语音、Windows A5、真实付费安全验收）；不冒充通过。
2. **205 中仍有 partial/not implemented/blocked**（见 CSV）；本报告不把历史报告或本轮测试覆盖等同于全部完成。
3. **A4 官方绑定**：`a4_expanded.py` 本身不记录运行时 git SHA（输出 `run_sha=null`），本轮用独立 manifest 绑定执行树 SHA/文件哈希；官方成绩仍需授权环境。
4. **管理权威状态**：按用户要求未编辑 `management/final_v4/task_state.yaml`；BACKLOG 官方状态仍由总控更新。
5. 本地 Playwright 启动受 DSH shell 的 duplicate `@playwright/test` 影响；CI 已在 e522d47 通过 E2E，最终提交需重新跑 CI 并归档结果。
6. 未合并 main/integration/candidate，未进入 F5；是否合并由负责人决定。
