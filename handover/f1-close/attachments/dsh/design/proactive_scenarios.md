# 主动场景业务协同设计（Scenario Event → Task → Confirm → Execute）

> F1 只设计；不实现、不改共享契约/产品代码。所有主动行为必须复用统一 Runtime/Executor/
# 安全入口；业务模块不得直接改车辆状态，事件引擎不得无限调用 LLM。

## 1. 统一链路

```
数据源/模拟器
  → ScenarioEvent（类型/来源/时间/版本/载荷/dedupe_key）
  → 本地条件评估（ScenarioRule，有界白名单）
  → 必要确定性计算（能源/路线/时间/候选）
  → ScenarioProposal / TaskRecord（建议/预案，不写状态）
  → 用户确认（或已授权规则）
  → ActionPolicy/确认绑定（会话、动作参数、状态版本、有效期）
  → 统一 Executor 工具（同一锁/事务/安全/账本）
  → 状态/任务/UI/审计更新
```

关键不变量：
- 未确认/未授权不得写车辆状态（尤其充电、导航、车控）。
- 事件/规则只能调用**白名单 action**，不得执行任意代码/任意工具。
- 事件触发的本地规则默认不轮询真实 API；需要时由受控任务/用户触发。
- 每个事件有 `dedupe_key`、`cooldown`、`priority`；重复事件不得重复执行。
- 同一 session 的车辆状态/任务/锁唯一；事件与用户请求共享执行入口。
- 任何“建议”与“已执行”分开；失败如实告知。

## 2. 事件类型（决赛建议）

| 类型 | 数据源 | 触发条件（示例） | 必要计算 | 候选处理 | 安全边界 |
| --- | --- | --- | --- | --- | --- |
| `low_soc` | 模拟车辆/当前 SOC | SOC ≤ 用户阈值（如15%）且驻车/行驶状态允许 | 剩余续航/可达范围/安全余量 | 提醒+补能候选；确认后导航/充电 | 不自动充电/不改SOC；行车低干扰 |
| `route_energy_shortfall` | 当前行程/energy estimate | 当前/计划路线 arrival SOC < reserve | 缺口 kWh、可达站、绕行/时间 | 建议补能候选/改路线/降速；确认 | 不自动改路线/不宣称可充 |
| `charging_station_unavailable` | 站点状态/用户反馈/模拟事件 | 计划补能站不可用/状态未知 | 替代站/剩余电量/时间 | 替代候选/取消补能/请求确认 | 未知不等于不可用；不补造 |
| `weather_change` | 天气 provider/模拟 | 预警/雨雪雾/温度突变；与当前行程相关 | 对能耗/路线/车窗/安全的影响 | 建议关窗/除湿/调整出发；确认 | 不自动车控；未知条件不硬执行 |
| `trip_delay` | 路线/时间计算/事件 | 预计到达 > 用户截止/下一任务时间 | 新到达时间、可压缩停留/改路线 | 建议改时/缩短停靠/取消可选点 | 不自动取消用户必到点 |
| `new_stop` | 用户请求/UI | 用户新增/修改停靠点 | 重新路线/时间/能源/顺序 | 新 JourneyPlan/候选 | 用户目标变更优先；确认后执行 |
| `map_failure` | AMap adapter/错误 | 无路线/超时/协议错误 | 影响范围/重试次数/替代展示 | 重试/降级/保留原计划 | 不伪造路线；降级明确标注 |
| `user_goal_change` | 用户输入 | 用户取消/改目的地/改偏好 | 任务迁移/作废旧版本 | 取消/替换任务；确认 | 幂等/旧任务不可继续执行 |
| `low_tire_pressure`（P2） | 模拟故障 | 预设故障码/胎压阈值 | 手册检索/安全建议 | 建议检查/手册 | 不声称真实诊断 |

## 3. 规则/任务契约（建议字段，不修改共享契约）

```
ScenarioEvent:
  id, type, session_id, source, observed_at, revision,
  payload, dedupe_key, priority

ScenarioRule:
  id, owner, enabled, trigger (typed condition), action (whitelist),
  cooldown_s, requires_confirmation, valid_from/to,
  max_runs, state_version

TaskRecord:
  id, type, state (draft|pending|active|triggered|running|completed|failed|paused|cancelled|expired),
  session_id, owner, created_at, updated_at, version,
  trigger, action, confirmation_ref, dedupe_key, last_error,
  proposed_plan, executed_operations[], idempotency_key

ScenarioProposal:
  rule_id, event_id, priority, message, requires_confirmation,
  candidate_actions[], evidence, expires_at

ActionPolicy:
  risk, required_permission, allowed_states, preconditions,
  requires_confirmation, max_attempts, reversible, owner

ActionConfirmation:
  id, session_id, action_hash, parameters_hash, state_revision,
  speaker, issued_at, expires_at, used
```

