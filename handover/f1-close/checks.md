# 实测记录

已清除服务 API 凭据，使用 dev、Mock transport、回环服务与禁外网 Chromium。运行服务费用 0 元。测试输出中的历史费用来自历史日志校验。

| 实际命令 | 结果 |
|---|---|
| `LC_ALL=zh_CN PYTHONUTF8=0 PYTHONWARNDEFAULTENCODING=1 .venv/bin/python -m pytest -q` | GB2312 文件系统和默认文本编码、UTF-8 模式 0。702 通过，1 项既有 Starlette 弃用告警。[全量](logs/pytest-final.txt) · [编码](logs/locale.txt) |
| `.venv/bin/python -m pytest -q tests/v3/test_f1_close.py` | 首轮分段、时间窗、停靠与未知候选 21 通过。后加权威 SOC 对照并入全量，本轮最终新增 22 用例。 |
| `.venv/bin/python scripts/generate-v3-contract.py` 与 `--check` | 生成与一致性检查通过。[生成](logs/generate.txt) · [比对](logs/contract.txt) |
| `npm --prefix frontend run typecheck` 与 `npm --prefix frontend run build` | 通过。[TS](logs/ts.txt) · [Vite](logs/build.txt) |
| `npm --prefix frontend run test:e2e` | 35 项通过，含启动权威快照和页面刷新恢复。[Chromium](logs/e2e.txt) |
| `.venv/bin/python -m evaluation_adapter --suite a3 --mode dev --out-dir /tmp/close-a3` | partial，22/22 本地断言，12/12 高频零调用，衔接为 null。[A3](logs/a3.txt) · [指标](logs/a3-metrics.json) |
| `node release_materials/package/s6-final-ten-cases.mjs` 与 `node release_materials/package/s6-final-a3a5.mjs` | 历史证据校验通过。[十例](logs/historical-ten.txt) · [A3/A5](logs/historical-a3a5.txt) |
| `node --check release_materials/package/judge-ui-check.mjs` | 通过 |
| `.venv/bin/python -m py_compile release_materials/package/build-candidate-final.py reports/evaluation/final-correction/retest-20261206/summary/make_retest_charts.py` | 通过 |

首次 `LC_ALL=C PYTHONUTF8=0` 全套记录保留。[首次失败](logs/first-locale.txt) 中的中文路径失败来自 ASCII 文件系统，改为 GB2312 locale 复验。另一个失败是真实缺陷，UUID 尾部可能被手机号规则误改，现保留 UUID 并继续脱敏真实形状的手机号。检查点测试证明修复有效。GB2312 测试不替代 Windows 实机，ZCode 已有实机验收方案。本轮仅审计 A4-expanded 的分层、字段与合成统计边界，未执行真实实验。

## 代码改动及原因

- `drivemind/contracts_v4.py` 和生成的 `frontend/src/v3/contracts.ts` 补齐路线、停靠、充电及能源约束。
- `drivemind/core/scenarios.py`、`state.py` 绑定权威观测并发布时效变化游标。
- `drivemind/core/ledger.py`、`scripts/start-v3.py` 维护账本、UUID 脱敏和权限诊断。
- `benchmark/report.py`、`evaluation_adapter/s5_report.py` 显式声明 Git 诊断输出文本编码。
- `tests/contracts/test_compatibility.py`、`tests/e2e/test_step01_benchmark.py`、`tests/v3/test_f1_{final,policy_gateway,scenarios}.py` 指定文本读写编码，既有断言保留。
- `tests/v3/test_f1_close.py` 新增段、时窗、停靠实例、未知补能、真实观测约束和中文账本用例。
- `handover/f1-close/` 归档矩阵、契约、决定、附件和脱敏验证日志。
