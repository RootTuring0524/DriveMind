# Bootstrap 架构决定

代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](steps/bootstrap/VALIDATION.md)。

| 决策 | 实现及验证 |
| --- | --- |
| 单进程、仅模拟 | 生命周期内初始化唯一内存状态源，启动脚本与浏览器用例验证 |
| 统一车控执行 | SecureExecutor 内进行事务校验和验证，`python -m pytest -ra` 覆盖拒绝、并发与失败 |
| Pydantic 权威契约 | `python -m scripts.contracts.validate_contracts` 验证三类生成产物 |
| 本机单用户、Mock 默认 | 同源 HTTP / WS，服务端确定模拟权限；真实模型显式配置、无降级切换 |
| 快照式 WebSocket | 版本单调递增，慢订阅者合并更新；Playwright 双标签页检查 |
| 阶段门控 | 负责人决定验收和推进，正式状态以 YAML 为准 |


## 2026-12-01 负责人批准 Bootstrap 有条件通过
接受真实模型及 Windows 实机验证为未关闭遗留事项（BOOT-RISK-01/02），不降低最终交付验证要求。批准 PR #2 合并及拟冻结 v0.1.0-bootstrap；不批准 Step 1。详见 [验收](steps/bootstrap/ACCEPTANCE.md)。


## 2026-12-01 负责人批准 Step 1 R1

批准 PR #3 规划及正式发布；仅放行 S1-A0，采用 A0 先行公共契约门槛、独立集成分支与后续三人并行 PR。A/B/C 后续任务暂时 blocked；不得自行合并或进入 Step 2。保留 Bootstrap Tag、验收及遗留验证。此次由负责人授权管理文档发布提交，不涉及业务代码直接提交。


## 2026-12-01 负责人批准 A0 并放行三人

PR #4 合并并经集成 CI 验证；冻结契约 0.2.0，gate SHA `510f3ffd3c16ef2e328e51eb00feb83c2f79157d`。授权 A1–A4、B1–B4、C1–C4，按文件归属和依赖独立实施。将相同管理授权同步到集成分支，三人分支从该同步提交建立（其父包含 gate SHA，业务及契约不变），避免旧授权文档造成冲突；main 不提前合入 A0 业务/契约。Step 2 未授权。验收及证据见 [A0](steps/step_01/A0_ACCEPTANCE.md)。


## 2026-12-01 成员 A 独立专项验收批准

负责人明确批准受审 SHA `7eee8a18b74c67cad431aa0d756e07f986ca3b04` 的成员 A 独立成果有条件通过，授权 PR #5 合入 integration/step-01（以最新 PR CI 及合并检查通过为条件），非 main 业务合并。保留 B3 原子版本复检门槛、A2/A4 待联调、WebSocket 偶发取消异常复查及 BOOT-RISK-01/02。B/C 不改授权，Step 2 不发布。


## 2026-12-02 成员 B 独立专项验收批准与交接

负责人批准 B1–B4 独立有条件通过，核实原受审 9a82b2909547bf065d4c8dae9b1533f79fbe5aa4 与收尾 53b1306cc5247c611d00a347bd42fa3ca150c3bc，双 CI success，PR #6 已合并 3689247b26d845106450fc29a36cc9e2d48e05a8。批准 B3 交接给 A 的最小范围安全接线及 A+B 回归；A 执行前需核对集成 CI。不得修改 B/C 源码、冻结契约或直接写车辆状态。C 待后续正式集成与验收，Step 2 未授权。


## 2026-12-02 负责人批准 A+B 专项验收及 C 最终联调

PR #7 受审 bbf82279d7345bbcf6f5efc12f994984d4cf2b42，双CI success、合并 804f0d18d15a154af8aa75aba830d309b55e844e。A2/A4 的 A+B 部分正式通过，B3 接线交接归档 resolved，安全机制保留。批准 C 在最新集成CI成功后执行原分支最终三方联调与 C 侧必要最小修正，不代替其他成员开发；A/B 停止独立开发，C PR 待审，不提前总验收、不合并业务到 main、不授权 Step 2。


## 2026-12-02 负责人批准WebSocket专项修复及C基线更新

