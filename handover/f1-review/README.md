# DriveMind V4 F1 候选审查

原始候选为 `bed94f278bfcc7438eb06c4d1fe8decbae4ccf03`，直接父提交为 `b32fcb3931aca8c7895ef780a9e629a1f3172e6c`。本目录由候选的后继提交归档。评审对象是原始候选及其证据，契约状态为草案。

## 材料索引

| 材料 | 文件 |
|---|---|
| 架构审计、公共契约、接口字段、单位、错误码、调用方式、DSH 与 ZCode 文件归属 | [F1 核心交接](../f1-core.md)、[Pydantic](../../drivemind/contracts_v4.py)、[生成的 TypeScript](../../frontend/src/v3/contracts.ts) |
| 原始候选完整文件清单 | [files.tsv](files.tsv) |
| F0 与 F1 全量 Python | [F0 602 通过](logs/pytest-baseline.txt)、[F1 654 通过](logs/pytest-candidate.txt) |
| Python 首次失败及后续结果 | [缺少拒绝记录 trace](logs/pytest-first-failure.txt)、[场景重跑 23 通过](logs/pytest-scenarios-rerun.txt)、[策略与网关 25 通过](logs/pytest-policy-gateway.txt) |
| Chromium | [回环地址被离线包装器误拦](logs/chromium-first-failure.txt)、[修正包装器后 34 通过](logs/chromium-rerun.txt)、[候选 34 通过](logs/chromium-candidate.txt) |
| 生成契约、TS 和前端构建 | [契约一致性](logs/contract.txt)、[TS 类型检查](logs/typecheck.txt)、[Vite 构建](logs/vite-build.txt) |
| HTTP 场景和 A3 原始指标 | [模拟场景回执](receipts/http-scenario.json)、[A3 运行日志](logs/a3-run.txt)、[A3 JSON 原始指标](receipts/a3-metrics.json) |
| 复杂语句审查补测 | [F1-R03 离线结果](receipts/r03-offline.json) |

日志替换了本地绝对路径和临时工作目录，并清理行尾空白。JSON 回执使用自造数据和一次性模拟标识，保留原始输出。契约一致性和单独的 TS 类型检查在上传时对原始候选重新执行。Python 原始失败发生在本地开发过程。场景拒绝记录加入 trace 后回归通过。Chromium 失败归因于临时测试环境，修订允许 `127.0.0.1` 后原测试原样通过。A3 离线结果为 partial，22 项本地断言通过，12 项高频均零模型调用，衔接准确率仍为 null。所有运行服务接口费用为 0 元。

## 总控裁决

