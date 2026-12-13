# V4 潜在风险、阻塞与需负责人/Codex 决定的问题

> 本文件不替负责人做决定；按“问题→选项→推荐→阻塞范围”列出。未决定前不要提前实施受影响部分。
> 当前 F1 只读/设计/离线准备；所有真实 API 费用为 0 的约束继续有效。

## 1. 风险登记

| ID | 风险 | 概率/影响 | 证据/触发 | 缓解 |
| --- | --- | --- | --- | --- |
| R-01 | 公共契约字段未冻结就并行开发，导致返工/冲突 | 高/高 | F1 契约 draft；TEAM 共享文件 Codex 独占 | 先冻结最小字段；DSH 只交反馈；F1 不写产品 |
| R-02 | Vehicle 扩展破坏 V3 兼容/撤销/记忆 | 中/高 | `Vehicle` 仅4字段；Recovery/Memory 白名单固定 | 全部 optional/flat；同步 recovery/STATE_FIELDS；旧回归 |
| R-03 | A4 旧数据全是 base3，10域经济性证据不足 | **已发生/高** | `a4_group.jsonl` 10条仅 base3；697.2/697.2 | 保留旧数据；新 A4-expanded 数据集；旧矩阵标证据不足 |
| R-04 | sem-04 策略与冻结期望冲突 | 已发生/中 | D-014 vs 旧 `volume_set` 期望；实际 clarify | owner 决定评分口径；双轨报告；不改冻结数据 |
| R-05 | sem-06 冻结形状导致“实际顺序正确却判失败” | 已发生/中 | expected 长度1/actual2；check_expect | 旧分保留；新增语义形状指标；不偷改数据 |
| R-06 | 高德不提供充电可用性/功率/价格/停车空位 | 高/高 | provider 字段缺失；live 只返回有限字段 | 显式 unknown；待确认候选；禁止模型补造 |
| R-07 | 固定09:00/停留估算误导 | 已发生/高 | `trip.py:38,334`；live days 忽略 | F2/F3 改 typed 时间；无出发时间 unknown/clarify |
| R-08 | 事件/任务持久化/恢复设计不当，重复执行或崩溃丢状态 | 中/高 | 当前只有内存 Session，无任务引擎 | F1 决策存储；幂等/事务/恢复测试；不在业务模块私存 |
| R-09 | 事件引擎无限调 LLM/并发超预算 | 中/高 | 主动场景设计；COST-06 | 本地规则为主；LLM 限次数/预算/超时；无并发 |
| R-10 | 真实 API/Windows/语音验收未授权/未测 | 高/高 | F1 0费用；A5 Windows full not run | 另批 F5；mock transport 离线；不冒充实测 |
| R-11 | 历史费用/Token 不一致被误当已闭合 | 已发生/中 | 5/7076/263 vs 9/11482/258；0.56 差异 | 报告范围/未归因；后续账本原子化；不付费补齐 |
| R-12 | 旧矩阵把部分/内部证据写成 PASS，答辩误导 | 已发生/中 | A4/A5/A1 状态 | V4 新矩阵状态化；保留旧矩阵；不声称官方 |
| R-13 | 新增字段导致 prompt/Token 膨胀，A1/A4退化 | 中/高 | Vehicle/Route/事件 schema 增大 | 按需注入/分层上下文；A4-expanded 真测；Token 监控 |
| R-14 | 只做 Mock 功能、真实应用价值不足 | 中/高 | 十域多 Mock；高德字段有限 | 真实 POI/路线/天气/餐饮可用；状态未知透明；行业功能优先实用 |
| R-15 | 时间紧（F1 19:00/决赛）导致赶工/缩水 | 高/高 | 管理计划倒排 | 保安全/回归；P1/P2延后；失败/未测如实；不跳过安全 |
| R-16 | 证据/数据/代码不一致或无法复现 | 中/高 | 历史账本；多工作树；CI | 新目录/SHA/命令/预算账本；CI；自检；不覆盖旧 |
| R-17 | 密钥/隐私/权限越界 | 低/极高 | 历史包曾含.env；真实 API | 不读取/打印/提交密钥；只本地安全配置；权限专项测试 |
| R-18 | A5/A1/官方阈值未知被误读为已达标 | 高/中 | 官方未公布 | 保持 null；内部分/官方分分离；状态“未知” |
| R-19 | 工作树/分支保护 | 中/高 | F1 detached worktree；旧未提交 | 不覆盖；不推远端；不 merge main；所有产物本地待审 |
| R-20 | 模型/服务配置切换污染状态 | 中/高 | 历史双模式/环境变量 | 显式模式/配置；启动诊断；不自动换供应商 |

## 2. 需负责人/Codex 决定（按优先级）

### D-V4-01 A4 评测整改（P0，影响评分证据）

