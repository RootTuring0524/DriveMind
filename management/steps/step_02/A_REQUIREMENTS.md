# Step2 R2 · A 完整任务书

2026-12-02 R2：负责人批准 S2-A0 最终验收及一次性并行授权。PR #13 受审 acbde5594f806ac1e4c3512960813252c21ca710，合并 527c6e5e9fd7f8211de95d00c16fc23c4897fafc，同SHA集成CI 46867999013 completed/success。0.3.0 公共契约按 gate SHA 冻结，现行 main/v1 0.2.0 与 Step1 Tag 不变。A0 accepted；其余13项 ready/authorized=true，按依赖执行，A4/C4最终联调仍须真实组件齐备。无逐项审批；每人一个业务PR，负责人集中审查合并。音乐授权待决、赛事业务Mock/真实LLM、BOOT风险及未知阈值保留；Step3未授权。

先 git fetch origin，核对 main 正式状态、自己的远端分支、集成发布基线及 CI。阅读 AGENTS.md、CURRENT_STEP/task_state、MASTER_SPEC、架构、评分、V2总体及本阶段计划/验收和三份需求。以集成分支冻结的 contracts/v2、contracts/generated/v2、contracts-v2.ts 和 CONTRACT_DRAFT.md 为唯一公共接口；冻结 gate 527c6e5e9fd7f8211de95d00c16fc23c4897fafc。不从仍运行 v1 的 main 切业务分支。保留 v1 原有行为，不修改冻结契约/生成物、其他成员源代码、共享锁/CI、正式状态，跨归属/契约变更先申请。真实API缺Key、语音设备或权限时记录明确阻塞，继续非阻塞任务，不伪造实测。live/contest/dev 服务端隔离，base3仅D01–03，step2_extension仅D01–05，未来D06–10未授权实现。不得自动降级、泄露密钥、绕过Guard。MusicProvider仅合成/合法授权本地，QQ/网易待决。所有成员保存命令、原始结果、失败、SHA、配置/数据集版本、个人PROGRESS/AI_LOG及报告。提交本人成果到指定分支，PR指向 integration/step-02，不自行合并/main/Tag/Step3。

## S2-A1 真实模型及账本
至少一个实际授权商业模型（千问优先，OpenAI兼容配置），正常对话、真实tool calling、多轮反馈，超时/429/错误与有界预算。逐物理调用记录实际messages/tools、call_id/invocation_id/attempt、实际input/output tokens、耗时和成功状态；供应商0原样保留，unknown=null，不估算冒充；仅合成/明确脱敏评测证据导出。独立模拟HTTP仅协议测试，不代替真实调用。
## S2-A2 Runtime与执行
实现v2有界observe/decide/act、依赖及天气条件真/假/失败、地点歧义澄清、普通无工具、部分成功与拒绝。尊重冻结ExecutionReport首失败/拒绝停止语义，真实工具结果后再反馈；不得重试未知写入或绕过DENY。10步/工具上限及实际截止时间。播放派发pending不宣称已播放。相对温度服务端绑定stream/version。模型仅提案，不写状态。
## S2-A3 记忆
近期对话、事实及来源/说话人、实体、任务、操作前后值、偏好与UI结果引用；隔离会话、并发/TTL/预算；连续10轮有效跨域记忆、真实第10轮input及失败记录。T0未给定，不宣布达标。
## S2-A4 系统装配
A独占backend API/bootstrap/依赖、模型/上下文/agent/observability及所属测试。先基于冻结Protocol/fixture完成适配与端口，真实B/C合并后同步integration完成v2 HTTP/WS、模型、服务、语音及评测同Runtime装配。模式服务端控制、故障隔离、网络/音频不占车锁。真实Windows安装启动、真实LLM/地图/天气/语音/车控最小闭环；缺实机如实保留。A4独立端口与最终联调均已授权，不等待另一次子任务批准；最终验收待B/C真实组件。

## 验收与交付
保留已冻结349 Pytest（189旧+160契约）、6浏览器、25/25 Step1 Mock核心行为；新增真实功能与反例测试。运行 python -m pytest -q、python -m scripts.contracts.validate_contracts、npm --prefix frontend run build、npm --prefix frontend run test:e2e 及原Mock评测实际命令，记录退出码、真实日志、环境、SHA和dirty；适用项独立运行，最终三方全量。记录真实AI参与、人工审核和修正理由供versions.md；不伪造结果。
个人交付 A_REPORT.md、reports/tests/A/step02/（C另含reports/benchmark/raw/step02/），一份本人PR。
