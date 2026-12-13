# DriveMind F2/F3 核心候选

启用门槛依据管理提交 `689ca94814fab08773be05c1415ffb6a7820953e`。PR #44 合并 SHA 为 `d52dfc0b7719b20bce80ba6c29c702e7ea207add`，合并 CI 49075540575 和管理提交 CI 49076149231 均成功，三条远端业务分支起始 SHA 一致。本轮使用 feature/v4-core。原 205 池、冻结输入与历史评分保持。

## 已接入的行为

- 音乐偏好记忆与播放分别处理。复合请求能完整独立解析、且模型提出未请求的搜索时，用确定性计划完成原动作，并记录实际计划和原模型提案。明确歌曲搜索、模糊独立从句及 UI 指代继续走各自规划。冻结 m6-29 用原测试输入和合成规划器复测，只有 music_playback 被实际调用。
- 统一轮次截止时间累计锁等待、有限目录扩容规划、工具调用。单调用仍有上限，轮次到期不会启动后续工具。已完成的授权副作用符合现有逐步骤提交语义。同步磁盘和同步 Python 工作无法被异步计时中断。到期前尚未获取会话锁时返回 504，不接纳或缓存请求。
- 只读结果引用必须显式声明 prerequisites，要求单一结构化地点、有可信来源且未过期。服务端填充实际参数和已有条目上下文，控制写入不得使用结果引用。扩展写工具必须声明 Actor、字段及驻车策略，驻车观测由唯一 ScenarioHub 读取并在执行前后检查。旧车控权限兼容保留。
- 场景预览支持中文驻车、低电量、条件天气、带时区的 ISO 时间区间和绝对/相对温控。预览只产生可检查的 ScenarioRule。经旧认证规则入口明确保存才注册。新编辑/删除使用任务版本、会话 ID、请求 ID，编辑清除旧确认且保留已有拒绝冷却。历史请求重试不会恢复删掉的规则。
- 时间循环检查既有遥测和服务端发布的事实，按会话锁求值。可基于已验证的天气工具结果、DSH 发布且仍有效的已选行程、当前会话任务完成、语音健康触发候选。未知、缓存、降级、过期或不满足驻车前置条件时拒绝触发。事实变更在原 ActionConfirmation 执行前及执行结束时复检。无后台模型、天气或语音探测。缺少正式实时天气有效期的真实天气不会喂给场景判断。
- 会话令牌下的显式偏好保存、读取和删除独立于操作，按当前模拟座位分区。每个模型规划仅使用当前座位的偏好字段。它不会赋予执行权限、不会跨进程存储，现行模拟身份不等同于真实乘员认证。
- Model Gateway 流式限制规划响应为 256 KiB，拒绝重复 JSON 字段，保持实际状态、外部调用及用量的分别统计。超限体截断时用量保持未知。原供应商和程序内批准的兼容配置绑定不变。
- 证据脱敏同时保留 UUID 与 SHA-256 的结构化关联，且先清除配置密钥。保留原始证据，没有重新运行真实服务。

## 提请协调的公共接口增量

以下是本 PR 的可测试候选接口，待 DSH、ZCode 与总控审阅后再消费。冻结已有字段和请求保持兼容。

| 接入面 | 契约和用法 | 对口 |
|---|---|---|
| `POST /api/v4/rules/preview` | 认证令牌与既有 TurnRequest。需要所属 session_id 和模拟主驾，响应既有 ScenarioRule。仅预览，保存仍由 `POST /api/v4/rules`。 | ZCode 驻车任务编辑 UI |
| `POST /api/v4/rules/change` | RuleChange 的 session_id、task_id、version、request_id、action。replace 携带同 rule_id、同 owner 的 replacement。delete 移除规则和待确认项。响应既有 ScenarioSnapshot。 | ZCode 任务中心与稳定 ID |
| `GET /api/v4/preferences`、`POST /api/v4/preferences` | 会话令牌，明确选择模拟座位。GET 返回该座位。POST save 整体替换，clear 删除。当前可保存 music_genre、comfort_temperature_c，未设置为 null。 | ZCode 设置界面 |
| ScenarioRule 所用 Predicate | 增加 weather_observed、journey_ready、task_completed、speech_health。具体事实来源见 ScenarioHub.assess。工具发布事实与动作执行仍走原状态/Executor。 | DSH 有效时间与行程发布，ZCode 渲染和解释 |
| 只读地点引用 | 在地点工具对应的 ID 字段传 `{"$result":{"step_id":"lookup","field":"item_id"}}` 且 requires 含 lookup。唯一有效地点由后端注入。 | DSH 领域验证 |
| Registry.WriteAccess | 新工具提供 ActionPolicy、模拟座位白名单与驻车要求。调用方仍需要确定性 grant 或经审查的许可路径，模型不可注册权限。 | DSH 分区工具和回滚 |

## 需总控裁决的恢复边界

内存状态和持久化 JSONL 均继续保留。当前 checkpoint 写入先于运行态发布，崩溃在二者之间会留下可审计但可能未完成的记录。建议第一阶段只恢复经过验证的计划、观察事实和暂停态任务，开启新会话能力并重新取得所有写入确认。优点是能恢复上下文且不重放，代价是用户需重新确认。完整的自动任务恢复需要持久身份、帧完整性/提交标记、崩溃注入验证与保留期限，影响 Session、ScenarioHub、DriveGuard 和 Windows 部署。旧令牌和旧确认在当前实现中跨进程失效。

待续包括任意业务动作与条件、真实 DSH/ZCode 联调、跨轮动态重规划、进行中的普通轮次显式取消 API、全会话回收策略、身份持久化与长期偏好、运行时多进程、专用提醒策略及前端安全中心。未执行真实服务、Windows 或官方评分。

[BACKLOG 逐条处理](backlog.md) · [测试记录](checks.md)
