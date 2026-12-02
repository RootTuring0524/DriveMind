# Step 1 R1 — 成员 C 最终三方集成任务

负责人已批准 A2/A4 的 A+B 专项验收，PR #7 已合并。B3 安全接线完成，八工具与正常装配相对温度均经实际后端测试。PR #8 已合并，WebSocket 关闭取消竞争专项验收通过，原 S1-A-WS-TEARDOWN 已归档 resolved。现在授权 C1–C4 的最终真实集成验证及必要的 C 侧最小修正，不重复独立开发。不修改 A/B 源码、冻结契约、公共 CI/锁文件；不推进 Step 2。

## 1. 基线和权限
- 读取远程 main：AGENTS.md、management/CURRENT_STEP.yaml、task_state.yaml、members/C/ROLE.md、CURRENT_TASK.md、steps/step_01/PLAN.md、CONTRACT_DRAFT.md、C_REQUIREMENTS.md、本文件、A_AB_INTEGRATION_ACCEPTANCE.md、requests/resolved/S1-B-B3.md、WS_STABILITY_ACCEPTANCE.md、requests/resolved/S1-A-WS-TEARDOWN.md。
- 确认 step_01 / revision 1 / active / parallel_development，gate accepted，冻结 SHA 510f3ffd3c16ef2e328e51eb00feb83c2f79157d；PR #7 merged，合并 SHA 804f0d18d15a154af8aa75aba830d309b55e844e 是最新 integration/step-01 的祖先；PR #8 merged，修复合并 SHA b19f0f89ea826baa760b22fa398541a3fce52f81 也必须为最新 integration/step-01 的祖先（包含后续管理同步），不得沿用旧的修复前基线；最新集成 CI success。授权不符或 CI 未通过/未结束则停止并报告。
- 原 C 分支 feature/step01-c-ui-benchmark 已交付收尾 f03b7d11307e37b2c440fdb515b7454009ec3ded，检查 git status/remote/fetch 后安全合入最新远程 integration/step-01，保留提交与用户现有改动，不强推、不重置他人工作。核对同步后 A/B 源码与集成基线一致，C 自有代码未丢失，冻结契约及生成物不变。

## 2. 实际三方回归（P0）
使用正常 create_app(ModelConfig()) 及真实 Vue/HTTP/WS/Mock 应用装配，不使用替身或绕过 DriveGuard 冒充实际通过。
- npm --prefix frontend ci；运行全量 .venv/bin/python -m pytest -ra、.venv/bin/python -m scripts.contracts.validate_contracts、npm --prefix frontend run build。使用仓库锁定依赖。全量应保留 A+B 修复后176项（含2项确定性取消回归）及 C 13项（无新增/等价变更时预计189项；以实际收集和通过数量为准，禁止凑数）。
- 安装可用 Chromium 并运行 npm --prefix frontend run test:e2e。原有4项真实浏览器用例与2项明确 fixture 用例应全部通过，分别统计，不用 fixture 代替真实。保留原26/100°C双标签页及版本/拒绝回归、跨域两步、部分失败副驾100°C invalid_arguments / 媒体 skipped、主驾25→23及新会话澄清；真实状态、版本、逐步 UI 与 WS 一致。重连及低版本恢复 fixture 保留，不把 fixture 声称真实断线验证。
- 在仓库根目录实际运行：.venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output reports/benchmark/raw/step01/final-integration/results.json 。保留原25条（30轮）数据及期望不变；要求25/25、exit 0。完整逐条逐轮实际/预期、状态差、版本、步骤、决策、错误、trace、耗时、环境和 commit 记录入报告。若失败仍保留完整报告并以非零退出；不得伪造、跳过、弱化或将 Mock 成绩当官方比赛成绩。
- 重点复验此前 memory_driver、memory_passenger 及相对温度浏览器失败；核对正常装配 B3 已启用、严格八工具、拒绝不写、部分成功和会话隔离。保留 PR #8 两项确定性关闭回归，观察三方集成是否复现已修复的 WS CancelledError 或此前浏览器退出 ECONNRESET（后者根因及关联未证实）；保存任何实际失败，区分 fixture、真实浏览器及退出阶段异常。可重复运行验证稳定性，但不得掩盖初次失败。

## 3. 修正范围与阻塞
只修 C 自己的前端、评测、C 测试及相关文档；保留 C 收尾异常处理。若真实后端异常或契约问题，记录复现、SHA、输入、输出、最小证据，提交 requests/blockers 或 changes，交负责人安排 A/B；不得修改 backend、contracts、generated TS、CI、共享依赖锁、不放宽安全机制。P1 UI 选择语义、真实商业模型、Windows 实机、官方评测协议保持已知遗留，非本次新增任务。

## 4. 交付并停止
更新 C_REPORT.md、members/C/PROGRESS.md、AI_LOG.md，保存 reports/tests/C/step01/final-integration/ 原始日志及上述评测原始 JSON，旧失败证据保留。说明集成基线、候选提交、环境、命令、实际通过/失败/未执行、遗留与文件归属检查。执行 git diff --check 和凭据/冻结契约/所有权核查。推送原 C 分支，创建或更新唯一目标 integration/step-01 的 PR；所有门槛通过才申请正式验收，若仍阻塞则 Draft PR 并如实报告。无创建权限给出实际 SHA、错误与比较页。确认候选分支及 PR CI 实际结果，不提前宣称通过。不得自行合并、改正式任务状态、打 Tag、进入 Step 2。完成后停止并返回 Commit、PR、全量测试、浏览器（真实/fixture分开）、25条评测及剩余阻塞。


## 最终交付与停止（2026-12-02）

PR #9 已获负责人批准并合并 `58f701b9333f6f9b707be9cf15407667f7ad5679`；189/189、6/6（4真实+2fixture）、25/25、90/90复测；本专项已完成，停止C开发。见 [正式验收](C_FINAL_ACCEPTANCE.md)、[总体意见](ACCEPTANCE.md)。
