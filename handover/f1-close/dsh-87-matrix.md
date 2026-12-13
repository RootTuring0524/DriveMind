# DSH 87 项逐条映射

205 池维持原样。状态按各条核心诉求标注，细节见主矩阵和原审计。

| 来源 / ID | 205 池或候选 | 反馈 | 当前实现与处理 / 代码 | 状态 | 验证 | 工作区 | 阻塞 |
|---|---|---|---|---|---|---|---|
| audit/issue_backlog_mapping.md `CAR-A01` | CAR-01 | 仅主驾单温度，无副驾独立温度 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CAR-A02` | CAR-02, CAR-03 | 无 AC 开关/风量/内外循环 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CAR-A03` | CAR-04, CAR-05, CAR-06 | 无座椅加热通风/车窗/氛围灯 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CAR-A04` | CAR-09, CAR-10, CAR-11, CAR-12, CAR-13 | 无 SOC/容量/能耗/续航/行驻车/车速/位置 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CAR-A05` | CAR-15 | 无启动读取后端车辆状态的 API | 会话快照含 Vehicle、独立 journey、任务及确认；扩展动作仍由后续工作包实现 [ScenarioHub](../../drivemind/core/scenarios.py) | 已满足 | 快照/刷新/场景回归 | Codex / ZCode | 无 F1 阻塞 |
| audit/issue_backlog_mapping.md `CAR-A06` | CAR-16 | 扩展字段后 Recovery/记忆白名单不覆盖 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CAR-A07` | CAR-15 | `vehicle_status` 仅温度和音量 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CAR-A08` | CAR-16, SAFE-09 | 轮内多步逐步 commit，后续失败不回滚前序成功操作 | 保留已有并行任务局部成功语义，每个写操作单独通过授权与事务 [Executor](../../drivemind/core/executor.py) | 已满足 | 全量 pytest | DSH | 无 F1 阻塞 |
| audit/issue_backlog_mapping.md `CAR-A09` | CAR-14 | 无模拟异常/健康状态 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A01` | BIZ-01 | 无观测时间/有效期 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A02` | BIZ-02 | 无预报，只取实况 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A03` | BIZ-03 | 雾/雷/雨夹雪等变 unknown，条件无法安全处理 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A04` | BIZ-01, ROB-06 | live 失败回退 fixture，无 TTL/新旧说明 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A05` | CORE-05 | 条件只有天气二元/negate，无时间/能源 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A06` | BIZ-02, TRIP-02 | 无按出发/到达/沿途天气匹配 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `WX-A07` | MAP-01, MAP-02 | 无坐标/定位天气，只城市名 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MUS-A01` | MEDIA-02, MEDIA-03 | 无当前曲目/队列/选择项状态 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MUS-A02` | MEDIA-02 | 无 next/prev/恢复/进度 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MUS-A03` | MEDIA-03 | 播放工具不接收/记录曲目 ID，UI 联动弱 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MUS-A04` | MEDIA-04 | 无合法音频资源/浏览器音频策略 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MUS-A05` | MEDIA-05, VOICE-07 | TTS/提醒/音乐优先级无契约 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MUS-A06` | CORE-01, MEDIA-01 | 偏好句触发额外 music_search（m6-29） | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `NAV-A01` | MAP-01, MAP-02 | 无统一定位来源；live route 只接受文字 origin | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `NAV-A02` | MAP-03 | 同名/跨城只取第一条，无候选/确认 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `NAV-A03` | MAP-04 | 未区分直线距离/驾车距离的显式语义 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `NAV-A04` | MAP-06, MAP-07 | 无独立持续行程状态 | 会话快照含 Vehicle、独立 journey、任务及确认；扩展动作仍由后续工作包实现 [ScenarioHub](../../drivemind/core/scenarios.py) | 已满足 | 快照/刷新/场景回归 | Codex / ZCode | 无 F1 阻塞 |
| audit/issue_backlog_mapping.md `NAV-A05` | MAP-10 | 只取第一条路线，无备选/策略/新鲜度 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `NAV-A06` | TRIP-03, MAP-07 | 无 waypoint/matrix 路线 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `NAV-A07` | MAP-10 | 无恢复重试/缓存 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `NAV-A08` | BIZ-05, MAP-07 | POI 无 near 坐标/路线走廊 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `DIN-A01` | BIZ-05 | 无顺路/沿途/时段查询 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `DIN-A02` | BIZ-08 | 无营业中/可预约/排队；不能把建议当预约 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `DIN-A03` | BIZ-04 | live 价格/评分缺失只提示，未知字段不类型化 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `DIN-A04` | BIZ-06 | 无停车/导航/行程联动 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `DIN-A05` | BIZ-05 | 无坐标/route corridor，distance 依赖 provider | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `DIN-A06` | CAND-DIN-01 | 无菜单/过敏原/价格时效 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `ENE-A01` | NEW-10, TRIP-04 | 无 SOC/容量/能耗/安全余量/可达性 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `ENE-A02` | NEW-11, TRIP-05 | 无补能需求/时间/费用/候选评分 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `ENE-A03` | TRIP-07 | 高德缺可用/功率/价格时无类型化未知/待确认 | 未知资费、空位、桩数或功率不上报为已知；未知充电凭据阻止选路 [来源与补能](contract.md) | 本轮已修复 | test_f1_close + test_f1_final | DSH | 真实供应商实测待授权 |
| audit/issue_backlog_mapping.md `ENE-A04` | TRIP-07, NEW-11 | live connector/min_available 接受但被忽略，提示不足 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `ENE-A05` | TRIP-06 | 无绕行/到达安全电量/偏好评分 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `ENE-A06` | TRIP-07, NEW-11 | 无接口兼容/营业/可靠状态 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `ENE-A07` | BIZ-04, TRIP-07 | 油价/枪位未知；mock 价格易被误解 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CIN-A01` | MEDIA-06 | 影院无经纬度，无法导航/停车/行程联动 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CIN-A02` | MEDIA-06, MEDIA-07 | 模拟锁座不持久/不幂等/不可取消 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CIN-A03` | MEDIA-06, TRIP-02 | 无开场时间与到达/晚餐/行程约束 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CIN-A04` | CAND-CIN-01 | 无设施/停车/交通/距离等真实信息 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CIN-A05` | MEDIA-07 | 票务必须明确模拟不交易；无 booking 状态契约 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `CIN-A06` | MEDIA-06, MEDIA-07 | 重复调用同座不会冲突/释放，语义不清 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `PAR-A01` | BIZ-07 | live 空位/营业/价格缺失未类型化 unknown | 未知资费、空位、桩数或功率不上报为已知；未知充电凭据阻止选路 [来源与补能](contract.md) | 已满足 | test_f1_close + test_f1_final | DSH | 真实供应商实测待授权 |
| audit/issue_backlog_mapping.md `PAR-A02` | BIZ-07, BIZ-04 | AMap cost→price_cny 按元/小时展示，语义可能错 | 未知资费、空位、桩数或功率不上报为已知；未知充电凭据阻止选路 [来源与补能](contract.md) | 已满足 | test_f1_close + test_f1_final | DSH | 真实供应商实测待授权 |
| audit/issue_backlog_mapping.md `PAR-A03` | BIZ-08 | 无建议 vs 真实预约/保留 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `PAR-A04` | BIZ-06 | 无与导航/餐饮/电影/行程联动 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `PAR-A05` | CAND-PAR-01 | 无费用上限/时长/充电/无障碍 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A01` | TRIP-01, TRIP-02 | 固定09:00出发；无用户出发/到达时间 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A02` | TRIP-03 | stops 全固定中间点，无顺序/可选约束 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A03` | TRIP-04, TRIP-05, NEW-10, NEW-11 | 无能源可达/安全余量/补能协同 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A04` | TRIP-07 | 无补能未知/不可用语义 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A05` | TRIP-08 | live 忽略 days，无跨午夜/多日 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A06` | TRIP-02 | 停留固定估算，无营业/天气/交通动态 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A07` | NEW-12, NEW-13, MAP-06 | 逐段串行路线，无缓存/matrix/失败替代/持续状态 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `TRIP-A08` | TRIP-06, NEW-12 | 无费用/时间偏好/候选/无解解释 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MAN-A01` | TRIP-09 | 无来源/版本/车型/生效日期/审核 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MAN-A02` | TRIP-10 | 字符命中，无同义/置信度/无法回答 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MAN-A03` | TRIP-11, CAR-14 | 无故障码/低电/充电诊断联动 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `MAN-A04` | CAND-MAN-01 | 无引用原文/章节/分块/权限 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `COM-A01` | CAND-CONTRACT-01 | `ToolResult` 无 observed_at/valid_until/unknowns | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `COM-A02` | CORE-05 | `Condition` 只天气，无时间/能源/任务 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `COM-A03` | NEW-10, NEW-11, NEW-12, NEW-13, CAND-CONTRACT-02 | 无 RouteLeg/EnergyEstimate/ChargingCandidate/JourneyPlan 类型 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `COM-A04` | NEW-01, NEW-04, NEW-07, SAFE-09 | 无 ScenarioEvent/Rule/Task/ActionPolicy/Confirmation 类型 | 会话快照含 Vehicle、独立 journey、任务及确认；扩展动作仍由后续工作包实现 [ScenarioHub](../../drivemind/core/scenarios.py) | 已满足 | 快照/刷新/场景回归 | Codex / ZCode | 无 F1 阻塞 |
| audit/issue_backlog_mapping.md `COM-A05` | SAFE-08, SAFE-09 | `Operation` 无 source/undoable，模拟事件与用户写难区分 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `COM-A06` | CAND-CONTRACT-02 | `BusinessItem.attributes` 只有标量，嵌套候选/未知原因缺类型 | 扩展字段或可验证的候选已提供；工具接线和完整业务验收由归属工作包完成 [候选契约](contract.md) | 契约已支持、业务待实现 | 分段、候选、状态和来源用例 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `COM-A07` | CAR-15 | 无初始 vehicle 读取接口，前端只能默认/首轮回包 | 会话快照含 Vehicle、独立 journey、任务及确认；扩展动作仍由后续工作包实现 [ScenarioHub](../../drivemind/core/scenarios.py) | 已满足 | 快照/刷新/场景回归 | Codex / ZCode | 无 F1 阻塞 |
| audit/issue_backlog_mapping.md `COM-A08` | NEW-09, ROB-09 | 无事件/任务持久化/恢复机制 | JSONL 检查点与会话游标已落地。跨进程恢复需身份与原子发布方案 [检查点](../../drivemind/core/scenarios.py) | 契约已支持、业务待实现 | 崩溃和幂等回归 | Codex / 总控 | 恢复方案审查 |
| audit/issue_backlog_mapping.md `COM-A09` | MEM-09, EVAL-14 | `Vehicle` 扩展会使 TurnResult/JSONL 变大，未分层注入 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `EVAL-A01` | EVAL-14 | A4 冻结10条全 base3，697.2/697.2/0.00% 不能测10域 | 采纳分层补充设计和双轨历史说明，保留旧冻结分数；不宣称新实测成绩 [决策](decisions.md) | 已满足 | 离线证据与设计查验 | DSH / 总控 | 真实实验待授权 |
| audit/issue_backlog_mapping.md `EVAL-A02` | CORE-01, EVAL-02 | m6-29 真实额外 music_search | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `EVAL-A03` | CORE-03, EVAL-03 | sem-04 旧期望 vs D-014 策略冲突 | 采纳分层补充设计和双轨历史说明，保留旧冻结分数；不宣称新实测成绩 [决策](decisions.md) | 已满足 | 离线证据与设计查验 | DSH / 总控 | 真实实验待授权 |
| audit/issue_backlog_mapping.md `EVAL-A04` | CORE-04, EVAL-03 | sem-06 实际顺序正确但冻结结构导致 failed | 采纳分层补充设计和双轨历史说明，保留旧冻结分数；不宣称新实测成绩 [决策](decisions.md) | 已满足 | 离线证据与设计查验 | DSH / 总控 | 真实实验待授权 |
| audit/issue_backlog_mapping.md `EVAL-A05` | EVAL-10 | A1 T0/T/T2/窗口未知，内部-47.49%不能称达标 | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `EVAL-A06` | EVAL-12 | A2 fault 分母容易混淆（5/5 vs 5/10 vs10/10） | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `EVAL-A07` | EVAL-15 | 旧 A5 Windows 全量未执行；Linux 10/10 不能替代 | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `EVAL-A08` | EVAL-20, COST-02, COST-03 | 历史费用/Token 摘录与报告不一致，0.56差异未全归因 | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `EVAL-A09` | EVAL-01, EVAL-20 | 旧矩阵把部分/内部证据写成 PASS（A4/A5/A1） | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
| audit/issue_backlog_mapping.md `EVAL-A10` | EVAL-13 | 旧 A3 内部时延 vs 浏览器/Windows 时延易混 | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `EVAL-A11` | EVAL-11, EVAL-14 | A2/A4 新增工具后 Token/选择准确率可能退化 | 保留历史差异，当前仅允许冻结证据和离线检查 [十域审计](attachments/dsh/audit/ten_domains.md) | 尚未验证 | 历史证据校验 | DSH | 缺真实环境或官方口径 |
| audit/issue_backlog_mapping.md `EVAL-A12` | EVAL-01, EVAL-20 | 旧账本/证据目录多副本，需 SHA/范围标注 | 保留原映射和优先级，按对应业务工作包办理 [十域审计](attachments/dsh/audit/ten_domains.md) | 后续阶段开发 | 按原审计复现 | DSH | 需后续业务授权 |