- `state_version`/`revision` 防止对过期状态执行；确认绑定**具体动作参数**，不是“确认一切”。
- 任务状态迁移需白名单/幂等；崩溃恢复不能重复执行（需要本地持久化策略，见契约反馈）。
- 事件/规则持久化：F1 契约需决定内存 vs 轻量本地存储（DECISIONS 要求轻量本地方案；
  不能重复写入；改变存储决策先提选项）。

## 4. 状态机建议

```
draft --preview/validate--> pending --user_confirm--> authorized --execute--> running
  |                             |                         |                    |
  |                             +--reject/cancel---------> cancelled           +--success--> completed
  |                                                                           +--failure--> failed
  +--expire------------------------------------------------------------------ expired
active/triggered --pause--> paused --resume--> active
```

- `triggered` 只表示规则条件满足，不能自动等于 `running`；`pending` 仍需确认。
- 取消/过期/目标变更后，旧 proposal/confirmation 不可执行。
- 重复事件用 `dedupe_key` + `idempotency_key`；同一 action 已执行则返回已有结果，不重复写。

## 5. 事件评估算法（本地、有界）

```
candidate_rules = enabled rules for event.type
for rule in candidate_rules:
    if not session/owner/validity:
        skip
    if cooldown/dedupe/max_runs:
        skip
    evaluate typed condition (no arbitrary code, no LLM)
    compute required deterministic facts (energy/route/time)
    if condition false or unknown:
        skip (unknown must not be treated as true)
    create proposal with priority; never write vehicle
sort proposals by priority, then stable id
return proposals (bounded, e.g. <=5 per event cycle)
```

- 条件必须 typed/bounded；否定/未知要显式；不能只用关键词。
- 事件引擎不直接在提示中调用 LLM；若需要自然语言解释，使用模板 + 可选一次性授权调用，
  但须有频率/预算/超时限制（COST-06）。
- 低 SOC 阈值、冷却时间、优先级、行驶/驻车抑制策略需 owner 确认并冻结。

## 6. 主动安全与低干扰

- **行车**：主动建议只做简短提示/队列，不做多步确认；禁止复杂配置。
- **驻车**：可展开完整任务配置/候选。
- 夜间/高频事件抑制/家长/主副驾权限；用户拒绝后一段时间不重复。
- 不得自动导航/自动充电/自动改车控；所有写操作有确认（或明确规则授权）。
- 失败/未知：如实提示“无法确认”，不能执行依赖动作。
- 审计：event id/rule id/source/observed_at/proposal/confirmation/action/result 全链记录。

## 7. 场景示例（不是写死评测句）

- 低 SOC + 长途：`route_energy_shortfall` → 计算缺口/候选 → proposal “建议在X补能/需确认”
  → 确认后添加充电停靠 → 重新规划 → 若站状态未知，提示需现场确认，不宣称已可充。
- 天气变化：`weather_change` → 雨天/雾 → 建议关窗/除湿/调整出发；未知时效不执行。
- 行程延误：预计到达超过电影开场/晚餐预订（Mock 建议）→ 给缩短停留/换路线/取消可选点选项。
- 新增停靠：用户加“充电+吃饭+停车” → 新 JourneyPlan，检查能源/时间/顺序/未知状态。
- 地图故障：不伪造路线，保留已有计划/建议重试/展示降级。

## 8. 测试设计

### 8.1 触发/误触发（W15 新指标）

- 低 SOC 阈值边界（15%、14.9%、15.1%）、容量未知、SOC 未知 → 未知不得触发执行；
- 路线不足/恰好安全余量/无站；站点不可用/状态 unknown；
- 天气变化/无观测时间/无关城市；延误/时间窗；新增停靠/取消；地图失败；
- 多事件同时：优先顺序、去重、cooldown、同 session 锁；重复注入不重复执行；
- 用户拒绝/取消/过期/恢复；旧确认不可用于新状态版本；
- 行车/驻车低干扰检查。

### 8.2 目标指标（内部建议，非官方）

- 主动触发集（30条）正确触发/建议率 ≥95%；
- 误触发集（30条无关/不应触发）误触发率 ≤5%；
- 规则合法/拒绝率、任务关键状态正确率、确认后执行率、重复执行率0；
- 权限越权0；未知状态不得宣称成功；未确认写状态0；
- 上述阈值需 owner 确认，不能当作官方分。

## 9. 与 W10/W11/W13 的接口/依赖

- Codex 拥有事件/任务/规则/Runtime 契约与实现（TEAM F1）；DSH 负责业务事件检测/能源计算/
  测试用例；ZCode 负责任务中心/提醒 UI（W14）。
- DSH 不直接改 contracts.py；在 `contract/feedback.md` 提供字段。
- 事件检测的业务事实（SOC/路线/站点/天气）由 DSH 服务/算法提供，事件引擎只消费类型化事实。
- 与用户请求共用唯一执行/确认，不能绕开 Codex 的 executor/policy。
