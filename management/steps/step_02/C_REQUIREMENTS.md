# S2 C · 座舱、双向语音、评测
> V2.0 规划审核稿，2026-12-02。Step 1 已冻结；本文件不构成开发授权。所有候选任务尚未执行。

## C1
A生成类型；同页对话/工具卡片/车状态，地图和快捷车控、天气/POI/路线/歌曲；1440×900和1280×720，统一视觉、真实状态/来源/错误/partial/loading，保留双标签WS及重连。live按授权地图，contest合成图。
## C2
真实麦克风→转写→可编辑取消→同Runtime→口语播报。授权、录制指示、低置信度、权限拒绝、超时、文字备选、停止打断、避免回声、音频限长；不默认保存录音。云语音后端代理，A装配，Key不进浏览器。Windows真实ASR/TTS闭环，fixture不算实测。ASR产品必做，TTS为M5。
## C3（最高优先）
同Runtime的CLI/HTTP无点击入口；A装配HTTP，B/A隔离故障。输入query/session/profile/domain_profile、受控初态和fault；输出reply、实际有序工具/参数/结果（跳过单列）、真实input_tokens/llm_calls/usage_complete/trace/latency。聚合所有调用尝试，unknown非0；独立工具失败/模型超时/报错，reset隔离不得影响live。JSONL/退出码、原始记录和实际命令；候选 python -m evaluation_adapter.entrypoint --profile contest，由A0定稿，不冒充已实现。
## C4
保留Step1 25案例/6浏览器；新增自然语言留出、冷/闷/口干、条件真/假/失败、跨域顺序、普通回复、连续10轮及隔离、实际语音、故障/来源/权限、旧相对温度和WS关闭。保存真实LLM+固定Mock的base3基线、任务/配置/模型hash、用量；S4同共同集对照。真实浏览器、fixture分列，30分散轮非30连续。先独立模块后实际装配，保留失败。
## 文件、命令、证据
C归属见[路线](../../ROADMAP_V2.md)，生成TS及API归A。npm --prefix frontend run build、npm --prefix frontend run test:e2e（先安装Chromium）、python -m pytest -q、python -m scripts.contracts.validate_contracts。新增命令实现后记录。C_REPORT、PROGRESS/AI_LOG、reports/tests/C/step02/及reports/benchmark/raw/step02/，原始JSON/环境/SHA/截图，敏感证据受控。
## 授权与交付
仅负责人另行授权、更新 CURRENT_STEP/task_state/个人 CURRENT_TASK 后可启动；S2 首先只授权 A0，契约与 CI 验收后另行放行 A/B/C。独立分支、独立PR、证据审查、三方联调、干净检出、负责人批准main合并、main同SHA CI通过后冻结Tag；不得自行推进。共享配置/依赖/CI及跨归属修改先申请。
