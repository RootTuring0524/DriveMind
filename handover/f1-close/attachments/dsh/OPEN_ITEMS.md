# 尚未解决的问题与待决事项（F1 结束时）

> 这是汇总索引；详细依据见各审计/契约/评测文件。未获负责人决定前，不得把“待决”当“通过”。
> 本轮没有修改产品/合同/远端分支/PR；没有真实 API 费用。

## 1. 需要负责人/总控决定

| ID | 事项 | 选项/推荐 | 影响 |
| --- | --- | --- | --- |
| OPEN-01 | **A4-expanded 是否采纳** | 推荐采纳 24条分层设计；旧 A4 保留且标证据不足，不覆盖旧数据 | W15/A4 评分证据 |
| OPEN-02 | **sem-04 评分口径** | 旧冻结分保留 + D-014 安全侧说明；不修改旧数据 | M1 隐式语义 |
| OPEN-03 | **sem-06 双轨** | 保留旧失败；新增语义顺序/形状指标；不改冻结 JSONL | 评测质量/历史一致性 |
| OPEN-04 | **Vehicle/Telemetry 权威关系** | 推荐 Vehicle 唯一可写状态；Telemetry 只读观测，增加带版本的 EnergyState 投影；不建立第二可变状态 | W04/W12/F2 契约 |
| OPEN-05 | **初始车辆状态接口** | 推荐 `GET /api/v3/vehicle` 或 session 初始化返回完整 Vehicle | CAR-15/M4/前端 |
| OPEN-06 | **事件/任务持久化** | F1 可保持内存+journal；跨进程恢复需另授权；不要擅自引入 SQLite | G3/G4 恢复/幂等 |
| OPEN-07 | **高德未知充电候选策略** | unknown 可展示但必须需确认/不得静默 selected；严格模式排除 | W12/安全 |
| OPEN-08 | **F5 真实 API/Windows A5 授权** | 另批预算/账本/无并发；不得使用旧 S5/S6 授权 | 真实验收/最终证据 |
| OPEN-09 | **PR #44 Journey 校验修复** | 每站 arrive_by 必须校验；charging unknown 必须影响 selected；required 唯一/顺序显式化 | F1 冻结/后续业务 |
| OPEN-10 | **Windows UTF-8 测试修复** | 候选 3 个测试显式 `encoding="utf-8"`；Windows 复跑 654；正式 Windows CI 门禁 | 最终 Windows 可复现 |
| OPEN-11 | **真实服务/费用归因** | 0.56 CNY 差异保留未归因；后续每调用独立账本/控制台核对 | 报告可信度 |
| OPEN-12 | **A5 Windows 全量** | ZCode 在 Windows 干净目录跑 10 条；Linux 10/10 不能替代 | M4/A5 |
| OPEN-13 | **原始 UI 图/正式协议/官方阈值** | 仍未知；保持 null，不猜测 | 评分/答辩 |
| OPEN-14 | **业务新增候选（菜单/影院坐标/停车可靠价格/手册版本）** | 按 P2 评估，不挤占 P0；数据合规优先 | W05/W12 |

## 2. 需要 Codex 在 F1 冻结/后续修复

| ID | 事项 | 当前状态 | 建议 |
| --- | --- | --- | --- |
| CODEX-01 | Vehicle/Telemetry 统一 | `Vehicle` 仍 V3 四字段；telemetry 独立 | 明确只读投影/authority；不要两个 SOC 源 |
| CODEX-02 | JourneyPlan 每站时间窗 | probe 显示 `arrive_by` 过去仍 selected | 校验每站/总窗口；非法不得 selected |
| CODEX-03 | charging unknown | probe 显示 unknown 且无 unknowns 仍 accepted | 未知必须进 unknowns/禁止 selected/需确认 |
| CODEX-04 | required_stops 顺序/唯一 | 用 iterator 子序列隐式校验 | 显式映射 + 重复/可选测试 |
| CODEX-05 | Journey 缺 per-leg/station/explanation | 当前只有骨架 | F1 冻结字段名/单位，F2 填充；至少加 explanation/unknown 结构 |
| CODEX-06 | Source/validity/unknown | RouteItem 无 observed/valid；无 Provenance | 增加最小元数据；未知不假0 |
| CODEX-07 | Windows tests UTF-8 | 默认 locale 3 failures | 显式 encoding；Windows 复跑/CI |
| CODEX-08 | Scenario event/action 扩展 | 仅 telemetry + 温度 | 在 handover 明确 F1 范围；F2/F3 扩展 |
| CODEX-09 | `ToolResult.temperature_c` | additive 字段 | 保留一次；后续不要继续塞业务专用标量 |
| CODEX-10 | 新业务写工具 policy | 默认 read/read | 每个写工具同步 ActionPolicy/fields/前置状态 |

## 3. 需要 DSH 后续（F2/F3，授权后）

- 十域业务实现：天气时效/条件、车控扩展、导航/定位/路线、餐饮/停车/电影/手册、能源候选、trip 重写。
- A4-expanded 数据与运行、新评测 runner/metrics、旧回归。
- PR44 反馈落地后，按契约实现业务；不直接改 Codex 共享文件。
- Windows A5/真实服务另批；不提前调用。

## 4. 尚未验证/不能声称

- 官方 T0/T/T2、题库、统计窗口、故障计分细则；A1/A4 不能按官方阈值宣称通过。
- Windows A5 全量；真实 ASR/TTS 本轮未重测。
- 真实高德/DeepSeek/百炼本轮未调用；所有 live 能力未在本轮验收。
- 历史费用/Token 未闭合；0.56 CNY 差异未完全归因。
- A4 旧数据只 base3；已单独设计 A4-expanded，未执行/未付费。
- PR #44 候选 654 tests 是 UTF-8 环境；Windows 默认 locale 651/3 编码失败未修复。
- 主动事件/任务只 F1 窄垂直（telemetry+温度）；不是全业务主动协同完成。
- 真实车辆/CAN/ECU 没有也不应接入；车辆参数为模拟。

## 5. 当前 F1 状态

F1 材料整理、87→205 映射、PR #44 契约审查、A4-expanded 设计、30 项能源离线补充测试、
ZIP 审查包已完成；**未进入 F2/F3**。等待负责人/总控对上述事项决定，以及 F1 公共契约正式冻结。
