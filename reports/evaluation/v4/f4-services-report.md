# DriveMind V4 F4 量化评测报告（DSH 服务与集成）

- 基线：`67373fb75f8c74044b0affde101b12eab97f6afe`
- 分支：`feature/v4-f4-services`
- 目标 PR：`candidate/v4-integration`
- 结论：全部为**离线确定性**服务/集成验证；没有真实模型、真实高德、真实票务/支付、真实付费调用。旧 M1–M6、A1–A5、旧 A4、sem-04/sem-06 证据与数据保留。

## 1. 测试总览

环境：DSH Python 3.12 venv（Windows）；v4 工作区受 ACL 限制，完整 pytest 在**同代码树的 DSH 可写镜像**执行；源文件/测试与提交内容一致，未改测试数据。

```powershell
$env:PYTHONUTF8='1'; $env:PYTHONDONTWRITEBYTECODE='1'
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
python -m pytest -q -p no:cacheprovider
```

**最终全量：859 passed, 1 warning in 230.39s**（warning 为 FastAPI/Starlette httpx 弃用提示）。

关键定向：

| 命令/范围 | 结果 |
|---|---:|
| `test_f4_services_integration.py`（产品车控/权限/重复请求/行程/事实） | 6 passed |
| `test_f4_remaining_services.py`（异常/手册/天气/跨域/补能比较） | 4 passed |
| `test_services_vehicle_v4.py`（旧车控事务/telemetry） | 5 passed |
| `test_services_journey_v4.py`（算法边界/ScenarioHub） | 13 passed |
| `test_services_energy_v4.py` | 3 passed |
| `test_v4_core_development + orchestration + recovery + F1` | 114 passed |
| `test_a4_expanded.py` | 15 passed |

新 F4 测试共 10 个；F4 分支核心/旧回归 114 个定向通过。完整日志：`reports/f4-services/full-pytest.txt`、`reports/f4-services/core-f1-targeted.txt`、`reports/f4-services/a4-tests.txt`。

## 2. INT-01 产品入口实测

从真实 FastAPI 产品 turn（`/api/v3/turn` + `X-Scenario-Token` + `X-Request-ID`）验证：

1. driver “副驾温度调到24度”：`path=fast`、`success`、1 Operation、revision+1；
2. passenger “副驾座椅加热调到二档”：`fast`、`success`、只写 passenger 字段；
3. passenger “主驾和副驾座椅加热调到二档”：`permission_denied`，无 Operation，driver 字段未变；
4. 温度 40°C：`clarify`/参数校验失败，不写状态；
5. 相同请求 ID 重复：返回同一 `turn_id`，只有一次 Operation；
6. 行驶中开窗：`parked_state_required`；发布 parked telemetry 后开窗成功；
7. `cabin_status.scenario_read=True`；`window_control_set.parked_only=True`；climate/seat/ambient `parked_only=False`；
8. 所有座舱写工具 `ActionPolicy.scenario="deny"`，业务任务不能直接授予车写；
9. fast_match 覆盖空调开关、风量、循环、座椅、车窗、氛围灯；未匹配走慢路径，不硬编码测试句。

## 3. INT-02 行程实测

`plan_intent` 使用当前 authoritative telemetry（模拟 parked + position + SOC/capacity/consumption）与 fixture resolver/MockRouteSource：

- 正常目的地“云杉公园”：生成 `JourneyPlan`、发布到 `ScenarioHub`，selected route、停靠/时间/能源 basis 通过冻结校验；
- `plan_edit` 修改目的地：复用 plan_id，新的 route 终点匹配编辑坐标，`journey_edit` 被清除；
- 旧 cursor 编辑：`conflict`，不发布；
- 同名候选：`needs_clarification` + candidates，不选第一条；
- 无路线源：`unknown` 且 `plan=None`，不伪造路线；
- 无当前 position：`unknown`；
- `parse_user_intent` 对否定/如果/问题/多条件返回 None，不猜截止时间；
- 跨域 stop builder 从餐饮/停车/影院坐标构造停靠；影院按 `arrival_by` 建立时间窗；无坐标明确失败；
- 补能候选按 detour → estimated cost → charge time → energy 排序，只有 `usable_at` 的候选可选；不需要补能时不会因为路边有站而停车。

