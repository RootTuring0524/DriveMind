# Step 2 R2 · 成员 C 交付报告

- 2026-12-02。C 授权分支起点 `10ebcc76e56326a66f1bab4e179c3e7fa229730a`，运行集成基线 `dbaf55edf6f526b815a6d2576b001683c9a08f4a`，验证的实现提交 `bce18cfce12e645ca0cbb3c69ea856285bf3c34d`。冻结契约 0.3.0，gate `527c6e5e9fd7f8211de95d00c16fc23c4897fafc`。[集成基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46888280844)
- 提交指向 `integration/step-02`。独立模块和可执行联调证据供审查，真实服务集中验收仍待进行。正式阶段状态、冻结公共契约、A/B 源码及共享 CI、锁文件无改动。

| 任务 | 实现与实际证据 |
| --- | --- |
| C1 座舱 | `/v2` 在同页提供会话、来源/时效、执行步骤、地图坐标及权威车况。路线使用服务返回的几何，缺失时显示摘要。测试通过真实 v2 HTTP、WS、双标签版本和相对指代。音乐目录在该用例用 fixture，选曲、取音频、Chromium 播放和暂停、服务回执均为实际操作。[1440×900](../../../reports/tests/C/step02/cockpit-1440.png) · [1280×720](../../../reports/tests/C/step02/cockpit-1280.png) |
| C2 语音 | 浏览器录音、编辑转写、取消、权限及错误回退，服务端测量音频大小和时长后调用 OpenAI ASR。浏览器中文本机 TTS 独立回执，提供停止和打断。虚拟麦克风验证实际产生 WebM 字节及转写编辑后进入真实 Runtime。云 ASR 使用 HTTP 替身验证协议。实际联网 ASR、Windows 麦克风及中文播报未验证。[装配交接](../../requests/changes/S2-C-SPEECH-ASSEMBLY.md) |
| C3 评测 | 无点击 JSONL CLI 复用 A 的 v2 HTTP 和 Runtime。隔离 reset、实际调用顺序及三类故障已执行。未报告 Token 为 `null`，未发生物理调用的直接相对温度或模型故障注入为 0。预期故障行产生退出 1。[原始 JSONL](../../../reports/benchmark/raw/step02/probe-results.jsonl) |
| C4 L1 / base3 | 固定任务集 16 个场景，含连续十轮及独立会话、留出自然语言、隐式冷/闷/口干、三域顺序、条件、权限。条件真/假/失败另用明确标记的模型计划 fixture 驱动真实 B 工具。真实 UI/虚拟语音证据在浏览器日志。dev 7/16，9 项失败主要为现有确定性模型未生成自然语言、跨域和条件计划；真实模型 contest 未运行，退出 2。数据集及固定业务版本由 SHA-256 固定。[dev 逐轮](../../../reports/benchmark/raw/step02/base3-dev.jsonl) · [contest 配置状态](../../../reports/benchmark/raw/step02/base3-contest.jsonl) |

## 回归

- Linux、Python 3.12、Node 24、Chromium 156。全量 **555 Pytest**，含 C 专项 11 项。公共契约校验、前端类型检查及生产构建通过。[原始日志](../../../reports/tests/C/step02/regression.txt)
- **10 Playwright 通过**。原 4 项真实和 2 项 fixture 保留，新增 1 项真实 HTTP/WS、1 项混合音乐测试和 2 项语音 fixture。测试首轮报错及修正后的原始输出已归档。[通过日志](../../../reports/tests/C/step02/browser.txt) · [首轮虚拟麦克风失败](../../../reports/tests/C/step02/browser-virtual-fixture-first.txt)
- Step 1 内部 Mock **25/25**。Step 2 CLI 的三类故障为预期失败，保留非零退出码。[评测日志](../../../reports/tests/C/step02/evaluation.txt)
- 真实授权高德业务、真实 LLM 与真实 Token 的 base3、Windows ASR/TTS 实机和正式装配留待负责人集中验收。商业音乐授权、赛事正式评测协议与阈值沿用既有遗留。

