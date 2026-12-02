# Step2 R2 · C 完整任务书

2026-12-02 R2：负责人批准 S2-A0 最终验收及一次性并行授权。PR #13 受审 acbde5594f806ac1e4c3512960813252c21ca710，合并 527c6e5e9fd7f8211de95d00c16fc23c4897fafc，同SHA集成CI 46867999013 completed/success。0.3.0 公共契约按 gate SHA 冻结，现行 main/v1 0.2.0 与 Step1 Tag 不变。A0 accepted；其余13项 ready/authorized=true，按依赖执行，A4/C4最终联调仍须真实组件齐备。无逐项审批；每人一个业务PR，负责人集中审查合并。音乐授权待决、赛事业务Mock/真实LLM、BOOT风险及未知阈值保留；Step3未授权。

先 git fetch origin，核对 main 正式状态、自己的远端分支、集成发布基线及 CI。阅读 AGENTS.md、CURRENT_STEP/task_state、MASTER_SPEC、架构、评分、V2总体及本阶段计划/验收和三份需求。以集成分支冻结的 contracts/v2、contracts/generated/v2、contracts-v2.ts 和 CONTRACT_DRAFT.md 为唯一公共接口；冻结 gate 527c6e5e9fd7f8211de95d00c16fc23c4897fafc。不从仍运行 v1 的 main 切业务分支。保留 v1 原有行为，不修改冻结契约/生成物、其他成员源代码、共享锁/CI、正式状态，跨归属/契约变更先申请。真实API缺Key、语音设备或权限时记录明确阻塞，继续非阻塞任务，不伪造实测。live/contest/dev 服务端隔离，base3仅D01–03，step2_extension仅D01–05，未来D06–10未授权实现。不得自动降级、泄露密钥、绕过Guard。MusicProvider仅合成/合法授权本地，QQ/网易待决。所有成员保存命令、原始结果、失败、SHA、配置/数据集版本、个人PROGRESS/AI_LOG及报告。提交本人成果到指定分支，PR指向 integration/step-02，不自行合并/main/Tag/Step3。

## S2-C1 产品座舱
以生成v2 TS为准，统一视觉、1440×900/1280×720、同页对话/工具结果/权威车状态，地图、天气、POI、路线、音乐及快捷控制。真实来源/时间、loading/empty/error/deny/partial/stale；live按许可地图，contest合成图。路线缺geometry不假画，处理WS重连/stream+version、双标签、媒体独立revision。UI result_set/view/revision/实体ID消费，过期澄清。实际音频回执确认播放，TTS独立。
## S2-C2 双向语音
真实麦克风采集、授权/录制状态、转写可编辑取消、低置信度/权限拒绝/超时文字替代，同Runtime请求；实际短口语TTS、停止打断、防回声、音频5MiB/30s限长、不默认留存。云语音后端代理，A装配API，Key不进浏览器。Windows真实ASR/TTS闭环，fixture不算实机。
## S2-C3 正式评测入口（优先）
同Runtime CLI/HTTP协议，A装配HTTP，B/A工具/模型故障。实现 python -m evaluation_adapter.entrypoint --profile contest，JSONL/退出码，query/session/reset隔离、域配置、reply/实际有序调用及参数结果、跳过单列、真实input/output tokens/llm_calls/usage_complete/trace/latency；逐物理调用汇总unknown非0，独立tool_failure/model_timeout/model_error，live禁注入。禁止替身Runtime或人工点击。
## S2-C4 L1与基线
自然语言留出、冷闷口干、跨域顺序、条件真/假/失败、无工具、连续10轮和隔离、真实语音、来源/权限、旧相对温度及WS回归。保存真实LLM+固定Mock的base3任务集/模型配置/hash/实际usage，S4共同任务对照。独立组件及fixture先交付，A4装配后实际三方E2E/评测，已授权无需二次子任务审批；真实与fixture分列，不把分散轮次当连续。
C归属frontend（生成物除外）、backend/speech、evaluation_adapter、benchmark、scripts/evaluate.py及E2E。A负责HTTP装配。

## 验收与交付
保留已冻结349 Pytest（189旧+160契约）、6浏览器、25/25 Step1 Mock核心行为；新增真实功能与反例测试。运行 python -m pytest -q、python -m scripts.contracts.validate_contracts、npm --prefix frontend run build、npm --prefix frontend run test:e2e 及原Mock评测实际命令，记录退出码、真实日志、环境、SHA和dirty；适用项独立运行，最终三方全量。记录真实AI参与、人工审核和修正理由供versions.md；不伪造结果。
个人交付 C_REPORT.md、reports/tests/C/step02/（C另含reports/benchmark/raw/step02/），一份本人PR。