- 问题：现有 A4 10条全部 base3，697.2/697.2、0.00% 不能证明 10 域经济性。
- 选项：
  A. 保留旧 A4 作为“对照机制测试”，新增 A4-expanded（20条含10域/跨域、真实usage、分层报告）。
  B. 直接把旧 A4 标“无效”，不新增（失去评分证据）。
  C. 改旧用例（禁止：会改冻结/历史，不能比较）。
- 推荐：**A**；旧数据只读保留，报告写 `INSUFFICIENT-EVIDENCE`；新增数据在 F3/正式评测阶段。
- 阻塞：W15 A4 证据、答辩量化表、G4；不影响 F1 契约/车辆/算法准备。
- 需 owner 确认：A4-expanded 的用例范围/是否允许新增 20 条内部数据；不能冒充官方题库。

### D-V4-02 sem-04 评分口径（P0）

- 问题：D-014 批准“有语境降低音量，否则澄清”；旧冻结期望无语境仍要求 `volume_set`，实际clarify。
- 选项：
  A. 旧冻结分保留（sem-04仍失败），另加“安全策略正确性”说明；官方/旧分不篡改。
  B. 按新策略修改旧预期（禁止改冻结）。
  C. 改产品为无条件降音量（可能违反安全策略）。
- 推荐：**A**；若赛事正式规则/负责人要求产品必须执行旧期望，再评估受控改动（不是本轮）。
- 阻塞：M1 隐式语义评分口径；不阻塞其他。

### D-V4-03 sem-06 冻结形状（P0）

- 问题：实际顺序正确，但 `expect.tools=[["weather_lookup","temperature_set"]]` 被评价器解释为
  单位置允许两个，长度1 vs actual2。属评测编码问题，不是产品顺序错误。
- 选项：
  A. 旧分保留，新增 `semantic_order_ok` 侧指标；不修改冻结。
  B. 修冻结 JSONL 让通过（禁止/需正式版本化）。
  C. 改评价器把 nested entry 解释为序列（会影响其他用例语义）。
- 推荐：**A**；长期若升 V4 数据集，用**新文件**并保留旧分，不覆盖。

### D-V4-04 Vehicle 字段/默认/兼容（P0，F1 冻结前）

- 问题：字段平铺 vs 嵌套；`temperature_c` 兼容；风量0–7/0–5；AC默认；副驾默认；
  天窗是否P2；`VehicleTelemetry` 是否独立。
- 推荐：平铺 optional + 保留 `temperature_c` 主驾；fan 0–7（需 Codex/owner 最终）；
  `VehicleTelemetry` 只读快照；不建立第二可变状态。
- 阻塞：F1 契约冻结、W04实现、Recovery/UI/TS；**必须决定后才能进入F2**。

### D-V4-05 初始车辆状态接口（P0）

- 问题：只有 `/turn`，前端启动无后端初始 vehicle，CAR-15 无法闭环。
- 选项：
  A. `GET /api/v3/vehicle?session_id`；B. `POST /api/v3/session` 返回初始状态；
  C. 前端默认值+首轮 turn（不推荐，不是真实后端状态）。
- 推荐：A 或 B，由 Codex 定路由；需 session 创建/不存在语义、revision、source。
- 阻塞：M4 面板/CAR-15/前端；不阻塞纯算法。

### D-V4-06 契约时效/来源字段（P0）

- 问题：`ToolResult` 无 observed_at/valid_until/unknowns；天气/充电/停车/价格未知无法表达。
- 选项：A. ToolResult 加 optional provenance/unknowns（推荐）；B. 新 Envelope（破坏）；
  C. 塞 attributes（不类型化，不推荐）。
- 推荐：A；F1 冻结；与 TS/旧响应兼容。
- 阻塞：天气/补能/停车/事件时效、UI 未知显示。

### D-V4-07 事件/任务持久化（P1，但影响 G3/G4）

- 问题：当前无任务引擎；DECISIONS 要求轻量本地、崩溃不重复写入；F1 契约可能只内存。
- 选项：内存（简单但恢复弱） / 原子 JSONL（轻量，需恢复/幂等） / SQLite（改变存储决策，需 owner）。
- 推荐：先内存 + 可选原子 JSONL 追加/恢复；SQLite 不擅自引入；持久化方案需 owner 决策。
- 阻塞：G3/G4 任务恢复/幂等验收；不阻塞 F1 只读设计。

### D-V4-08 高德未知字段策略（P0）

- 问题：高德通常不提供充电空闲/功率/价格、停车空位、营业状态；是否允许“待确认候选”？
- 选项：A. unknown 候选可展示但必须确认，不宣称可充/可停；B. 严格排除 unknown；
  C. 让模型/前端补造（禁止）。
- 推荐：A 默认 + 用户严格模式 B；硬安全决策不用 unknown。
- 阻塞：补能/停车/行程候选、主动事件触发/误触发；需统一语义。

