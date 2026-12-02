# S2 A · 核心与契约
> R1 已发布：仅 S2-A0 已获授权；A1–A4 保持 blocked。以正式任务状态为准。

## A0（已单独授权，待开发验收）
以[正式专项任务书](A0_CONTRACT_TASK.md)为本轮唯一实施边界。
按[契约提案](../../../docs/V2_CONTRACT_PROPOSAL.md)定0.3.0候选、v1兼容/新v2、状态/错误、模式、模型用量、业务结果、UI、语音、评测协议。生成JSON Schema/OpenAPI/TS，fixture覆盖无工具、条件真/假、失败/拒绝、unknown/0 usage、列表、过期UI、故障/WS；严格校验与非法依赖测试。不得提前写业务或接真实API。A0 CI及负责人验收后才放行其余任务。
## A1
实际真实模型（千问首候选），真实工具调用/多轮结果反馈/普通回复/429超时错误及预算；记录每次messages/tools、call_id、attempt/success、真实usage、延迟。未知null且汇总不完整，不能0；普通日志脱敏，受控评测导出合成输入，不泄Key。至少实际单工具、跨域反馈、普通回复；本地HTTP替身非真实API。禁止自动换模型。
## A2
有界观察→决策→执行，保留v1语义；v2类型条件、依赖、步骤/调用/时间上限，条件假与失败区分；前步失败不使用缺失结果，既有成功保留，DENY不绕过，未知写入不重试。测试天气真/假/失败、非法计划零执行、跨域、普通回复、clarify/partial/版本过期。
## A3
同会话近期对话/事实及来源/角色/地点歌曲/任务/操作前后值，TTL及并发隔离；连续10轮跨域干扰后恢复实体参数，跨会话不得串。读取权威车辆状态，保存真实第10轮input；T0未知不宣称达标。S3再优化30轮。
## A4
A唯一装配bootstrap/API、B服务、C语音与评测端口；模式服务端隔离，网络不占车锁。实际LLM/地图/天气/语音/车控闭环、Windows真实安装启动；BOOT-RISK-01/02仅负责人依据实测关闭。与C4共同三方集成。
## 文件、命令、证据
A归属见[路线](../../ROADMAP_V2.md)，不改B/C实现；公共锁/CI先申请。执行 python -m scripts.contracts.validate_contracts、python -m pytest -q、pytest tests/contracts、python -m scripts.doctor --check-model（仅探测）；新增命令实际实现后记录。保留实际请求/结果/usage/失败/环境/SHA，A_REPORT、个人PROGRESS/AI_LOG、reports/tests/A/step02/。
## 授权与交付
仅负责人另行授权、更新 CURRENT_STEP/task_state/个人 CURRENT_TASK 后可启动；S2 首先只授权 A0，契约与 CI 验收后另行放行 A/B/C。独立分支、独立PR、证据审查、三方联调、干净检出、负责人批准main合并、main同SHA CI通过后冻结Tag；不得自行推进。共享配置/依赖/CI及跨归属修改先申请。

A1–A4 上述内容仅为后续需求，不得实施或预先装配。A0 未验收不得放行。
