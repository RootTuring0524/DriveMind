# 三方契约吸收矩阵

DSH 原始 87 条逐项见 [逐条映射](dsh-87-matrix.md)。反馈对应两份归档包和 Codex 实现。状态覆盖行内明确的边界，业务接线与真实验收仍按列出的阻塞处理。

| 来源 | 原编号 / 候选 | 原反馈 | 实际处理与源码 | 状态 | 验证 | 工作区 | 阻塞 |
|---|---|---|---|---|---|---|---|
| contract/pr44_final_feedback.md 1 | CAR-01 / CAR-15 | Vehicle 与 VehicleTelemetry 的统一性 | Vehicle 唯一可写，Telemetry 带序号，能源版本与观测数值校验 [位置](../../drivemind/core/scenarios.py) | 本轮已修复 | 权威 SOC 对照 | Codex / DSH | 无 |
| contract/pr44_final_feedback.md 2 | CAR-01..16 | 主副驾温控及后续车辆状态扩展 | CabinControls 分区字段及事务已具备，新增业务工具独立注册 [位置](../../drivemind/contracts.py) | 契约已支持、业务待实现 | 旧字段、分区权限回归 | DSH | 业务授权 |
| contract/pr44_final_feedback.md 3 | TRIP-04 / NEW-10 | SOC、电池容量、能耗及续航 | EnergyEstimate 绑定观测，JourneyLeg 校验逐段能量与余量 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | test_f1_close | Codex / DSH | 算法接线待开发 |
| contract/pr44_final_feedback.md 4 | MAP-06 / TRIP-01..08 | JourneyPlan/JourneyCandidate/JourneyStop | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| contract/pr44_final_feedback.md 5 | TRIP-04 / NEW-10 | 能源模型安全余量 | EnergyEstimate 绑定观测，JourneyLeg 校验逐段能量与余量 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | test_f1_close | Codex / DSH | 算法接线待开发 |
| contract/pr44_final_feedback.md 6 | MAP-06 / TRIP-01..08 | 多停靠点与顺序约束 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| contract/pr44_final_feedback.md 7 | MAP-06 / TRIP-01..08 | 时间窗口和出发时间 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| contract/pr44_final_feedback.md 8 | CAND-CONTRACT-01 / BIZ-01 | 数据来源、观测时间、有效期及未知字段 | Provenance 与 UnknownRef 供分组来源和缺项显示 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 来源与未知回归 | DSH | 各域适配 |
| contract/pr44_final_feedback.md 9 | NEW-04..09 / CAND-CONTRACT-03 | 主动事件、任务生命周期及幂等执行 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 [位置](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 场景、任务、并发回归 | DSH / ZCode | 后续业务 |
| contract/pr44_final_feedback.md 10 | TRIP-07 / NEW-11 | 高德未知补能数据的候选处理 | 来源、有效期、桩数、功率、资费或接口未知时禁止选路 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 缺数据及失效反例 | Codex / DSH | 真实值待授权 |
| contract/pr44_final_feedback.md 11 | CAR-15 / ROB-09 / UI-14 | 权威状态快照及状态版本 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| contract/pr44_final_feedback.md 12 | PATH-05 / SAFE / CAR-01 | 业务服务与可信执行边界 | 既有确定性执行器和策略保留；结构化快捷控件写入口随分区业务设计 [位置](../../drivemind/core/policy.py) | 后续阶段开发 | 既有执行器/安全回归 | DSH / ZCode | 结构化车控待开发 |
| contract/pr44_final_feedback.md C-01 | CAR-01 / CAR-15 | 唯一控制状态 | Vehicle 唯一可写，Telemetry 带序号，能源版本与观测数值校验 [位置](../../drivemind/core/scenarios.py) | 本轮已修复 | 权威 SOC 对照 | Codex / DSH | 无 |
| contract/pr44_final_feedback.md C-02 | MAP-06 / TRIP-01..08 | 分段与补能 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| contract/pr44_final_feedback.md C-03 | TRIP-07 / NEW-11 | 未知充电约束 | 来源、有效期、桩数、功率、资费或接口未知时禁止选路 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 缺数据及失效反例 | Codex / DSH | 真实值待授权 |
| contract/pr44_final_feedback.md C-04 | MAP-06 / TRIP-01..08 | 逐站截止 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| contract/pr44_final_feedback.md C-05 | MAP-06 / TRIP-01..08 | 停靠实例和顺序 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| contract/pr44_final_feedback.md C-06 | CAND-UTF8-01 / DEP-04/10 | Windows 文本编码 | 文本显式 UTF-8、账本权限预检、保留检查点 UUID [位置](../../drivemind/core/ledger.py) | 本轮已修复 | GB2312 locale 与 pytest | Codex / ZCode | Windows 实机未验证 |
| contract/pr44_final_feedback.md C-07 | CAND-CONTRACT-01 / BIZ-01 | ToolResult 扩展边界 | Provenance 与 UnknownRef 供分组来源和缺项显示 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 来源与未知回归 | DSH | 各域适配 |
| contract/pr44_final_feedback.md C-08 | NEW-04..09 / CAND-CONTRACT-03 | 事件动作范围 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 [位置](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 场景、任务、并发回归 | DSH / ZCode | 后续业务 |
| contract/pr44_final_feedback.md C-09 | NEW-09 / ROB-09 | 跨进程权威与恢复 | 内存加 JSONL，重启旧授权失效，读写保持 UTF-8；允许未来审查只读恢复 [位置](../../drivemind/core/ledger.py) | 契约已支持、业务待实现 | 重启、回滚及中文路径 | Codex / 总控 | 跨进程恢复方案 |
| OPEN_ITEMS.md OPEN-01 | EVAL-15 / CAND-EVAL-01 | A4-expanded 是否采纳 | 采用补充 A4 设计和历史双轨口径，旧分数保留 [位置](../../evaluation_adapter/runner.py) | 已满足 | A4-expand 审计记录 | DSH | 真实统计待运行 |
| OPEN_ITEMS.md OPEN-02 | EVAL-15 / CAND-EVAL-01 | sem-04 评分口径 | 采用补充 A4 设计和历史双轨口径，旧分数保留 [位置](../../evaluation_adapter/runner.py) | 已满足 | A4-expand 审计记录 | DSH | 真实统计待运行 |
| OPEN_ITEMS.md OPEN-03 | EVAL-15 / CAND-EVAL-01 | sem-06 双轨 | 采用补充 A4 设计和历史双轨口径，旧分数保留 [位置](../../evaluation_adapter/runner.py) | 已满足 | A4-expand 审计记录 | DSH | 真实统计待运行 |
| OPEN_ITEMS.md OPEN-04 | CAR-01 / CAR-15 | Vehicle/Telemetry 权威关系 | Vehicle 唯一可写，Telemetry 带序号，能源版本与观测数值校验 [位置](../../drivemind/core/scenarios.py) | 本轮已修复 | 权威 SOC 对照 | Codex / DSH | 无 |
| OPEN_ITEMS.md OPEN-05 | CAR-15 / ROB-09 / UI-14 | 初始车辆状态接口 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| OPEN_ITEMS.md OPEN-06 | NEW-09 / ROB-09 | 事件/任务持久化 | 内存加 JSONL，重启旧授权失效，读写保持 UTF-8；允许未来审查只读恢复 [位置](../../drivemind/core/ledger.py) | 契约已支持、业务待实现 | 重启、回滚及中文路径 | Codex / 总控 | 跨进程恢复方案 |
| OPEN_ITEMS.md OPEN-07 | TRIP-07 / NEW-11 | 高德未知充电候选策略 | 来源、有效期、桩数、功率、资费或接口未知时禁止选路 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 缺数据及失效反例 | Codex / DSH | 真实值待授权 |
| OPEN_ITEMS.md OPEN-08 | W15/W16 | F5 真实 API/Windows A5 授权 | 历史用量/费用保留，未重估未归因项，无官方评分结论 [位置](../../handover/f1-final/checks.md) | 尚未验证 | 离线历史证据校验 | 总控 / DSH | 真实授权或官方材料 |
| OPEN_ITEMS.md OPEN-09 | MAP-06 / TRIP-01..08 | PR #44 Journey 校验修复 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| OPEN_ITEMS.md OPEN-10 | CAND-UTF8-01 / DEP-04/10 | Windows UTF-8 测试修复 | 文本显式 UTF-8、账本权限预检、保留检查点 UUID [位置](../../drivemind/core/ledger.py) | 本轮已修复 | GB2312 locale 与 pytest | Codex / ZCode | Windows 实机未验证 |
| OPEN_ITEMS.md OPEN-11 | W15/W16 | 真实服务/费用归因 | 历史用量/费用保留，未重估未归因项，无官方评分结论 [位置](../../handover/f1-final/checks.md) | 尚未验证 | 离线历史证据校验 | 总控 / DSH | 真实授权或官方材料 |
| OPEN_ITEMS.md OPEN-12 | DEP-04/10 / EVAL-15 | A5 Windows 全量 | 基线材料及失败保留，Linux 结果与 Windows 分开 [位置](../../scripts/start-v3.py) | 尚未验证 | 附件日志和本地预检 | ZCode | 需 Windows 实机 |
| OPEN_ITEMS.md OPEN-13 | UI-01/03/04/05/06/07/16 | 原始 UI 图/正式协议/官方阈值 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 原型截图＋刷新回归 | ZCode | 正式 UI 未实现 |
| OPEN_ITEMS.md OPEN-14 | CAND-DIN/CIN/PAR/MAN-01 | 业务新增候选（菜单/影院坐标/停车可靠价格/手册版本） | 保留为 P2 独立增强建议，停车可靠价格先复用已覆盖事项 [位置](../../drivemind/contracts.py) | 待负责人决定 | 87 项去重映射 | DSH / 总控 | 候选优先级待批 |
| OPEN_ITEMS.md CODEX-01 | CAR-01 / CAR-15 | Vehicle/Telemetry 统一 | Vehicle 唯一可写，Telemetry 带序号，能源版本与观测数值校验 [位置](../../drivemind/core/scenarios.py) | 本轮已修复 | 权威 SOC 对照 | Codex / DSH | 无 |
| OPEN_ITEMS.md CODEX-02 | MAP-06 / TRIP-01..08 | JourneyPlan 每站时间窗 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| OPEN_ITEMS.md CODEX-03 | TRIP-07 / NEW-11 | charging unknown | 来源、有效期、桩数、功率、资费或接口未知时禁止选路 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 缺数据及失效反例 | Codex / DSH | 真实值待授权 |
| OPEN_ITEMS.md CODEX-04 | MAP-06 / TRIP-01..08 | required_stops 顺序/唯一 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| OPEN_ITEMS.md CODEX-05 | MAP-06 / TRIP-01..08 | Journey 缺 per-leg/station/explanation | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| OPEN_ITEMS.md CODEX-06 | CAND-CONTRACT-01 / BIZ-01 | Source/validity/unknown | Provenance 与 UnknownRef 供分组来源和缺项显示 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 来源与未知回归 | DSH | 各域适配 |
| OPEN_ITEMS.md CODEX-07 | CAND-UTF8-01 / DEP-04/10 | Windows tests UTF-8 | 文本显式 UTF-8、账本权限预检、保留检查点 UUID [位置](../../drivemind/core/ledger.py) | 本轮已修复 | GB2312 locale 与 pytest | Codex / ZCode | Windows 实机未验证 |
| OPEN_ITEMS.md CODEX-08 | NEW-04..09 / CAND-CONTRACT-03 | Scenario event/action 扩展 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 [位置](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 场景、任务、并发回归 | DSH / ZCode | 后续业务 |
| OPEN_ITEMS.md CODEX-09 | CAND-CONTRACT-01 / BIZ-01 | `ToolResult.temperature_c` | Provenance 与 UnknownRef 供分组来源和缺项显示 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 来源与未知回归 | DSH | 各域适配 |
| OPEN_ITEMS.md CODEX-10 | PATH-05 / SAFE / CAR-01 | 新业务写工具 policy | 既有确定性执行器和策略保留；结构化快捷控件写入口随分区业务设计 [位置](../../drivemind/core/policy.py) | 后续阶段开发 | 既有执行器/安全回归 | DSH / ZCode | 结构化车控待开发 |
| ZCode 02-contract-feedback.md 1 | CAR-15 / ROB-09 / UI-14 | 会话快照 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| ZCode 02-contract-feedback.md 2 | CAR-15 / ROB-09 / UI-14 | 事件通道 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| ZCode 02-contract-feedback.md 3 | CAR-01 / CAR-15 | 车辆遥测 | Vehicle 唯一可写，Telemetry 带序号，能源版本与观测数值校验 [位置](../../drivemind/core/scenarios.py) | 本轮已修复 | 权威 SOC 对照 | Codex / DSH | 无 |
| ZCode 02-contract-feedback.md 4 | PATH-05 / SAFE / CAR-01 | 快捷控制 | 既有确定性执行器和策略保留；结构化快捷控件写入口随分区业务设计 [位置](../../drivemind/core/policy.py) | 后续阶段开发 | 既有执行器/安全回归 | DSH / ZCode | 结构化车控待开发 |
| ZCode 02-contract-feedback.md 5 | MAP-06 / TRIP-01..08 | 持续行程 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| ZCode 02-contract-feedback.md 6 | NEW-04..09 / CAND-CONTRACT-03 | 规则任务 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 [位置](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 场景、任务、并发回归 | DSH / ZCode | 后续业务 |
| ZCode 02-contract-feedback.md 7 | VOICE-03/07/09/10/11 | 语音健康 | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI [位置](../../drivemind/api.py) | 契约已支持、业务待实现 | 离线输入输出状态回归 | ZCode | 实机待验 |
| ZCode 02-contract-feedback.md 8 | NEW-04..09 / CAND-CONTRACT-03 | 提醒 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 [位置](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 场景、任务、并发回归 | DSH / ZCode | 后续业务 |
| ZCode 02-contract-feedback.md 9 | SAFE-03/04/07 / UI-13 | 确认 | 结构化确认、状态与有效期绑定、同请求幂等，保留既有 V3 错误码 [位置](../../drivemind/core/runtime.py) | 已满足 | test_f1_final | Codex / ZCode | 完整错误类型及整轮取消留后续 |
| ZCode 02-contract-feedback.md 10 | ROB-07 / SAFE-07 | 错误与幂等 | sessionStorage 与 X-Request-ID，原回执个数有界、冲突拒绝、已消费确认不复活 [位置](../../drivemind/core/runtime.py) | 已满足 | 幂等与刷新回归 | Codex / ZCode | 十分钟 SLA 未采纳，见契约 |
| ZCode 02-contract-feedback.md 11 | UI-15 / EVAL-15 | 稳定 ID | 保留现有视图 ID，任务和提醒第二命名空间待后续接口审查 [位置](../../drivemind/contracts.py) | 后续阶段开发 | 原 Chromium A5 | ZCode / Codex | 新增指代实现未验 |
| ZCode 02-contract-feedback.md 12 | ROB-10 / NEW-02 | dev 注入 | 模拟 HTTP 遥测仅 dev，其他故障和通知注入按隔离原则后续扩展 [位置](../../drivemind/scenario_api.py) | 契约已支持、业务待实现 | live 拒绝模拟入口 | Codex / ZCode | 更广故障注入待授权 |
| ZCode 02-contract-feedback.md 13 | CAR-01 / CAR-15 | 单一权威边界 | Vehicle 唯一可写，Telemetry 带序号，能源版本与观测数值校验 [位置](../../drivemind/core/scenarios.py) | 本轮已修复 | 权威 SOC 对照 | Codex / DSH | 无 |
| ZCode 02b-contract-feedback-detail.md 1 | CAR-15 / ROB-09 / UI-14 | 快照 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| ZCode 02b-contract-feedback-detail.md 2 | CAR-15 / ROB-09 / UI-14 | 游标 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| ZCode 02b-contract-feedback-detail.md 3 | MAP-06 / TRIP-01..08 | 行程独立 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| ZCode 02b-contract-feedback-detail.md 4 | VOICE-03/07/09/10/11 | 语音恢复 | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI [位置](../../drivemind/api.py) | 契约已支持、业务待实现 | 离线输入输出状态回归 | ZCode | 实机待验 |
| ZCode 02b-contract-feedback-detail.md 5 | SAFE-03/04/07 / UI-13 | 确认与错误 | 结构化确认、状态与有效期绑定、同请求幂等，保留既有 V3 错误码 [位置](../../drivemind/core/runtime.py) | 已满足 | test_f1_final | Codex / ZCode | 完整错误类型及整轮取消留后续 |
| ZCode 02b-contract-feedback-detail.md 6 | ROB-07 / SAFE-07 | 刷新与幂等 | sessionStorage 与 X-Request-ID，原回执个数有界、冲突拒绝、已消费确认不复活 [位置](../../drivemind/core/runtime.py) | 已满足 | 幂等与刷新回归 | Codex / ZCode | 十分钟 SLA 未采纳，见契约 |
| ZCode 09-pending-issues.md P-1 | UI-01/03/04/05/06/07/16 | 原目标图 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 原型截图＋刷新回归 | ZCode | 正式 UI 未实现 |
| ZCode 09-pending-issues.md P-2 | CAR-15 / ROB-09 / UI-14 | 旧 WS 测试 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| ZCode 09-pending-issues.md P-3 | VOICE-03/07/09/10/11 | 统一语音状态 | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI [位置](../../drivemind/api.py) | 契约已支持、业务待实现 | 离线输入输出状态回归 | ZCode | 实机待验 |
| ZCode 09-pending-issues.md P-4 | CAND-UTF8-01 / DEP-04/10 | WinError 5 | 文本显式 UTF-8、账本权限预检、保留检查点 UUID [位置](../../drivemind/core/ledger.py) | 本轮已修复 | GB2312 locale 与 pytest | Codex / ZCode | Windows 实机未验证 |
| ZCode 09-pending-issues.md P-5 | DEP-04/10 / EVAL-15 | Windows E2E | 基线材料及失败保留，Linux 结果与 Windows 分开 [位置](../../scripts/start-v3.py) | 尚未验证 | 附件日志和本地预检 | ZCode | 需 Windows 实机 |
| ZCode 09-pending-issues.md P-6 | UI-15 / EVAL-15 | 新增指代 | 保留现有视图 ID，任务和提醒第二命名空间待后续接口审查 [位置](../../drivemind/contracts.py) | 后续阶段开发 | 原 Chromium A5 | ZCode / Codex | 新增指代实现未验 |
| ZCode 09-pending-issues.md P-7 | VOICE-03/07/09/10/11 | 浏览器语音来源 | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI [位置](../../drivemind/api.py) | 契约已支持、业务待实现 | 离线输入输出状态回归 | ZCode | 实机待验 |
| ZCode 01-frontend-audit.md 主题 | UI-01/03/04/05/06/07/16 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 原型截图＋刷新回归 | ZCode | 正式 UI 未实现 |
| ZCode 01-frontend-audit.md 主题 | PATH-05 / SAFE / CAR-01 | 既有确定性执行器和策略保留；结构化快捷控件写入口随分区业务设计 | 既有确定性执行器和策略保留；结构化快捷控件写入口随分区业务设计 [位置](../../drivemind/core/policy.py) | 后续阶段开发 | 既有执行器/安全回归 | DSH / ZCode | 结构化车控待开发 |
| ZCode 01-frontend-audit.md 主题 | CAR-15 / ROB-09 / UI-14 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 | 采用已批准的 V4 快照和游标，最新卡片与持续行程分离 [位置](../../drivemind/scenario_api.py) | 已满足 | 游标、刷新、迟到回归 | Codex / ZCode | 无 |
| ZCode 01-frontend-audit.md 主题 | MAP-06 / TRIP-01..08 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| ZCode 01-frontend-audit.md 主题 | VOICE-03/07/09/10/11 | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI [位置](../../drivemind/api.py) | 契约已支持、业务待实现 | 离线输入输出状态回归 | ZCode | 实机待验 |
| ZCode 01-frontend-audit.md 主题 | UI-15 / EVAL-15 | 保留现有视图 ID，任务和提醒第二命名空间待后续接口审查 | 保留现有视图 ID，任务和提醒第二命名空间待后续接口审查 [位置](../../drivemind/contracts.py) | 后续阶段开发 | 原 Chromium A5 | ZCode / Codex | 新增指代实现未验 |
| ZCode 03-design-system.md 主题 | UI-01/03/04/05/06/07/16 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 原型截图＋刷新回归 | ZCode | 正式 UI 未实现 |
| ZCode 04-interaction-design.md 主题 | MAP-06 / TRIP-01..08 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 | 独立计划、实例顺序、逐站时窗、预计补能与硬约束 [位置](../../drivemind/contracts_v4.py) | 本轮已修复 | 选路、限时、重复地点反例 | Codex / DSH | 行程产品流程待开发 |
| ZCode 04-interaction-design.md 主题 | NEW-04..09 / CAND-CONTRACT-03 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 | 已有 telemetry + 温度，持久化证据、幂等和任务迁移保持；扩展事件/通知待实现 [位置](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 场景、任务、并发回归 | DSH / ZCode | 后续业务 |
| ZCode 04-interaction-design.md 主题 | UI-01/03/04/05/06/07/16 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 原型截图＋刷新回归 | ZCode | 正式 UI 未实现 |
| ZCode 06-acceptance-plan.md 主题 | DEP-04/10 / EVAL-15 | 基线材料及失败保留，Linux 结果与 Windows 分开 | 基线材料及失败保留，Linux 结果与 Windows 分开 [位置](../../scripts/start-v3.py) | 尚未验证 | 附件日志和本地预检 | ZCode | 需 Windows 实机 |
| ZCode 06-acceptance-plan.md 主题 | ROB-10 / NEW-02 | 模拟 HTTP 遥测仅 dev，其他故障和通知注入按隔离原则后续扩展 | 模拟 HTTP 遥测仅 dev，其他故障和通知注入按隔离原则后续扩展 [位置](../../drivemind/scenario_api.py) | 契约已支持、业务待实现 | live 拒绝模拟入口 | Codex / ZCode | 更广故障注入待授权 |
| ZCode 07-voice-improvements.md 主题 | VOICE-03/07/09/10/11 | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI | 统一状态供 ASR/TTS 被动更新，恢复退避、分段时延及仲裁交后续 UI [位置](../../drivemind/api.py) | 契约已支持、业务待实现 | 离线输入输出状态回归 | ZCode | 实机待验 |
| ZCode 08-f1-report.md 主题 | UI-01/03/04/05/06/07/16 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 | 采用 Quiet Tech Cockpit，行驻车和持续状态已有快照字段 [位置](../../drivemind/contracts_v4.py) | 契约已支持、业务待实现 | 原型截图＋刷新回归 | ZCode | 正式 UI 未实现 |
| ZCode 08-f1-report.md 主题 | DEP-04/10 / EVAL-15 | 基线材料及失败保留，Linux 结果与 Windows 分开 | 基线材料及失败保留，Linux 结果与 Windows 分开 [位置](../../scripts/start-v3.py) | 尚未验证 | 附件日志和本地预检 | ZCode | 需 Windows 实机 |
