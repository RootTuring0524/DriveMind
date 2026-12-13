# 第二轮测试与证据

以 DEV、Mock、临时本地目录及 Chromium 回环运行。各评测预算账本的本轮真实服务调用为零，费用 0 元。

| 命令 | 本轮结果与证据 |
|---|---|
| `.venv/bin/python -m pytest -q` | 741 项通过，1 条 Starlette 依赖弃用提示。[全量原始日志](logs/pytest.txt) |
| `.venv/bin/python -m pytest -q tests/v3/test_v4_core_orchestration.py` | 16 项通过，含取消阶段、确认续程、跨会话、事实来源、路线修订、任务同会话隔离、分区快路径与运行模式。[日志](logs/orchestration.txt) |
| `.venv/bin/python -m pytest -q tests/v3/test_v4_core_orchestration.py tests/v3/test_v4_core_recovery.py` | 添加最后一项隔离测试前为 21 项通过，含 6 项跨进程及损坏测试，最终全量覆盖后续添加的测试。[日志](logs/special.txt) |
| `.venv/bin/python scripts/generate-v3-contract.py` 和同命令加 `--check` | TypeScript 由后端 Schema 生成且一致。[生成](logs/generate.txt) · [校验](logs/contract.txt) |
| `npm --prefix frontend run typecheck` 和 `npm --prefix frontend run build` | TypeScript 及 Vite 生产构建通过。[类型](logs/types.txt) · [构建](logs/build.txt) |
| `npm --prefix frontend run test:e2e` | Chromium 35 项通过。[日志](logs/chromium.txt) |
| `.venv/bin/python -m evaluation_adapter --suite all --mode dev --out-dir /tmp/core2-offline` | 七套离线评测逐例通过状态和失败详情与上一轮相同。A3 22/22、12 项快路零模型调用、partial。A4 10/10 本地断言、真实评分 blocked。semantic 3/6、blocked，sem-04 与 sem-06 保留原记录。M6 23/40，m6-29 通过且仅调用 music_playback。[对照](metrics/comparison.json) · [汇总](logs/offline.txt) · [m6-29](metrics/m6-29.json) |
| `node release_materials/package/s6-final-ten-cases.mjs`、`node release_materials/package/s6-final-a3a5.mjs`、`(cd handover/f1-close && sha256sum -c SHA256SUMS.txt)` | 历史档案检验通过。历史金额和 Token 来自原归档。[十例](logs/history-ten.txt) · [A3/A5](logs/history-a3a5.txt) · [CLOSE 哈希](logs/hashes.txt) |

## 首次失败与修复

- [首轮 pytest](logs/first-window.txt) 的显式时间区间提醒被普通对话的延后语义保护拦截。修复后按场景锚定语法及类型化条件解析，继续单独检查动作；回归覆盖无遥测下的低干扰去重提醒。
- [后续全量](logs/first-budget.txt) 发现宽泛的模型异常捕获吞掉评测预算停止信号。把捕获限制为运行错误，原预算停止信号传到评测层。原用例确认预留阶段停止、发出请求为 0。[预算复验](logs/budget-fixed.txt)
- 收尾安全审查将 HMAC 从客户端恢复能力迁移到独立服务端密钥。补测客户端用自己的恢复能力重签其他角色无效、服务端签名但版本未知时仍拒绝恢复。
- 子进程测试用中文目录，分别在原子替换前后 `os._exit`，由新的 Python 进程调用恢复 HTTP 路由。测试断言保留旧或正式提交值、拒绝历史令牌、普通车控不回放、暂停任务需新事实及重新授权，以及新确认重试不重复写。
- [故障注入源码](../../tests/v3/test_v4_core_recovery.py) 同时覆盖拒绝写盘、内容篡改、半条与重复 JSONL。该测试模拟进程中断，物理断电和 Windows 权限验证待实机。真实服务、真实座舱车辆及赛事官方验收未运行。