本轮代码及证据由 AI 辅助完成，人工审核尚未发生。没有为 Mock 失败调整自然语言及条件能力门槛。最终分支及 PR CI 以 GitHub 实际状态为准。

## 2026-12-03 · PR #17 集中审查修复

成员 A 按负责人临时授权在既有 C 分支完成专项，受审起点 `612f7bedb5aca3cf7b315c6519dd9000f83e007d`，保持集成基线 `dbaf55edf6f526b815a6d2576b001683c9a08f4a`。本地证据对应干净代码提交 `fc2cd814e2c188bf7c9c14c0913d0b48aa4009f6`。[PR #17](https://github.com/RootTuring0524/DriveMind/pull/17)

| 审查项 | 专项交付 |
| --- | --- |
| 地图 | Live 高德 JS API 2.0 加载、同源安全代理配置、精确域名白名单、服务端 POI 和真实路线几何、视野适配、缺配置和失效提示。Contest 继续固定 Mock Canvas。Live 前端阻止 fixture 路线和地点渲染。 |
| 语音 | 独立配置 OpenAI ASR、DashScope Paraformer ASR、CosyVoice TTS 和本机 TTS。实现 FFmpeg 转换、协议/错误解析、边界校验、取消释放。用供应商替身和 Chromium 合成音频验证实际播放与浏览器事件。 |
| 语音安全 | 服务端基于受信任务登记接受会话内播放回执，校验时间、顺序和终态；阻止未登记、跨会话、重放。转写取消与迟到结果竞争有回归。录音仅在请求处理中使用。A4 仍需绑定正式身份并在 Runtime 发出播报前登记。独立申请受权 MP3 交付 API，保留冻结响应字段。 |
| WS 和音乐 | 识别实时连接中的权威流切换，拒绝旧流及落后快照。断线时停止本地音频、清除待确认状态，新连接重新绑定并同步。历史曲目单列为历史，播放需本地实际操作和匹配的 B 回执。 |
| L1 与验收 | dev 复跑为 7/16，仍是原 9 项失败。固定 16 项数据集、判定标准及原失败 JSONL 均保留。提供无密钥模板、Windows/FFmpeg 安装、实际语音测试和正式 base3 命令。 |

全量 **569 Pytest**、**15 Playwright**、**25 项 C 专项**、**23 项 A+B 接口复测**、前端类型检查/生产构建及冻结契约一致性通过。Step 1 内部 Mock **25/25**。保留首轮真实失败和修正证据。锁定依赖、A/B 源码、Stage 状态与 0.3.0 公共契约保持原样。[日志与原始评测](../../../reports/tests/C/step02/review/README.md)

本轮无授权真实凭据，也无 Windows 实机。真实 LLM contest/base3、高德 JS 底图及 Web 服务、云 ASR/TTS、Windows 实际麦克风/播放、正式三方授权与装配仍需集中验收。A4 需落地播报登记、二进制入口和高德代理，工作台上的录音转写路径可独立验证。商业音乐授权继续待决。[A4 交接](../../requests/changes/S2-C-SPEECH-ASSEMBLY.md) · [集中验收手册](C_ACCEPTANCE_RUNBOOK.md)

## 2026-12-03 · dev 座舱未执行提示

负责人专项授权，集成基线 `fe7e4e197acff94fb08e24d55d5c99cdc0d15641`，代码验证提交 `599888e1b57db7679d332935eaa938b47ee23cce`。正式 dev 座舱的天气、路线和音乐快捷操作在缺少对应成功工具回执时，面板显示具体未执行提示。普通对话和车辆工具仍按原响应展示。Runtime、公共契约及固定评测数据保持原样。

在正式入口复现了三个原始问题，新增浏览器用例在旧构建上按预期失败。修复后 **581 Pytest、17 Chromium** 通过，前端构建及契约校验通过。Step 1 Mock **25/25**，base3 dev **7/16**，原 9 项失败及逐轮原因一致。[命令、日志与前后截图](../../../reports/tests/C/step02/dev-execution-feedback/README.md)
