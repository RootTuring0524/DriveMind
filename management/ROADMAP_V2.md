# V2.0 Step 2–6 总路线（历史基线）
> V2.0 规划审核稿，2026-12-02。Step 1 已冻结；本文件不构成开发授权。所有候选任务尚未执行。

|阶段|目标|任务组|候选Tag|
|---|---|---|---|
|[Step 2](steps/step_02/PLAN.md)|真实LLM、L1三域、基础地图、双向语音、评测入口|A0–4/B1–5/C1–4|v0.3.0-step02|
|[Step 3](steps/step_03/PLAN.md)|30轮稳态、检索、零调用、故障/UI|A1–4/B1–4/C1–4|v0.4.0-step03|
|[Step 4](steps/step_04/PLAN.md)|十域、完整高德、产品体验|A1–3/B1–5/C1–4|v0.5.0-step04|
|[Step 5](steps/step_05/PLAN.md)|全评分矩阵及六组对照|A1–3/B1–3/C1–4|v0.6.0-step05|
|[Step 6](steps/step_06/PLAN.md)|实机、最终验收和交付|A1–3/B1–2/C1–3|v1.0.0|
12月6日提交时间约束：建议12/2规划账户、12/3 S2联调、12/4 S3、12/5扩域评测、12/6交付；仅建议不保证。优先可运行、真实模型、评测入口、L1和量化L2，不能伪造验收或未经负责人降级。真实模型、Windows验证提前S2。音乐授权保留待决；contest固定Mock业务、真实LLM；dev确定性Mock。

归属：A=contracts、scripts/contracts、生成TS、backend agent/context/providers/api/observability/bootstrap/main/dependencies、对应测试；B=backend tools/security/simulator/services、mock_data、对应测试；C=frontend（生成类型除外）、backend/speech、benchmark、evaluation_adapter、scripts/evaluate.py、E2E/前端测试。A装配、B检索索引、C评测适配；各自报告/证据，正式状态和公共锁由负责人管理。Step3–6路线候选须前阶段完成后再正式发需求。评分见[矩阵](../docs/SCORING_MATRIX.md)。
## 授权与交付
仅负责人另行授权、更新 CURRENT_STEP/task_state/个人 CURRENT_TASK 后可启动；S2 首先只授权 A0，契约与 CI 验收后另行放行 A/B/C。独立分支、独立PR、证据审查、三方联调、干净检出、负责人批准main合并、main同SHA CI通过后冻结Tag；不得自行推进。共享配置/依赖/CI及跨归属修改先申请。


---

2026-12-03 更新：负责人批准 [V2.1 开源增强路线](ROADMAP_V2_1.md) 与 [Step 2X 独立实验](steps/step_02x/PLAN.md)。本历史规划的评分、既有阶段编号和正式验收门槛继续有效；与 V2.1 新增实验授权冲突时以 V2.1 和 main 正式状态为准。Step 3–6 不因此获得正式开发授权。
