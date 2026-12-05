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