### D-V4-09 Condition/weather enum 兼容（P0）

- 问题：需雾/雷/雨夹雪/时间/能源条件，但旧 `WeatherCondition`/Condition 已冻结。
- 推荐：新 Optional `kind`/`TypedCondition` 并存；旧字段默认 weather；`weather` enum 扩展需
  Codex/版本决策，不直接破坏旧 TS/测试。
- 阻塞：天气安全条件、事件；F1 契约。

### D-V4-10 真实服务/费用/Windows 授权（P0，当前限制）

- 问题：F1 0费用；真实 DeepSeek/高德/百炼、Windows A5、F5 验收未授权；旧预算失效。
- 推荐：本轮继续 0 费用；F5 由负责人单独授权预算、额度、无并发、余额/账本；
  Windows A5 由 ZCode 执行；本报告不调用、不探测余额。
- 阻塞：真实量化/A5 Windows/最终验收；不阻塞 F1 设计/离线。

### D-V4-11 A5 Windows 全量范围（P0）

- 问题：Linux Chromium 10/10 ≠ Windows 全量；S6 只补验3项。
- 选项：A. ZCode 在 Windows 干净目录跑10条并归档；B. 只做部分并明确未测；
- 推荐：A（决赛前必须）；至少 8/10 定位+2安全；报告分 Linux/Windows/组件。
- 阻塞：M4/A5 评分/答辩；必须 ZCode 系统环境。

### D-V4-12 历史费用归因（P1）

- 问题：0.56 CNY差异仅0.18有记录；F1-F10摘录/报告不一致；无法闭合。
- 选项：A. 保留未归因、以控制台为准；B. 新付费调用“补齐”（禁止/无授权）；
- 推荐：A；后续每笔新调用独立预算账本+发票/控制台；不修改旧账。
- 阻塞：费用报告/预算核对（非产品功能）。

### D-V4-13 F1 契约冻结范围（P0）

- 问题：F1 时间有限；若冻结过多字段会赶工；过少会导致业务并行返工。
- 推荐最小集：Provenance/unknowns、ErrorInfo、Vehicle P0字段命名/范围、EnergyEstimate/RouteLeg/
  ChargingCandidate、JourneyRequest最小、Event/Task/ActionPolicy最小、初始vehicle接口；
  P1/P2字段/完整UI延后但保留扩展位。
- 需 Codex/总控确认。

## 2.1 PR #44 候选审查新增风险（2026-12-13）

| ID | 风险 | 证据 | 建议 |
| --- | --- | --- | --- |
| R-21 | Windows 默认 locale 候选测试 3 个失败（UTF-8 文件用 GBK 读） | `evidence/pr44-pytest.txt`：651 passed/3 failed；`PYTHONUTF8=1` 654 passed | 所有测试/账本读取显式 UTF-8；Windows CI/干净目录复跑；F1 冻结前置 |
| R-22 | `JourneyPlan` 未校验每站 `arrive_by`；过去时间仍 selected | `evidence/pr44-contract-probe.json`：`per_stop_deadline_past_total_ok` accepted | 校验每站窗口/总窗口；非法 selected 拒绝；加测试 |
| R-23 | `charging=unknown` 无 `unknowns` 仍可能 selected | 同上：`charging_unknown_without_unknowns` accepted | 未知必须进入 unknowns/禁止 selected/明确需确认；不得宣称可充 |
| R-24 | `Vehicle` 仍 V3 四字段，能量只在 `VehicleTelemetry` | `evidence/pr44-contract-probe.json` fields diff | 明确 authority/precedence；不要形成两个 SOC 源；F2 W04/F1冻结 |
| R-25 | F1 candidate Journey 缺 per-leg/充电候选/explanation | 字段 probe + `contracts_v4.py:182-228` | F1 冻结字段名/单位，F2 填充；不要当算法已完成 |

## 3. 当前阻塞与非阻塞

**当前可直接继续（无需付费/无需契约）**：
- 十域审计、算法原型/离线测试、车辆/能源/事件设计、契约反馈、评测设计、文档；
- 本地 dev pytest、mock transport、自造数据；不调用真实服务。

**等待决定/授权**：
- F2 产品/业务代码、契约字段实现、初始 vehicle API、任务持久化、A4-expanded真实评测、
  A5 Windows、真实 API F5、最终 PDF/视频/ZIP/提交。

**绝对不能做（红线）**：
- 调用 DeepSeek/高德/百炼/余额探测/充值/换供应商；
- 读取/打印/提交密钥；改 main/contracts/冻结数据/旧失败；
- 拍脑袋补造未知站点/价格/空位/路线；把内部评测当官方分；
- 擅自合并 PR/推送正式业务到集成分支/创建远端开发分支。
