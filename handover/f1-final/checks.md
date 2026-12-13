# 本轮实测与复现

环境为 Linux，Python 3.12.14、Node.js 24.22.3 和 Chromium 156。pytest 和离线评测显式启用 dev/all10。回归浏览器使用仓库原 dev/live/contest 三个无凭据进程测试矩阵。清空 DeepSeek、高德和百炼凭据。Python 验证期间禁止非回环连接，Chromium 只连回环产品服务和测试替身。所有运行服务 API 费用为 0 元。

从仓库根目录运行下列命令。依赖采用锁文件。运行前确认使用无真实密钥的配置。归档日志包含原结果，已替换本机绝对路径、临时目录和首次失败中的一次性测试标识，并清理行尾空白。

| 命令 | 本轮结果 |
|---|---|
| `.venv/bin/python -m pytest -q` | 680 通过，26 个新增专项用例。1 条既有 Starlette TestClient 弃用告警。[原始日志](logs/pytest.txt) |
| `.venv/bin/python -m pytest -q tests/v3/test_f1_final.py` | 专项最后 26 通过。首次 19 通过、2 失败，发现否定与转述仍可进入待确认，补充句式门禁后通过。[首次失败](logs/pytest-first-targeted.txt) |
| `.venv/bin/python scripts/generate-v3-contract.py` | 生成成功。[日志](logs/generate.txt) |
| `.venv/bin/python scripts/generate-v3-contract.py --check` | 临时重建一致。[日志](logs/contract.txt) |
| `npm --prefix frontend run typecheck` | 通过。[日志](logs/ts.txt) |
| `npm --prefix frontend run build` | 通过。[日志](logs/build.txt) |
| `npm --prefix frontend run test:e2e` | 35 通过，含原有 34 项与新增启动及刷新测试。[日志](logs/chromium.txt) |
| `.venv/bin/python -m evaluation_adapter --suite a3 --mode dev --out-dir <temp>` | 22/22 本地，12/12 高频零模型调用，均值 1.393 ms。运行状态 partial，衔接指标 null。[日志](logs/a3.txt) · [指标](receipts/a3-metrics.json) |
| `.venv/bin/python -m evaluation_adapter --suite a4 --mode dev --out-dir <temp>` | 原冻结实验入口与目录隔离可运行，10/10 本地断言。真实模型对照仍 blocked，A4-expanded 未运行。[日志](logs/a4.txt) · [指标](receipts/a4-metrics.json) |
| `.venv/bin/python -m evaluation_adapter --suite semantic --mode dev --out-dir <temp>` | 当前和 7cfe7ac 基线的状态、工具断言及失败逐项相同，3/6，blocked。sem-03 需要 Mock 语言能力覆盖，sem-04 仍因安全澄清与旧预期不同，sem-06 在此 Mock 规划路径仍返回澄清；旧编码差异结论留原证据。[本轮用例](receipts/semantic-cases.jsonl) · [基线用例](receipts/semantic-base-cases.jsonl) |
| `.venv/bin/python /tmp/f1_live_smoke.py` | 临时 Uvicorn factory 注入离线 Planner，通过实际 HTTP 创建会话、查询、断线重取快照、确认、相同 ID 重试和 V3 相对调温。服务已停止。[回执](receipts/http-confirmation.json) |
| `node release_materials/package/s6-final-ten-cases.mjs` 和 `node release_materials/package/s6-final-a3a5.mjs` | 两项离线归档检查通过，输出中的费用和 Token 源于历史归档。[十项历史归档校验](logs/evidence-ten.txt) · [A3/A5 历史归档校验](logs/evidence-a3a5.txt) |
| `node --check release_materials/package/judge-ui-check.mjs` | 通过。 |
| `.venv/bin/python -m py_compile release_materials/package/build-candidate-final.py reports/evaluation/final-correction/retest-20261206/summary/make_retest_charts.py` | 通过。 |

运行时初次开发回归还发现语音状态插桩使两个原接口测试误入 503 分支。修正控制流后，本轮全套测试保留原断言并通过。本轮新 HTTP 闭环采用实际本机服务与规划替身。可在测试仓库通过 `tests/v3/test_f1_final.py::test_direct_and_interactive_write_preserve_queries_and_memory` 复现其主要断言。GitHub Actions 最终运行以 PR #44 的实际提交和 Checks 为准。
