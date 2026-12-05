# S4 专项开发任务书
S3 三方集成及回归修复已经通过，源码基线 4fe4ad8f300da4387e40a6a18f0f089a128d43f0，CI 47537146454。三个新专项分支以包含本文件的同一提交为起点，不沿用旧功能分支。读 AGENTS.md、REQUIREMENTS.md、ARCHITECTURE.md、HANDOVER.md 和对应 S3 交接。以当前 S4 授权覆盖旧 S3 的阶段限制。优先能运行、能交付，不重新设计架构。

## A Codex：fix/v3-s4-core（云端）
负责公共配置与装配、核心路由、API/契约/生成类型、启动脚本、共享依赖锁、README 及自身测试。将正常产品默认 live/all10（测试明确 dev，赛事明确 contest，A4明确 base3/all10），核查默认变更不使自动测试实际出网；.env.example 保留空密钥与已确认模型配置提示。确保高德 JS 安全代理严格同源、固定上游及路径白名单，不泄漏 Web Key/安全码；如需增加路径须依据 ZCode 实际 SDK 网络证据，先提交决策而非开放任意代理。核对新餐饮/加油站工具与按需 schema、基础三域隔离、故障语义、账本、恢复、指代及契约生成。现有 requirements.lock.txt 已含 websockets，优先不新增依赖；DSH 如确需变更锁由 Codex 协调。将已有集成测试依赖的工具集合及夹具修改协调给对应所有者，不重复编辑其测试。必要的默认配置修复与全量 dev 回归；不调用付费 API，不修改 DSH 业务或 ZCode 页面。更新 handover/s4-core.md。

## B DSH：fix/v3-s4-backend（本地）
负责 drivemind/services 除 model.py、后端评测及其独立测试/fixture。修正 speech.py，保留 create_speech(settings) 与 async transcribe(audio,media_type)/synthesize(text) 公共协议；依据百炼实际官方文档实现 Paraformer 实时 WebSocket 的连接、鉴权、任务开始、PCM 音频发送、结束与最终转写、超时/关闭/错误；严格解析 WAV 不把容器头当 PCM，兼容格式可选 FFmpeg，缺少时明确415或文本降级。CosyVoice 用官方支持的真实协议返回音频字节及正确 MIME；核实模型、音色、区域、消息事件及终止流程，禁止伪造转写/音频。使用现有 websockets 或已锁依赖；新增依赖先协调。补齐 live 餐饮 POI 与加油站工具/结果及故障降级；保留充电站、稳定业务ID、真实/Mock来源，未返回字段保持未知；contest/dev 不联网获取业务数据。同步本方工具集合/评测回归，确保 A4 base3 不含新增域。用替身测试完整成功与异常协议，实际全量回归。负责人本地安全配置后按共享20元探测预算先少量验证 DeepSeek、高德天气/POI/路线、百炼 ASR/TTS，提供脱敏真实证据和账单，优先一次每类；如无可用凭据、无法核价或请求失败需进一步开销，报告而非盲试。S5 批量评测额外20元待最终集成后再执行，不在本轮直接跑 all paid。更新 handover/s4-backend.md。不要改核心公共文件或前端。

## C ZCode：fix/v3-s4-frontend（本地）
负责 frontend/src/v3（生成 contracts.ts 除外）、frontend/tests/v3、前端资源；与 Codex 协调共享启动配置。录音优先实际16kHz mono PCM16 WAV，必要时浏览器重采样与封装，正确 MIME/文件名、5MiB限制、取消/设备释放/权限/空录音；保留浏览器 ASR/文字降级、TTS播放停止和来源标识。高德 SDK 真实浏览器加载、代理、地图路线/POI、餐饮和补能卡片，记录必要网络请求路径和内容类型（不含密钥），缺失路径报给 Codex。保持界面稳定ID与真实排序、权威车控、异常反馈；保留全部13个既有E2E（含模拟404与真实dev配置降级），新增实际 WAV 编码测试和交互回归；使用 dev/fixture 先独立完成。Windows 实际启动与 Chromium 测试；真实地图可用本地凭据进行经协调的最少探测，但百炼新适配器需 DSH 完成并合并后再真实端到端验证，不能把当前旧适配器故障当新协议结论，不擅自合并其他分支。真实探测前与负责人核对剩余共享预算，不运行批量付费测试。更新 handover/s4-frontend.md。

## 协作与验收
三个 Agent 各自提交并推送专项分支，PR 目标 rebuild/v3；不自行合并、不修改 main、不提前进入 S5。涉及共享接口或无法确定事项先给负责人证据与选择；不受影响任务继续。保持既有 API，不建第二套后端。独立工作区、不同端口；本地 .env/账本不提交、不打印密钥、不发送给模型；真实配置和开发模型配置区分；CI 一律隔离 dev，不能依赖付费服务。全量 pytest、契约检查、前端构建、E2E 能跑则跑，记录实际未执行项。报告具体SHA、PR、CI、复现命令、失败、真实请求和费用、来源及人工审核状态。专项合并后再做完整 live 与 contest 量化，未知评分阈值不猜测。

## 已批准的核心补充修复（D-009 至 D-011）

沿用 `fix/v3-s4-core` 与 PR #27。统一模式超时和 DeepSeek thinking 开关及证据字段，核查可信 CA 与 Windows 启动，修复核心账本测试的 UTF-8 读取与契约换行检查。DSH 按 PR #29 交接维护高德适配器内预算，核心只提供共同的步骤上限。真实探测证据可查阅 PR #29，核心补充修复使用本地替身和显式 dev 回归。
