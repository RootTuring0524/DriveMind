# F2/F3 核心候选本地验证

Python 和评测运行于 DEV 模式，服务凭据为空，非回环网络由本地测试守卫拦截。Chromium 使用回环应用及测试替身。运行服务 API 费用为 0 元。

| 命令 | 本轮实际结果 |
|---|---|
| `.venv/bin/python -m pytest -q` | 717 通过，1 条 Starlette 依赖弃用提示。[日志](logs/pytest.txt) |
| `.venv/bin/python scripts/generate-v3-contract.py --check` | 后端 OpenAPI 生成类型一致。[日志](logs/contract.txt) |
| `npm --prefix frontend run typecheck` | 通过。[日志](logs/typecheck.txt) |
| `npm --prefix frontend run build` | 通过。[日志](logs/build.txt) |
| `npm --prefix frontend run test:e2e` | Chromium 35 通过。[日志](logs/chromium.txt) |
| `.venv/bin/python -m evaluation_adapter --suite a3 --mode dev --out-dir /tmp/f2-core-a3` | 22/22 断言，12/12 高频零模型调用；衔接项 null，运行标记 partial。[日志](logs/a3.txt) · [指标](metrics/metrics-a3.json) · [逐例](metrics/cases-a3.jsonl) |
| `.venv/bin/python -m evaluation_adapter --suite a4 --mode dev --out-dir /tmp/f2-core-a4` | 10/10 本地断言，真实对照 blocked。[日志](logs/a4.txt) · [指标](metrics/metrics-a4.json) · [逐例](metrics/cases-a4.jsonl) |
| `.venv/bin/python -m evaluation_adapter --suite semantic --mode dev --out-dir /tmp/f2-core-semantic` | 3/6，blocked。逐例比较通过状态和失败内容，sem-03、sem-04、sem-06 与 F1 DEV 原始记录一致，均澄清。[日志](logs/semantic.txt) · [指标](metrics/metrics-semantic.json) · [逐例](metrics/cases-semantic.jsonl) · [F1 证据](../f1-final/receipts/semantic-cases.jsonl) |
| `node release_materials/package/s6-final-ten-cases.mjs` 和 `node release_materials/package/s6-final-a3a5.mjs` | 历史归档校验通过，输出里的 Token 和金额属于历史归档。[十例](logs/history-ten.txt) · [A3/A5](logs/history-a3a5.txt) |

首次 `.venv/bin/python -m pytest -q tests/v3` 得到 512 通过、1 失败。音乐偏好和复合动作在实验实现中绕过原规划，影响动态工具描述符覆盖。修复后保留必要的规划和原提案，最终可执行计划过滤无授权的额外搜索。相同命令复验 513 通过。[首次失败](logs/first-v3-failure.txt) · [修复复验](logs/v3-fix-rerun.txt)

[专项测试](../../tests/v3/test_v4_core_development.py) 覆盖冻结 m6-29 请求在带多余搜索的合成规划后只播放音乐、显式搜索保留、轮次预算、排队超时、可信地点传参、扩展写工具权限、驻车状态变化、条件事实、规则编辑、删除与确认冲突、定时去重、按座位偏好和模型异常。新模型路径由模拟私有响应替身验证。真实服务联调、Windows、官方评分和 A4-expanded 本轮未执行。
