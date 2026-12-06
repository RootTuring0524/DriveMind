# DriveMind V3 代码来源和审核记录

S2 授权基准为 `cfd79aa40b293d2d6d743b5b4b46293315163693`。本轮新增 V3 代码和移植调整由 Codex 完成。负责人实际人工审核待 S2 验收。

| 模块 | 来源与改动 | 理由和取舍 | 人工审核 |
| --- | --- | --- | --- |
| 中文语言判据 | SuperDeMan/cockpit-agent `25836a4f3a19526b8dc913dedf4866cbd505079b`。从 runtime 移植 clause_split、polarity、question_shape、reported_speech、deferred_condition、cntime 到 `drivemind/language/`。添加版权及出处头，包内 import 改为相对路径，保留逻辑。 | 用已测试的标准库判据分流复合、否定、转述和延后。完整上游执行器会引入 protobuf 和独立服务。 | 待审 |
| 状态、工具、会话和计划 | Codex 实现，参考旧 DriveMind Step 2 `99033b642e075810f36e3f574a9799646d6ef433` 的 state_store、scheduling 和 context。事务改为目标会话锁下先暂存后提交，失败影响显式依赖。 | 复用版本及回执语义，减少旧接口适配与全局失败中止。 | 待审 |
| 真实服务与评测 | Codex 实现，参考同一旧提交的 AMap 请求／解码、OpenAI-compatible usage 和 JSONL 评测。新增 DeepSeek 专用配置，区分注入、Mock 和外部请求。高德按明示城市查询。 | 用可控公开协议和同一 Runtime 建立最小闭环。云语音与地图渲染留给后续适配。 | 待审 |
| Vue 页面及结果卡 | Codex 实现，以旧 Step 2 `frontend/src/v2/ResultCard.vue` 的 Vue 单文件结构、来源显示和结果数据驱动卡片为改编依据。复用起点的 Vue/Vite 锁定工具链，按 V3 OpenAPI 生成新契约。 | 保留旧栈的可验证构建，缩小页面状态，避免引入 React HMI 及其 ONNX 资源。 | 待审 |
| Windows 安装与启动 | 延用旧 DriveMind 的 `scripts/setup.ps1` 与锁文件，新增 V3 启动脚本、健康检查和自动开浏览器，Linux 单端口可复现。 | 延续已知依赖版本。Windows 实机结果待验证。 | 待审 |

Cockpit Agent 源码按 Apache-2.0 使用，版权为 Copyright 2026 SuperdeMan。完整许可随代码保存在 [third_party/cockpit-agent/LICENSE](third_party/cockpit-agent/LICENSE)。只移植上述 Python 文件。

PR #21 专项修复由 Codex 实现结构化业务条目、扩展装配和服务端 UI 解析，并同步 CLI 与前端契约。未引入新的第三方源码或依赖。接口人工复验待负责人完成。

## S3–S5 阶段来源与真实人工参与记录(2026-12-06 归档)

| 模块 | 来源与改动 | 理由和取舍 | 人工审核 |
| --- | --- | --- | --- |
| S3 core/backend/frontend | Codex(core/契约/装配)、DSH(十域业务+评测)、ZCode(座舱页面/卡片/地图/WAV 语音),三专项 PR #22/#23/#24 合入。 | 按冻结契约并行开发,公共接口经负责人批准后统一。 | 负责人逐次 CI 审查并批准合并(PR #25/#26 回归修复) |
| S4 core/backend/frontend | PR #27/#29/#28:真实百炼 WebSocket 协议、真实餐饮/加油站、浏览器 WAV、代理白名单与超时配置。 | D-005..D-012 决策驱动;不重建系统。 | 负责人批准专项授权与逐次 CI |
| S5 evaluation/acceptance | DSH 评测口径修复+基线(PR #33);ZCode 前端验收+A5 端到端+交付素材(PR #32)。 | 冻结基线先于优化;失败线索归档不删除。 | 待负责人 PR 审核 |

### 负责人真实参与记录(仅列本人实际操作与决策,不含 AI 自审)

- 2026-12-05:批准 S1..S3 各阶段授权与 D-001..D-004 决策;批准 S3 三分支并行与合并顺序。
- 2026-12-05/06:批准 S4 专项授权及 D-005..D-008;在本地 `.env` 安全配置全部真实凭据(密钥未读取、未打印、未提交)。
- 2026-12-06:批准 D-009..D-012;**亲自**在 Windows 实机浏览器执行麦克风录音(「空调调到24。」→云 Paraformer 转写→快路径执行,账本 `input_source=transcript`);**亲自**试听 CosyVoice 云播报(确认可听,反馈音色机械)与 contest 浏览器合成播报(确认可听);批准 S4 Windows 验收证据归档(PR #30)。
- 2026-12-06:批准 S5 授权与 D-012(代理白名单维持两条);预算切片分配(DSH16/ZCode4/Codex0);**在 DSH 批量评测运行期间指示 ZCode 暂停付费调用**(并发协调);问询 contest「模拟」标注合规性(已说明:赛事要求业务 Mock,如实标注)。
- 待负责人完成:S5 分支 PR 审核、versions.md 各"待审"条目复核、最终打包批准与赛事提交。
