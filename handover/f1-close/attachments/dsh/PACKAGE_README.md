# DriveMind V4.0 · F1 DSH 审查包

- 阶段：F1 最终材料整理、契约协同、零费用补充验证
- 管理基线：`b32fcb3931aca8c7895ef780a9e629a1f3172e6c`
- Codex F1 候选：`7cfe7ac2357792190dda9071c5baa73d1cb434a3`（PR #44，未合并）
- 唯一 V3 产品基线：`e19aeb0bd088c17b5ded6de7d6e859c25617cbb9`
- 本包生成时间：2026-12-13（Asia/Shanghai）
- 内容：F1 业务审计、车辆/能源/主动场景设计、评测方案、A4-expanded 设计、87→205 映射、
  PR #44 契约反馈、独立零费用验证证据、算法原型及实际测试日志。
- 性质：**内部准备材料，不是官方评分；不代表 F2/F3 业务已实现。**

## 已实际执行

- 602 项原有 Python 测试：通过（writable V3/V4 source copy；日志见 `evidence/v4-baseline-pytest.log`）。
- 30 项独立能源/行程算法测试：通过（`evidence/offline-algorithm-pytest.log`）。
- PR #44 候选独立 Python 测试：
  - Windows 默认 locale：651 passed / 3 failed（失败均为测试 `Path.read_text()` 用 GBK 读取 UTF-8 的编码问题）；
  - UTF-8 模式：654 passed / 1 warning（`evidence/pr44-pytest-utf8.txt`）。
- PR #44 契约边界 probe：见 `evidence/pr44-contract-probe.json`。
- 未调用 DeepSeek/高德/百炼，未探测余额/充值/换供应商；未修改产品/契约/冻结数据/远端分支/PR。

## 包含/排除

- 包含：此前 20 份准备文件、全部实际日志/图表/算法、87→205 映射、A4-expanded 设计、
  PR44 最终契约反馈与 probe。
- 排除：真实密钥、`.env`、私人配置、候选源码/仓库构建产物、无关文件。
- 文件完整清单与 SHA256 见 `FILE_MANIFEST.txt` / `SHA256SUMS.txt`（这两个文件本身不在自身清单内）。

## 关键阅读顺序

1. `README.md`（F1 总索引与结论）
2. `audit/ten_domains.md`、`audit/issue_register.md`、`audit/issue_backlog_mapping.md`
3. `design/vehicle_state.md`、`design/energy_journey.md`、`design/proactive_scenarios.md`
4. `contract/pr44_final_feedback.md`（Codex 可直接使用）
5. `eval/historical_regression.md`、`eval/a4_expanded_design.md`、`eval/v4_evaluation_design.md`
6. `algorithm/`、`evidence/`
7. `plan/risks_decisions.md`、`F1_PROGRESS.md`

## 待决事项（简）

A4-expanded 是否采纳、sem-04 评分口径、sem-06 双轨、Vehicle/Telemetry 权威关系、
初始车辆状态接口、事件/任务持久化、高德未知充电候选策略、PR #44 的 Journey 时间窗/未知充电校验、
Windows UTF-8 测试修复、F5 真实服务/Windows A5 另行授权。
