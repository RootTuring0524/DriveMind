# Step2 R2 · 真实交互与L1闭环

2026-12-02 R2：负责人批准 S2-A0 最终验收及一次性并行授权。PR #13 受审 acbde5594f806ac1e4c3512960813252c21ca710，合并 527c6e5e9fd7f8211de95d00c16fc23c4897fafc，同SHA集成CI 46867999013 completed/success。0.3.0 公共契约按 gate SHA 冻结，现行 main/v1 0.2.0 与 Step1 Tag 不变。A0 accepted；其余13项 ready/authorized=true，按依赖执行，A4/C4最终联调仍须真实组件齐备。无逐项审批；每人一个业务PR，负责人集中审查合并。音乐授权待决、赛事业务Mock/真实LLM、BOOT风险及未知阈值保留；Step3未授权。

目标：真实LLM、三域、条件、多轮10、双向语音、结构化UI、正式评测；高德基础导航补能单独扩展。全部13项同时获授权。依赖以task_state为准，ready表示许可，不表示依赖已实测满足；独立fixture开发立即并行，最终集成不得伪造。A0完成，不重做。

|成员|任务|分支|
|---|---|---|
|A|A1–A4 真实模型、Runtime、记忆、装配|feature/step02-a-runtime|
|B|B1–B5 注册、车辆、真实出行、音乐、安全|feature/step02-b-tools-security|
|C|C1–C4 UI、ASR/TTS、评测、基线|feature/step02-c-ui-benchmark|

[A](A_REQUIREMENTS.md) · [B](B_REQUIREMENTS.md) · [C](C_REQUIREMENTS.md) · [集成](INTEGRATION.md) · [验收](ACCEPTANCE.md) · [契约冻结](A0_ACCEPTANCE.md)。

先 git fetch origin，核对 main 正式状态、自己的远端分支、集成发布基线及 CI。阅读 AGENTS.md、CURRENT_STEP/task_state、MASTER_SPEC、架构、评分、V2总体及本阶段计划/验收和三份需求。以集成分支冻结的 contracts/v2、contracts/generated/v2、contracts-v2.ts 和 CONTRACT_DRAFT.md 为唯一公共接口；冻结 gate 527c6e5e9fd7f8211de95d00c16fc23c4897fafc。不从仍运行 v1 的 main 切业务分支。保留 v1 原有行为，不修改冻结契约/生成物、其他成员源代码、共享锁/CI、正式状态，跨归属/契约变更先申请。真实API缺Key、语音设备或权限时记录明确阻塞，继续非阻塞任务，不伪造实测。live/contest/dev 服务端隔离，base3仅D01–03，step2_extension仅D01–05，未来D06–10未授权实现。不得自动降级、泄露密钥、绕过Guard。MusicProvider仅合成/合法授权本地，QQ/网易待决。所有成员保存命令、原始结果、失败、SHA、配置/数据集版本、个人PROGRESS/AI_LOG及报告。提交本人成果到指定分支，PR指向 integration/step-02，不自行合并/main/Tag/Step3。
