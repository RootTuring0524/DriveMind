# Step 1 R1 — main 合并与版本冻结方案（待负责人批准）

建议Tag：v0.2.0-step01（PLAN建议名；当前未创建）。契约 VERSION 0.2.0 不重新生成或修改，API v1。只冻结模拟座舱 P0，不声称真实模型/实车/官方成绩。

1. 核对远程 main、integration/step-01 最新SHA，确认 `58f701b9333f6f9b707be9cf15407667f7ad5679` 为集成祖先、最终业务树与受审一致、管理同步仅文档、最新集成CI success。若失败保留日志停止。
2. 由负责人使用可运行终端在最新集成SHA干净检出（保留用户原工作区），实际运行锁定 setup、全量 Pytest、契约、前端构建、Playwright，以及固定 evaluate CLI。建议输出到仓库外临时路径避免评测时 Git dirty，例如 Linux `.venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output /tmp/drivemind-step01-results.json`；记录实际SHA、执行前后 git status --porcelain、git diff --check、25/25及全部实际结果，验证 working_tree_dirty=false；原历史证据保留。189、6、25为预期门槛，不得凑数、弱化或跳过。无终端的管理审查者不宣称已执行；可由A只做验证，不需要新业务开发。若将新证据纳入Git，确认只含证据文件并重新核对对应CI。
3. 负责人明确批准总体意见及冻结，随后更新最终 ACCEPTANCE/SUMMARY/task_state/CURRENT_STEP/各成员 CURRENT_TASK 为阶段完成但 next_step.authorized=false；不发布 Step 2。通过单一 integration/step-01 → main PR（保留合并历史，不强推）；核对 diff、冻结契约、CI和最新head，失败则停止。
4. 合并成功后核对实际 main SHA 与受审集成业务树、同SHA GitHub Actions success；再创建 v0.2.0-step01 指向真实合并后的稳定提交，核对Tag目标，保留 v0.1.0-bootstrap。不在 CI 未完成或失败时打Tag，不发布比赛交付包。
5. 真实商业模型、Windows、官方协议、P1 UI选择及 Vite观察继续留档。Step 2 要另行规划/明确授权。

当前工作只完成 PR #9 合并、C验收及总体审查意见归档，未执行第2项的独立干净检出、未开main合并PR、未合并业务到main、未打Tag。
