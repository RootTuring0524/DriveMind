# 核心 BACKLOG 逐项状态

“保持”表示仅保留原行为及其回归。全部结果仅是本候选的开发证据。

| 编号 | 工作包 | 状态 | 实际行为及余项 | 代码或证据 |
|---|---|---|---|---|
| CORE-01 | W01 | 本轮实现 | 规则保留纯偏好但抑制额外搜索，冻结 m6-29 离线合成规划复现 | runtime / language |
| CORE-02 | W01 | 部分 | 保留否定、转述、歧义边界，场景自然语言解析覆盖受支持句式 | rule_language |
| CORE-03 | W01 | 保留 | sem-04 原记录和安全澄清保持，离线单列 | semantic-cases |
| CORE-04 | W01 | 保留 | sem-06 仍用冻结预期，标注工具顺序编码差异，未付费重测 | semantic-cases |
| CORE-05 | W01 | 部分 | 场景时间、SOC、天气、行程、任务及服务谓词，普通轮次仍保留旧天气条件 | contracts_v4 / scenarios |
| CORE-06 | W01 | 部分 | 显式依赖的只读地点引用，未加任意跨域值的表述 | result_refs / executor |
| CORE-07 | W01 | 部分 | 版本化场景编辑取消，任意复合任务目标重规划待做 | rule_changes / scenarios |
| CORE-08 | W01 | 本轮实现 | 总截止覆盖锁等待、规划及工具，保留每调用限制 | runtime / executor |
| CORE-09 | W01 | 部分 | 限重试、实时模型故障完整本地回退，未扩自动修复 | runtime |
| CORE-10 | W01 | 部分 | 增加前置地点不明、轮次到期和驻车原因 | runtime |
| PATH-01 | W02 | 通过本地回归 | A3 高频 12/12 零模型调用 | metrics/a3.json |
| PATH-02 | W02 | 部分 | 结构化规则语言，普通高频口语广泛扩展待做 | rule_language |
| PATH-03 | W02 | 已说明 | slow 表示处理路径，调用次数使用 Usage | README |
| PATH-04 | W02 | 保持 | 原否定和条件基线回归通过 | pytest |
| PATH-05 | W02 | 未完成 | 新增车控确定性快路径，本候选未验证该增量 | 原 BACKLOG |
| PATH-06 | W02 | 部分 | 支持完整可本地解析组合，任意十域的独立应答待做 | runtime |
| PATH-07 | W02 | 未完成 | 新旧浏览器端到端时延对照，本候选未验证该增量 | 原 BACKLOG |
| SAFE-01 | W03 | 本轮实现 | 新 WriteAccess 注册白名单 | registry |
| SAFE-02 | W03 | 本轮实现 | 独立许可与驻车条件 | executor |
| SAFE-03 | W03 | 保持 | 实际写入前确认绑定保持 | confirmations / scenarios |
| SAFE-04 | W03 | 本轮实现 | 提案执行前及完成后复检事实 | scenarios / executor |
| SAFE-05 | W03 | 本轮实现 | 仅只读工具可用结构化结果参数，偏好不授予动作 | result_refs / runtime |
| SAFE-06 | W03 | 部分 | 新扩展可表述允许乘员及字段；实际分区工具由 DSH 接入 | registry |
| SAFE-07 | W03 | 保持并扩展 | 新增规则变更重试和版本冲突 | scenarios |
| SAFE-08 | W03 | 保持 | 无第二执行器 | executor / scenarios |
| SAFE-09 | W03 | 部分 | 新增原计划与生效计划、定时 trace、证据摘要保护 | runtime / scenarios / ledger |
| SAFE-10 | W03 | 部分 | 会话令牌与原资源上限，长期回收机制待做 | scenario_api |
| SAFE-11 | W03 | 本轮回归 | 不合法前置、驻车、乘员、旧任务确认和请求去重离线验证 | test_v4_core_development.py |
| SAFE-12 | W03 | 未完成 | 安全中心可视化（ZCode协作），本候选未验证该增量 | 原 BACKLOG |
| MEM-01 | W07 | 保持 | 原近期与相关历史回归 | memory.py |
| MEM-02 | W07 | 本轮实现 | 备忘与实际调度拆开 | language / runtime |
| MEM-03 | W07 | 待裁决 | 只保存于已授权的当前会话，跨进程身份未获批 | preferences |
| MEM-04 | W07 | 部分 | 模拟座位隔离，不等同真实身份隔离 | preferences |
| MEM-05 | W07 | 本轮实现 | 显式保存读取清除 | scenario_api |
| MEM-06 | W07 | 部分 | 偏好、观测、任务及控制状态分别存储 | state |
| MEM-07 | W07 | 未完成 | 时效与矛盾处理，本候选未验证该增量 | 原 BACKLOG |
| MEM-08 | W07 | 未完成 | 任务指代及召回，本候选未验证该增量 | 原 BACKLOG |
| MEM-09 | W07 | 保持 | 原有界上下文，只附当前座位两项偏好 | runtime |
| MEM-10 | W07 | 未完成 | 会话上限、过期与重置，本候选未验证该增量 | 原 BACKLOG |
| LLM-01 | W06 | 保持 | 统一的规划请求入口 | model |
| LLM-02 | W06 | 保持 | 受信程序配置 pin 地址保留，未开放运行时供应商设置 | model |
| LLM-03 | W06 | 保持 | 环境密钥引用，不透传配置密钥 | model |
| LLM-04 | W06 | 保持 | DeepSeek 原地址和默认供应商，模拟 transport 测试 | model |
| LLM-05 | W06 | 保持 | 原兼容网关和配置绑定通过回归 | test_f1_policy_gateway.py |
| LLM-06 | W06 | 本轮实现 | 响应上限、重复键、超时、实际用量未知时 null | model |
| LLM-07 | W06 | 未完成 | 能力检测及结构化兼容，本候选未验证该增量 | 原 BACKLOG |
| LLM-08 | W06 | 本轮说明 | 见环境变量和操作边界，无自动探测 | README / checks |
| LLM-09 | W06 | 未完成 | 管理端模型配置（ZCode协作），本候选未验证该增量 | 原 BACKLOG |
| LLM-10 | W06 | 保持 | 默认供应商未变，互不转发密钥仍由程序配置绑定检查 | model |
| ROB-01 | W02 | 本地验证 | 回环浏览器和全量无真实 API；Windows 物理断网待验 | checks |
| ROB-02 | W02 | 未完成 | 常见十域离线规则（DSH协作），本候选未验证该增量 | 原 BACKLOG |
| ROB-03 | W02 | 本轮实现 | 区分全轮、模型、工具错误与回退 | runtime / executor |
| ROB-04 | W02 | 本轮实现 | 总截止和一次目录重规划 | runtime |
| ROB-05 | W02 | 未完成 | 服务恢复重连（三方），本候选未验证该增量 | 原 BACKLOG |
| ROB-06 | W02 | 部分 | 天气和引用有效期 gate，供应商字段仍待领域实现 | scenarios / result_refs |
| ROB-07 | W02 | 部分 | 规则编辑删除及确认重复防御，普通轮次的显式取消待做 | scenarios |
| ROB-08 | W02 | 未完成 | 长时运行内存测试，本候选未验证该增量 | 原 BACKLOG |
| ROB-09 | W02 | 保持 | 权威快照、游标和刷新测试保持 | test_f1_cockpit |
| ROB-10 | W02 | 保持 | HTTP 模拟遥测仅 dev，其他注入待设计 | scenario_api |
| NEW-01 | W10 | 部分 | 原遥测事件加服务器事实条件，不发布任意来源事件 | contracts_v4 |
| NEW-02 | W10 | 保持 | 模拟遥测入口不变 | scenario_api |
| NEW-03 | W10 | 本轮实现 | 基于来源、时效的确定性条件 | scenarios |
| NEW-04 | W11 | 部分 | 受支持中文条件语法与时区输入，自由表达尚未覆盖 | rule_language |
| NEW-05 | W11 | 本轮实现 | 无写入预览和显式保存 | scenario_api |
| NEW-06 | W11 | 本轮实现 | 保存、停启、编辑、删除保留本地证据 | rule_changes / scenarios |
| NEW-07 | W11 | 本轮实现 | 既有生命周期及版本化编辑 | scenarios |
| NEW-08 | W11 | 本轮实现 | 定时和事实变更评估，时效/结束失效 | scenarios |
| NEW-09 | W11 | 部分 | 过程内去重、重启拒绝旧授权，跨进程安全恢复需裁决 | scenarios |
| NEW-14 | W13 | 部分 | 现有通知合同及拒绝冷却保留，更细优先级策略待做 | scenarios |
| NEW-15 | W13 | 部分 | 驻车才可建议带车控的动作，ZCode 正式行车交互待做 | scenarios / executor |
| NEW-16 | W13 | 保持 | 拒绝后抑制；编辑保留既有冷却 | scenarios |
| NEW-17 | W13 | 本轮实现 | 时钟触发与操作记审计日志，真实时延 | scenarios / ledger |
| NEW-18 | W07 | 未完成 | 长期偏好（W07），本候选未验证该增量 | 原 BACKLOG |
| NEW-19 | W07 | 未完成 | 多乘员冲突与偏好（W07），本候选未验证该增量 | 原 BACKLOG |