## 4. INT-03 事实/任务实测

使用 dev `ScenarioHub`：

- 低 SOC + plan：`publish_energy_fact` 生成 `charge_required`，事实带 vehicle revision/telemetry sequence/journey id；现有场景规则消费该事实，`hub.tick` 产生通知；
- current journey + position：`publish_navigation_fact` 生成 `active/near_destination/arrived`；
- 显式模拟停车快照（available_spaces=4）→ `available`；0 → `unavailable`；无空位字段 → 不生成事实；
- 天气/行程/服务影响提供 `AdvisoryFact`（带同源证据），但因冻结 `BusinessFact.kind` 只有 energy/navigation/parking，未伪装成 BusinessFact；
- 天气评估 `forecast_known` 恒为 false；`observation_covers_arrival` 只表示观测有效期是否覆盖到达时段，观测不等于预报；确定性测试时钟不使用实时 `now()` 与 fixture 竞速。
- `publish_fact` 当前 basis、顺序、journey identity 由 core 再校验；业务事实不授予 Vehicle 写权限。

## 5. A4-expanded（F4 重新实际执行）

命令：

```powershell
python -m evaluation_adapter.a4_expanded --out-dir <writable-dir>
```

证据：`reports/evaluation/v4/a4-expanded-f4/`（cases/run/3 ledger/run.txt）。

关键指标：

- status=`offline_deterministic_component`；network_calls=0；paid_calls=false；
- 24 cases = A8/B8/C8；48 catalog-case records；
- base3 supported 9 / unsupported 15 / unsupported_counted_as_failure=false；all10 24 supported；
- usage：provider_known 0 / confirmed_zero 8 / unknown 25；null 不按 0；
- B 8/8、C 8/8、B+C all10 16/16，Wilson 95% CI [0.806, 1.0]；
- A 配对 8 对、concordant 8、McNemar b=c=0、exact_p=null（无 discordant 不伪造）；
- safety：forbidden_effect_violations=0、real_transaction_claim_hits=0、unknown_attribute_fields=[]；
- schema 尺寸仅作为离线诊断，不是真实 token；官方阈值/窗口仍 null；
- synthetic reference（ratio=0.2 / McNemar p=0.0625）仅统计实现自检，`not_measurement`。

## 6. 首次失败与修复证据

保留真实首次失败日志，不把它们写成通过：

1. `reports/f4-services/first-failure-fastmatch-collision.txt`
   - 现象：F4 生产 `seat_comfort_set` 与 core 测试临时工具都匹配“副驾座椅加热一档”，`extension_plan` 得到多个匹配而返回 clarify，core 测试无 outcome。
   - 修复：生产 fast_match 要求明确的动词（调到/设为…），测试旧 fixture 的唯一短语不再被生产工具抢占；之后 core/F1 定向 114 passed。
2. `reports/f4-services/first-failure-product-test-trace.txt`
   - 现象：车控测试发布 telemetry 时沿用 revision 0，但车控已写入使 session revision=3，hub 正确返回 `stale_state`。
   - 修复：测试按当前 authoritative revision 发布；产品代码未放宽 stale 校验。之后产品车控 6 passed。
3. `reports/f4-services/first-failure-window-parked.txt`
   - 现象：旧直接 Executor 测试没有 parked callback，window 被 `parked_state_required` 正确拒绝。
   - 修复：测试显式提供 parked 条件；保留产品 side 的 ride 限制断言。

## 7. 结论

- F4 服务侧、车控权限、DriveJourney 适配器、事实/任务接线在离线/模拟 provider 范围内真实执行并有证据；
- 无真实模型/供应商/付费运行，不声称正式供应商验收或真实用户端到端；
- A4-expanded 重新执行结果与 F2 设计一致，未修改冻结评测数据/预期；
- 旧 A4、M1–M6、A1–A5、sem-04/sem-06 历史证据全部保留。
