# Step 6 · 最终验收与交付
> V2.0 规划审核稿，2026-12-02。Step 1 已冻结；本文件不构成开发授权。所有候选任务尚未执行。

前置：S5冻结、证据及负责人交付范围批准。路线级任务，前阶段完成后再正式细化并批准。
|任务|归属|范围|
|---|---|---|
|S6-A1|A|干净Windows启动/麦克风|
|S6-A2|A|配置/doctor/兼容说明|
|S6-A3|A|最终集成与发布|
|S6-B1|B|授权隐私密钥安全审核|
|S6-B2|B|工具/Mock/服务完整性|
|S6-C1|C|无点击评测与复现|
|S6-C2|C|用户手册/技术报告/versions.md/MP4|
|S6-C3|C|产品验收与包检查|
## 验收
Windows实际启动、真实模型/语音/评测；BOOT风险按实证关闭或明确阻塞；ZIP≤200MB、MP4≤3min/300MB；requirements.txt及锁、README一键命令、空Key、排除node_modules/.venv/.git/模型权重/无权资源/私密日志。正式评测协议待确认项如实说明，保留证据及失败，main CI及负责人批准后Tag。
[评分矩阵](../../../docs/SCORING_MATRIX.md)；[路线及归属](../../ROADMAP_V2.md)。
## 授权与交付
仅负责人另行授权、更新 CURRENT_STEP/task_state/个人 CURRENT_TASK 后可启动；S2 首先只授权 A0，契约与 CI 验收后另行放行 A/B/C。独立分支、独立PR、证据审查、三方联调、干净检出、负责人批准main合并、main同SHA CI通过后冻结Tag；不得自行推进。共享配置/依赖/CI及跨归属修改先申请。
