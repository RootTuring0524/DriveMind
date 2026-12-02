# Step2 R2 · B 完整任务书

2026-12-02 R2：负责人批准 S2-A0 最终验收及一次性并行授权。PR #13 受审 acbde5594f806ac1e4c3512960813252c21ca710，合并 527c6e5e9fd7f8211de95d00c16fc23c4897fafc，同SHA集成CI 46867999013 completed/success。0.3.0 公共契约按 gate SHA 冻结，现行 main/v1 0.2.0 与 Step1 Tag 不变。A0 accepted；其余13项 ready/authorized=true，按依赖执行，A4/C4最终联调仍须真实组件齐备。无逐项审批；每人一个业务PR，负责人集中审查合并。音乐授权待决、赛事业务Mock/真实LLM、BOOT风险及未知阈值保留；Step3未授权。

先 git fetch origin，核对 main 正式状态、自己的远端分支、集成发布基线及 CI。阅读 AGENTS.md、CURRENT_STEP/task_state、MASTER_SPEC、架构、评分、V2总体及本阶段计划/验收和三份需求。以集成分支冻结的 contracts/v2、contracts/generated/v2、contracts-v2.ts 和 CONTRACT_DRAFT.md 为唯一公共接口；冻结 gate 527c6e5e9fd7f8211de95d00c16fc23c4897fafc。不从仍运行 v1 的 main 切业务分支。保留 v1 原有行为，不修改冻结契约/生成物、其他成员源代码、共享锁/CI、正式状态，跨归属/契约变更先申请。真实API缺Key、语音设备或权限时记录明确阻塞，继续非阻塞任务，不伪造实测。live/contest/dev 服务端隔离，base3仅D01–03，step2_extension仅D01–05，未来D06–10未授权实现。不得自动降级、泄露密钥、绕过Guard。MusicProvider仅合成/合法授权本地，QQ/网易待决。所有成员保存命令、原始结果、失败、SHA、配置/数据集版本、个人PROGRESS/AI_LOG及报告。提交本人成果到指定分支，PR指向 integration/step-02，不自行合并/main/Tag/Step3。

## S2-B1 注册与结果
基于冻结29工具目录按实际能力注册D01车控/D02信息/D03娱乐，step2_extension D04/05；未来域及未授权工具不暴露。严格参数、权限、typed result/provenance、确定性筛选/排序，不由模型计算。原八工具/v1兼容。
## S2-B2 模拟车辆
实现空调开关、座舱除湿、风挡除雾独立状态，权威VehicleSnapshot/stream_id/version、初始化/重连/历史；统一DriveGuard，同锁复检权限/当前版本/候选结果、原子提交，失败不写。保留行驶限制、原八工具及相对温度，未知写入不盲重试。
## S2-B3 高德/天气
MapProvider/WeatherProvider和固定Mock，真实授权高德地址/POI解析及歧义、同会话授权定位/手填起点，餐饮/商店/医院/加油/充电、天气、驾车路线和实际距离/ETA；GCJ-02、WGS84转化、稳定ID及来源时间。路线geometry可空、分段与真实交通观测，不能假画；按距离/ETA排序，区分直线/驾车。处理429/超时/空结果/无路径，未知余量价格不杜撰。实测无密钥/私人位置。
## S2-B4 娱乐
MusicProvider搜索歌名/歌手、歌单，合成或有权音频句柄，实际播放器选曲/播放/暂停/上下一首；MusicDispatch pending 与实际MusicPlayerReceipt分开，验证session/player/command/playback/track/sequence/revision，状态以回执为准。与C共同接通实际音频。QQ/网易授权待决，不逆向/盗链/抓取，不擅自选真实替代。
## S2-B5 安全/故障
可信Registry与Guard，固定HTTPS供应商、Host/DNS/重定向/SSRF/超时/限流、严格权限与来源，外部文本无指令权，禁止网络占车锁。contest/dev业务不出网，故障仅隔离沙盒、live禁注入。独立工具失败、只读有限重试、未知写入禁止重试。测试拒绝/失败不写、先前成功保留、伪造UI无权限、跨模式拦截。
B归属backend/tools,security,simulator,services、mock_data和所属测试；A负责公共API装配，C负责播放器前端。

## 验收与交付
保留已冻结349 Pytest（189旧+160契约）、6浏览器、25/25 Step1 Mock核心行为；新增真实功能与反例测试。运行 python -m pytest -q、python -m scripts.contracts.validate_contracts、npm --prefix frontend run build、npm --prefix frontend run test:e2e 及原Mock评测实际命令，记录退出码、真实日志、环境、SHA和dirty；适用项独立运行，最终三方全量。记录真实AI参与、人工审核和修正理由供versions.md；不伪造结果。
个人交付 B_REPORT.md、reports/tests/B/step02/（C另含reports/benchmark/raw/step02/），一份本人PR。
