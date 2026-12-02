# Step 2 R1 · 真实交互与L1闭环
> R1 已正式发布（2026-12-02）：仅 S2-A0 获授权；其余13项锁定。Step1 已冻结。所有功能仍待实现；实际授权以 CURRENT_STEP/task_state/个人 CURRENT_TASK 为准。

基线 v0.2.0-step01；开工核对main及CI。目标：真实模型、基础三域、条件执行、10轮、真实ASR/TTS、结构化UI及评测；高德基础导航/补能独立扩展配置先实测，base3仅三域。音乐授权待决。
|任务|负责人|范围|依赖|
|---|---|---|---|
|S2-A0|A|0.3.0契约提案、v1兼容、生成/fixture|负责人已发布，仅A0|
|S2-A1|A|真实模型、多轮反馈、账本|A0|
|S2-A2|A|条件、普通回复、结果/错误|A0/A1接口；B实际结果|
|S2-A3|A|10轮记忆/预算|A0/A1/A2接口|
|S2-A4|A|装配、API、Windows最小实测|A1–3/B/C独立成果|
|S2-B1|B|三域注册及typed结果|A0|
|S2-B2|B|空调开关/除湿、安全|A0/B1|
|S2-B3|B|高德/天气/路线/补能/Mock|A0/B1|
|S2-B4|B|音乐协议/Mock/授权调查|A0/B1；live另批|
|S2-B5|B|网络安全、故障注入|A0/B1–4|
|S2-C1|C|新版座舱及结果卡片|A0；A/B实际装配|
|S2-C2|C|ASR/TTS及麦克风|A0；A API装配|
|S2-C3|C|正式评测适配器|A0；A/B故障与账本|
|S2-C4|C|L1、真实三域基线、E2E|A/B/C真实装配|
独立可用冻结fixture但不能冒充真实；A4/C4先提交独立可用模块→A装配→C全量评测→共同验收，避免依赖死锁。详见[A](A_REQUIREMENTS.md)、[B](B_REQUIREMENTS.md)、[C](C_REQUIREMENTS.md)、[集成](INTEGRATION.md)、[验收](ACCEPTANCE.md)。
## 授权与交付
仅负责人另行授权、更新 CURRENT_STEP/task_state/个人 CURRENT_TASK 后可启动；S2 首先只授权 A0，契约与 CI 验收后另行放行 A/B/C。独立分支、独立PR、证据审查、三方联调、干净检出、负责人批准main合并、main同SHA CI通过后冻结Tag；不得自行推进。共享配置/依赖/CI及跨归属修改先申请。

## 本轮正式授权
2026-12-02 负责人已明确授权 S2-A0 公共契约专项；PR #12 合并提交 272ded547e60ed1a9b20c240f46a020679a900e5，同 SHA main CI 46845461211 completed/success。仅 A0 ready/authorized=true，其余13项 blocked/authorized=false。候选契约0.3.0尚未冻结，当前0.2.0和 Step1 Tag 不变。音乐授权 pending_decision；contest 固定 Mock 业务/真实模型；真实模型/Windows遗留不关闭。负责人以本次管理发布 SHA 建立 integration/step-02、feature/step02-a-contracts；禁止创建其他开发分支或提前放行。A0通过独立验收、PR及集成CI后仍需负责人明确批准并行开发。
详见[A0专项任务](A0_CONTRACT_TASK.md)。
