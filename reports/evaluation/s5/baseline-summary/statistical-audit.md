# S5 baseline 统计核查（离线，无付费调用）

> 只读取 baseline 原始证据、预算账本和余额观察；不改写任何 baseline 文件。

| 检查 | 期望 | 实际 | 结果 |
| --- | --- | --- | --- |
| baseline requests | `104` | `104` | OK |
| baseline model calls | `104` | `104` | OK |
| preflight requests | `2` | `2` | OK |
| preflight model calls | `2` | `2` | OK |
| combined requests | `106` | `106` | OK |
| combined model calls | `106` | `106` | OK |
| baseline input tokens | `134863` | `134863` | OK |
| baseline output tokens | `4189` | `4189` | OK |
| preflight input tokens | `1042` | `1042` | OK |
| preflight output tokens | `46` | `46` | OK |
| combined input tokens | `135905` | `135905` | OK |
| combined output tokens | `4235` | `4235` | OK |
| unknown usage calls total | `0` | `0` | OK |
| ledger outbound attempts | `104` | `104` | OK |
| ledger prompt tokens sum | `134863` | `134863` | OK |
| ledger completion tokens sum | `4189` | `4189` | OK |
| per-suite calls sum | `104` | `104` | OK |
| a5 zero calls | `0` | `0` | OK |
| all reported failure case ids exist in frozen datasets | `True` | `True` | OK |
| m6_a1 failure ids | `{'m6-29', 'm6-34'}` | `{'m6-29', 'm6-34'}` | OK |
| a2 failure ids | `{'a2-22', 'a2-11', 'a2-21', 'a2-13'}` | `{'a2-22', 'a2-11', 'a2-21', 'a2-13'}` | OK |
| a2_fault failure ids | `{'a2f-04'}` | `{'a2f-04'}` | OK |
| a3 failure ids | `{'a3-22'}` | `{'a3-22'}` | OK |
| semantic failure ids | `{'sem-03', 'sem-04', 'sem-06'}` | `{'sem-06', 'sem-04', 'sem-03'}` | OK |
| a2 evaluated denominator | `50` | `50` | OK |
| a2 tool selection numerator | `47` | `47` | OK |
| a2 task completion numerator | `46` | `46` | OK |
| semantic evaluated denominator | `6` | `6` | OK |
| semantic tool selection numerator | `4` | `4` | OK |
| semantic task completion numerator | `3` | `3` | OK |
| m6 checkpoint round 10 | `1543` | `1543` | OK |
| m6 checkpoint round 15 | `1675` | `1675` | OK |
| m6 checkpoint round 30 | `0` | `0` | OK |
| m6 probes | `10` | `10` | OK |
| m6 memory probes correct | `9` | `9` | OK |
| balance observation count | `5` | `5` | OK |
| balance before preflight | `9.65` | `9.65` | OK |
| balance after preflight | `9.63` | `9.63` | OK |
| balance after baseline | `9.31` | `9.31` | OK |
| baseline observed change | `0.32` | `0.32` | OK |
| dsh estimated total | `0.3393159` | `0.3393159` | OK |

## 文字修正记录

- 原文“106 次真实请求；input 134,863 / output 4,189 tokens”混用了“请求数=合计 106”与“token 合计=仅 baseline 104 次”，属于可确认的文字统计差异。已修正为：baseline 104 次（input 134863 / output 4189），预检 2 次（input 1042 / output 46），合计 106 次（input 135905 / output 4235）。
- 原交接“估算低于实际余额降幅（0.32 vs 0.3393 估算）”方向写反：DSH 估算合计 0.3393159，baseline 前后余额观察差 0.32；余额变化含其他共享切片/计费时点，不能作为账单核验，真实账单以供应商控制台为准。
- A4 原文“input tokens mean base3/all10 1063.667”是“有模型调用的 6 条样本均值”；配对（含 4 条真实零调用）均值为 638.2。两个口径分开标注，不再混写。

- 结论：41/41 项核查通过。
