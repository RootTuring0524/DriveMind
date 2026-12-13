# 核心 BACKLOG 第二轮状态

继承第一轮逐项记录。下表的已接入、已验证和待联调均指已归档证据的范围。

| 编号 | 工作包 | 状态 | 实际行为及余项 | 代码或证据 |
|---|---|---|---|---|
| CORE-01 | W01 | 本轮实现 | 规则保留纯偏好但抑制额外搜索，冻结 m6-29 离线合成规划复现 | runtime / language |
| CORE-02 | W01 | 部分 | 新增明示行程修改和任务查询，歧义要求稳定 ID。自由复合指代仍需语义评测 | runtime / journey_change |
| CORE-03 | W01 | 保留 | sem-04 原记录和安全澄清保持，离线单列 | semantic-cases |
| CORE-04 | W01 | 保留 | sem-06 仍用冻结预期，标注工具顺序编码差异，未付费重测 | semantic-cases |
| CORE-05 | W01 | 已接入 | 场景支持能源、路线、时间、任务成功/失败、服务与组合事实；普通 Plan 保持冻结天气条件 | contracts_v4 / scenarios |
| CORE-06 | W01 | 已接入 | 显式依赖且唯一地点，真实结果需双层供应商、时标和新鲜期。各域提供方接线待核 | result_refs / executor |
| CORE-07 | W01 | 部分 | 普通轮次及确认续程取消。现有行程支持跨轮修订及受控发布，DSH 自动重算待接 | runtime / journey_change |
| CORE-08 | W01 | 本轮实现 | 总截止覆盖锁等待、规划及工具，保留每调用限制 | runtime / executor |
| CORE-09 | W01 | 部分 | 维持一次目录扩容，兼容模型可解单一完整围栏；错误回退，无盲目重试 | model / runtime |
| CORE-10 | W01 | 已扩展 | 取消回执明确已完成步骤及实际提交动作；任务查询状态结构化 | runtime |
| PATH-01 | W02 | 通过本地回归 | A3 高频 12/12 零模型调用 | metrics/a3.json |
| PATH-02 | W02 | 部分 | 新场景、任务查询与可信扩展快路已离线覆盖，开放口语仍走慢速 | rule_language / runtime |
| PATH-03 | W02 | 已说明 | slow 表示处理路径，调用次数使用 Usage | README |
| PATH-04 | W02 | 保持 | 原否定和条件基线回归通过 | pytest |
| PATH-05 | W02 | 核心已接入 | Tool.fast_match 识别交给可信确定性注册，权限校验复用；正式分区工具由 DSH 接入 | registry / executor |
| PATH-06 | W02 | 部分 | 统一执行器保留独立步骤，跨轮行程修改已接；完整生产多域联调待做 | runtime / executor |
| PATH-07 | W02 | 未完成 | 本轮有 A3 和 Chromium 分开指标，暂无新旧同机跨栈时延对照 | checks |
| SAFE-01 | W03 | 本轮实现 | 新 WriteAccess 注册白名单 | registry |
| SAFE-02 | W03 | 本轮实现 | 独立许可与驻车条件 | executor |
| SAFE-03 | W03 | 保持 | 实际写入前确认绑定保持 | confirmations / scenarios |
| SAFE-04 | W03 | 本轮实现 | 提案执行前及完成后复检事实 | scenarios / executor |
| SAFE-05 | W03 | 本轮实现 | 仅只读工具可用结构化结果参数，偏好不授予动作 | result_refs / runtime |
| SAFE-06 | W03 | 核心已接入 | 分区 fast_match 的乘员权限和驻车断言已测，真实业务工具待接 | registry / test_v4_core_orchestration.py |
| SAFE-07 | W03 | 已扩展 | 请求取消、重复确认、任务版本、归档乐观锁和双进程恢复隔离 | runtime / scenarios / profile_store |
| SAFE-08 | W03 | 保持 | 无第二执行器 | executor / scenarios |
| SAFE-09 | W03 | 已扩展 | 有界执行轨迹按归档准备/正式提交/未知区分。历史源保留原时标 | profile_store / recovery.md |
| SAFE-10 | W03 | 已扩展 | 本地能力、模拟座位隔离、会话过期和安全关闭/撤销；无真实身份认证 | profile_store / scenarios |
| SAFE-11 | W03 | 已验证 | 并发确认、跨会话拒绝、磁盘失败、损坏、重启旧令牌/确认及调度任务异常 | test_v4_core_recovery.py / test_v4_core_orchestration.py |
| SAFE-12 | W03 | 待前端 | 技术状态及快照接口可用，安全中心可视化交给 ZCode | interfaces |
| MEM-01 | W07 | 保持 | 原近期与相关历史回归 | memory.py |
| MEM-02 | W07 | 本轮实现 | 备忘与实际调度拆开 | language / runtime |
| MEM-03 | W07 | 已验证 | 显式保存并跨进程重新绑定本地能力 | profile_store / test_v4_core_recovery.py |
| MEM-04 | W07 | 已验证 | 每个已登记会话绑定单一模拟乘员；另一座位用独立会话和能力 | scenarios / test_v4_core_recovery.py |
| MEM-05 | W07 | 已验证 | 显式保存/修改/清除，撤销档案能力关闭当前会话 | scenario_api / profile_store |
| MEM-06 | W07 | 已扩展 | 归档、偏好、指令、当前事实和执行授权分开 | profile_store / model |
| MEM-07 | W07 | 部分 | 偏好保留时间检查及当前明确请求优先。复杂偏好冲突归并留待 UI 与策略联调 | scenarios / model |
| MEM-08 | W07 | 已接入 | 按稳定 ID、唯一提示文本或最新唯一任务召回。行程 ID 修订；复杂自由指代待测 | runtime / journey_change |
| MEM-09 | W07 | 保持 | 原有界上下文，只附当前座位两项偏好 | runtime |
| MEM-10 | W07 | 已验证 | 30 分钟闲置会话回收、同会话显式关闭。归档读写独立 | scenarios / test_v4_core_orchestration.py |
| LLM-01 | W06 | 保持 | 统一的规划请求入口 | model |
| LLM-02 | W06 | 保持 | 受信程序配置 pin 地址保留，未开放运行时供应商设置 | model |
| LLM-03 | W06 | 保持 | 环境密钥引用，不透传配置密钥 | model |
| LLM-04 | W06 | 保持 | DeepSeek 原地址和默认供应商，模拟 transport 测试 | model |
| LLM-05 | W06 | 保持 | 原兼容网关和配置绑定通过回归 | test_f1_policy_gateway.py |
| LLM-06 | W06 | 本轮实现 | 响应上限、重复键、超时、实际用量未知时 null | model |
| LLM-07 | W06 | 部分 | 非 JSON 兼容配置支持单一围栏修正；声明能力只读，真实探测未授权 | model / scenario_api |
| LLM-08 | W06 | 本轮说明 | 见环境变量和操作边界，无自动探测 | README / checks |
| LLM-09 | W06 | 待联调 | 当前配置/能力只读且脱敏；管理端配置写入口未开放 | scenario_api / interfaces |
| LLM-10 | W06 | 保持 | 默认供应商未变，互不转发密钥仍由程序配置绑定检查 | model |
| ROB-01 | W02 | 本地验证 | 回环浏览器和全量无真实 API；Windows 物理断网待验 | checks |
| ROB-02 | W02 | 未完成 | 常见十域离线规则（DSH协作），本候选未验证该增量 | 原 BACKLOG |
| ROB-03 | W02 | 本轮实现 | 区分全轮、模型、工具错误与回退 | runtime / executor |
| ROB-04 | W02 | 本轮实现 | 总截止和一次目录重规划 | runtime |
| ROB-05 | W02 | 部分 | 会话归档恢复、舱内快照与服务健康读取。实际供应商重连和界面接线待验 | scenario_api / interfaces |
| ROB-06 | W02 | 已收紧 | 业务事实严格来源、版本与有效期，真实地点需提供方及双层时效 | result_refs / scenarios |
| ROB-07 | W02 | 已验证 | 覆盖锁、规划、工具、待确认、确认续程及已提交动作保留 | turn_control / runtime / test_v4_core_orchestration.py |
| ROB-08 | W02 | 部分 | 队列与档案有界、闲置回收及定时单任务失败隔离。长时浸泡及 Windows 待验 | scenarios / profile_store |
| ROB-09 | W02 | 保持 | 权威快照、游标和刷新测试保持 | test_f1_cockpit |
| ROB-10 | W02 | 保持 | HTTP 模拟遥测仅 dev，其他注入待设计 | scenario_api |
| NEW-01 | W10 | 已接入 | 受信领域事实新增停车、导航和能源，尚待 DSH 实际服务接线 | ScenarioHub.publish_fact |
| NEW-02 | W10 | 保持 | 模拟遥测入口不变 | scenario_api |
| NEW-03 | W10 | 已验证 | 拒绝过期和跨版本证据，确定性事实评估及顺序/去重 | scenarios / test_v4_core_orchestration.py |
| NEW-04 | W11 | 部分 | 中文定界语法支持提醒、时间、事件、多条件及许可动作；结构化入口支持更多组合 | rule_language / contracts_v4 |
| NEW-05 | W11 | 已扩展 | 预览无写入，验证注册动作后显式保存 | scenario_api / scenarios |
| NEW-06 | W11 | 已扩展 | 规则替换、暂停恢复和删除仍绑定版本，恢复态不能通过编辑绕过重新启用 | scenarios |
| NEW-07 | W11 | 已扩展 | 支持只读/写入分级、多步骤及暂停后续任务、失败与过期 | scenarios |
| NEW-08 | W11 | 已扩展 | 到时、领域业务事实及任务状态触发；重复提醒、失效和单任务隔离 | scenarios |
| NEW-09 | W11 | 已验证 | 独立子进程恢复、替换前后强退、重新授权、不回放旧写入及令牌 | profile_store / test_v4_core_recovery.py |
| NEW-14 | W13 | 已扩展 | 提醒 TTL、读/忽略、合并、边沿触发、低干扰及来源证据 | contracts_v4 / scenarios |
| NEW-15 | W13 | 核心已接入 | 不确定或行驶自动提醒上限 low，写计划要求驻车；座舱行车交互待接 | scenarios / interfaces |
| NEW-16 | W13 | 已扩展 | 现有拒绝冷却继续，提醒可忽略并抑制同类通知至有效期 | scenarios |
| NEW-17 | W13 | 已扩展 | 源事实标识及调度迹线，归档同步提交证据 | scenarios / profile_store |
| NEW-18 | W07 | 已验证 | 本地授权长期偏好可清除、撤销或跨进程恢复 | profile_store |
| NEW-19 | W07 | 部分 | 模拟乘员各自授权和档案，复杂同座冲突策略与真实身份待定 | interfaces |