批准 PR #8（484b69ec2318af6b187cf28d80fbc22e3c499f49）专项验收，双CI success，已合并 b19f0f89ea826baa760b22fa398541a3fce52f81。原 S1-A-WS-TEARDOWN resolved 并归档，保留原失败证据及独立 Vite ECONNRESET 观察。C 最终联调须以含 PR #8 的最新集成CI成功基线执行。A/B无需继续开发，未批准 Step 1 总验收、main业务合并或 Step 2。


## 2026-12-02 C最终验收与总体意见提交

负责人批准C最终专项并授权PR #9，受审 f800c3861b75c2d02947ef7097ca3172ca6076d7、合并 58f701b9333f6f9b707be9cf15407667f7ad5679，双CI success。总体P0技术审查通过，提交有条件冻结意见，未获总体合并/Tag批准，不推进Step 2。评测dirty标记保留，建议冻结前干净检出复验。main仅更新管理文件。


## 2026-12-02 负责人正式批准与最终补验

负责人在本次对话明确批准 Step 1 总体验收及 v0.2.0-step01 冻结，确认 Codex 最终干净检出补验通过。受测 SHA `f49c6c428153024ef637328c846adf25886507b0` 与远端 integration/step-01 一致，树 8632fc54a1d6ded351bae972893a1edb5b8f792e（537 个受管文件）；[集成 CI 46811495711](https://github.com/RootTuring0524/DriveMind/actions/runs/46811495711) 与 [PR #9 合并后 CI 46810952127](https://github.com/RootTuring0524/DriveMind/actions/runs/46810952127) 均已核实 completed/success。

负责人提供的 Codex 补验截图报告：锁定依赖、契约、类型检查及构建通过；189/189 Pytest、6/6 Chromium（4真实+2 fixture）、25/25内部Mock（30轮）、working_tree_dirty=false；前后干净、git diff --check、git fsck 通过，537个文件校验值一致，常见凭据格式无命中。原始补验报告/JSON/证据包留在 Codex 仓库外，未由本次管理审查者直接取得或独立重跑；以上明确归为负责人确认的补验证据，不替换已归档 C 原始评测。Vite ECONNRESET 本轮未复现但根因未证实。

13项 S1 任务 P0 正式 accepted，停止所有开发授权；真实商业模型 BOOT-RISK-01、Windows BOOT-RISK-02、官方评测协议、P1 UI选择、额外断线压力及Vite观察不关闭。本次管理提交仅更新文档及状态，尚未完成 main 合并、main CI 或 Tag。仅在正式PR CI通过、main同SHA CI成功后才创建Tag；Step 2 未授权。

## 2026-12-02 负责人批准 V2.0 文档验收及 S2-A0 专项启动

2026-12-02 负责人已明确授权 S2-A0 公共契约专项；PR #12 合并提交 272ded547e60ed1a9b20c240f46a020679a900e5，同 SHA main CI 46845461211 completed/success。仅 A0 ready/authorized=true，其余13项 blocked/authorized=false。候选契约0.3.0尚未冻结，当前0.2.0和 Step1 Tag 不变。音乐授权 pending_decision；contest 固定 Mock 业务/真实模型；真实模型/Windows遗留不关闭。负责人以本次管理发布 SHA 建立 integration/step-02、feature/step02-a-contracts；禁止创建其他开发分支或提前放行。A0通过独立验收、PR及集成CI后仍需负责人明确批准并行开发。

本次仅管理文档/状态发布；A0实际实现由成员A完成，PR待负责人审核。未授权业务开发。

## Step2 R2 负责人正式批准

2026-12-02 R2：负责人批准 S2-A0 最终验收及一次性并行授权。PR #13 受审 acbde5594f806ac1e4c3512960813252c21ca710，合并 527c6e5e9fd7f8211de95d00c16fc23c4897fafc，同SHA集成CI 46867999013 completed/success。0.3.0 公共契约按 gate SHA 冻结，现行 main/v1 0.2.0 与 Step1 Tag 不变。A0 accepted；其余13项 ready/authorized=true，按依赖执行，A4/C4最终联调仍须真实组件齐备。无逐项审批；每人一个业务PR，负责人集中审查合并。音乐授权待决、赛事业务Mock/真实LLM、BOOT风险及未知阈值保留；Step3未授权。
