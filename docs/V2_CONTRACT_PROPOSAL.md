# S2-A0 公共契约提案
> V2.0 候选契约（2026-12-02）。负责人已单独授权 S2-A0；其余任务未授权。以下不是已冻结契约，现行0.2.0仍有效。

候选0.3.0。现行0.2.0严格拒绝未知字段，旧v1首失败停止、成功必须有工具结果；不能简单加字段宣称兼容。建议保留v1八工具、形状与语义，新语义用/api/v2，A0提交兼容矩阵后决定。
|契约|拟升级及不变量|
|---|---|
|ToolSpec|domain_id、稳定工具ID、参数/结果schema、permission、side_effect及联网属性，服务端授权|
|Plan/ToolCall|唯一ID、顺序/依赖、类型条件、有界步骤及预算、服务端期望版本；拒绝循环/未定义依赖/任意表达式|
|ToolResult|typed车状态/天气/POI/路线/音乐/列表、错误、来源时间及实体ID，不伪造VehicleState|
|Outcome|实际尝试、成功/失败/拒绝、条件跳过/依赖失败；保留部分成功|
|Request/Response|会话ID、query、语音转写、UI revision、无工具正常回复、spoken_text及实际结果|
|Context|事实来源/角色/近期原文/实体/任务/前后状态/偏好/预算/隔离|
|UIContext|服务端结果集ID、view_id/revision、可见顺序、对象属性；不授予权限|
|ModelUsage|实际messages/tools schema、call_id、供应商、attempt、延迟、实际usage，轮次汇总及完整性；供应商报告的0与unknown区分，零调用以空账本为证|
|ServiceResult|provider、source、observed_at、fixture/cache标记、错误|
|Evaluation|query/session/隔离reset、域配置、回复、有序实际调用、input tokens/LLM次数/trace；故障仅受控实例|
|Speech/Event|音频限长、取消/转写/播放回执、独立媒体/UI版本；车状态权威WS版本不变|
A0获单独授权后交付Pydantic权威、生成JSON Schema/OpenAPI/TS及fixture：无工具、真/假条件、失败/拒绝、unknown/zero usage、列表、过期UI、故障/语音/WS。运行 python -m scripts.contracts.generate_schemas、generate_frontend_types、validate_contracts、pytest tests/contracts 和全量回归。命令完整模块前缀 scripts.contracts；新增命令实际实现后记录。A0不写业务、不接商业服务，B/C不得自行改生成物。负责人验收CI后另行放行业务。

实施边界与验收：[A0正式专项任务](../management/steps/step_02/A0_CONTRACT_TASK.md)。不得提前实现 v2 业务入口；OpenAPI 明确候选/已运行接口，不将尚未装配的接口伪装为可用。

## S2-A0 实施提案

[候选契约与 B/C 交接](../management/steps/step_02/CONTRACT_DRAFT.md) 记录具体字段、消费方式和 v1/v2 兼容矩阵。[候选夹具](../contracts/fixtures/v2/README.md) 与独立生成的 [JSON Schema](../contracts/generated/v2/contracts.schema.json)、[OpenAPI](../contracts/generated/v2/openapi.json) 及 [TypeScript](../frontend/src/types/generated/contracts-v2.ts) 一同提交专项验收。