| 编号 | 实测或源码依据 | 可选方案和影响 |
|---|---|---|
| F1-R01 副驾权限 | 旧版普通轮次允许以副驾身份设置模拟主驾温度并撤销。新增场景仅接受 `owner=driver`，会话令牌证明会话访问权限，乘员身份仍为模拟。见 [旧版兼容测试](../../tests/v3/test_core_s5_regressions.py#L43)、[场景注册约束](../../drivemind/core/scenarios.py#L199)、[模式与权限测试](../../tests/v3/test_f1_scenarios.py#L127)。 | 保留历史兼容可维持冻结断言，依赖调用者如实标注模拟乘员。统一禁止副驾修改主驾区能更早收紧权限，但会改变旧语义。建议在界面和状态契约明确座位分区并定义可信身份来源后，由总控决定迁移策略。影响 V3、V4、座舱和冻结评测。 |
| F1-R02 持久化与重启 | 任务和去重键随会话驻留内存，追加日志留下脱敏证据。重启不恢复会话令牌，旧命令拒绝执行。写盘失败测试确认权威状态未发布。见 [事务和证据写入](../../drivemind/core/scenarios.py#L123)、[并发及重启](../../tests/v3/test_f1_scenarios.py#L180)、[日志失败回滚](../../tests/v3/test_f1_scenarios.py#L197)。 | 当前进程边界简单，重启后需重新创建任务，不能靠日志推断跨进程已提交状态。事务存储能恢复任务与去重，但需要统一定义事务、认证以及保留期限。若以后启用恢复，建议先保留会话恢复并使既有确认失效，任何写入须重新授权。影响任务中心、数据留存和单进程部署前提。 |
| F1-R03 复杂自然语言写入 | 同一离线规划替身提出查天气并调温，两条含义等价的组合指令只有本地语法能解析的那条完成调温。另一条查询成功并返回 `permission_denied`，车辆版本为 0。见 [实测对照](receipts/r03-offline.json)、[写权限入口](../../drivemind/core/runtime.py#L161)、[签名比较](../../drivemind/core/policy.py#L25)、[相关防误写回归](../../tests/v3/test_f1_policy_gateway.py#L119)。 | 继续保守拒绝可维持授权边界，部分合法表达会漏执行。扩大确定性文法可改善覆盖，需防止误匹配并保留条件和依赖。逐动作确认可覆盖文法以外的提案，但需绑定准确参数、条件、版本与短期限，并增加交互。建议先纳入确定性同义语料和确认交互的设计审查。影响组合控制、V3 兼容性、评测覆盖和 ZCode 提示。 |

## 审查索引

| 审查点 | 源码与验证 |
|---|---|
| 用户、主动与评测共用 Executor | HTTP 调用 [Runtime.turn](../../drivemind/api.py#L162)，[CLI](../../drivemind/evaluate.py#L133) 和 [Python adapter](../../evaluation_adapter/adapter.py#L91) 也调用该方法。场景用 [ScenarioHub.control](../../drivemind/core/scenarios.py#L265) 与普通轮次共用 [Executor](../../drivemind/core/executor.py#L21) 和同一把会话锁，见[并发串行测试](../../tests/v3/test_f1_scenarios.py#L211)。 |
| 确认绑定 | [ActionConfirmation](../../drivemind/contracts_v4.py#L119) 包含会话、任务、所有者、事件、序列、版本、具体动作及过期时间。调用方只提交确认 ID 和任务版本，服务端选取绑定参数并执行前后复检。见[权限和版本](../../tests/v3/test_f1_scenarios.py#L127)、[确认失效](../../tests/v3/test_f1_scenarios.py#L150)、[处理器执行中到期](../../tests/v3/test_f1_scenarios.py#L252)。 |
| 去重、并发、回滚 | [重复事件及请求](../../tests/v3/test_f1_scenarios.py#L70)、[并发确认与重启](../../tests/v3/test_f1_scenarios.py#L180)、[证据写入失败](../../tests/v3/test_f1_scenarios.py#L197)、[任务取消](../../tests/v3/test_f1_scenarios.py#L236)、[只读工具写入被拒](../../tests/v3/test_f1_policy_gateway.py#L126)。 |
| V4 模式和访问控制 | [HTTP 同源、Host、dev 和请求大小检查](../../drivemind/api.py#L123)，[令牌独立绑定](../../drivemind/core/scenarios.py#L105)。运行服务应绑定回环地址，Host 检查只约束请求主机名。见[模式和访问测试](../../tests/v3/test_f1_scenarios.py#L127)。 |
| 旧 API、快路径与上下文 | [V3 路由](../../drivemind/api.py#L162)、[快路径和同说话人历史](../../tests/v3/test_core_s5_regressions.py#L37)、[目录扩展与 UI 指代](../../tests/v3/test_core_s3_routing.py#L40)。冻结数据及旧预期保留，基线测试和浏览器结果见上表。 |
| Model Gateway | [配置校验](../../drivemind/contracts_v4.py#L231)、[供应商地址与密钥绑定、禁重定向及响应验证](../../drivemind/services/model.py#L88)、[用量汇总](../../drivemind/services/model.py#L201)。使用实际响应 usage 字段和 outbound 标记，缺失计数保留 null。见[模拟传输测试](../../tests/v3/test_f1_policy_gateway.py#L41)和[失败响应的 usage 回归](../../tests/v3/test_core_s3_routing.py#L119)。 |

DSH 和 ZCode 的完整接口反馈待收集。收到后逐条对照 Pydantic 与生成类型，核对请求响应、缺省值、来源标记、版本失效及现有消费者。影响公共字段、状态机或权限的反馈交总控审查。
