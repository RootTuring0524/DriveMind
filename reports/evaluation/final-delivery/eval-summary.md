# F4/F5 real-API evaluation summary

- Candidate SHA: `7e8d02fa184b742eb742293195c90ceafcf1fe61`
- CI: run `49118331419` (success)
- Mode: `contest` = real DeepSeek + project Mock business; catalog `all10`; planner `deepseek-flash`.

## Suites

| suite | result | key metrics |
|---|---|---|
| m6_a1 (L1 M6/L2 A1) | 30 rounds, 28 LLM calls | memory 0.8/10; post-warmup max input 3395; internal window delta -0.4747 |
| a2 (L2 A2/ten-domain) | 50 cases, 43/50 tasks | tool selection 43/50 (0.86); position 0.8644; LLM calls 45 |
| a2_fault | 10 cases | injected confirmation 1.0; honest failure 1.0; independent step completion 0.2; task expectations 7/10 |
| a3 (L2 A3) | 12 fast cases | zero-LLM 12/12; latency {'samples': 12, 'mean': 1.219, 'p50': 1.043, 'p95': 2.2898499999999995, 'max': 2.869, 'note': '失败用例不排除；数值取自同一运行时 TurnResult.latency_ms。'}; continuity 1.0 |
| a4 (L2 A4) | 10 paired cases | base3 813.2 vs all10 1261.2; increase 0.5509; accuracy {'tool_selection_base3': 0.8, 'tool_selection_all10': 0.8, 'tool_selection_absolute_delta': 0.0, 'tool_selection_relative_delta': 0.0, 'task_completion_base3': 0.8, 'task_completion_all10': 0.8, 'task_completion_absolute_delta': 0.0, 'task_completion_relative_delta': 0.0} |
| semantic | 6 cases | tool 0.8333; task 0.6667; LLM calls 1 |
| a5 (component) | 10 cases | UI resolution 1.0; zero-LLM 9 |

## Real-provider usage

- Requests recorded by budget ledger: 93
- Input tokens: 170105
- Output tokens: 4125
- Estimated cost: 0.4142631 CNY (cap 100.0; provider invoice is authoritative)
- Unknown usage calls: 0
- Live probe: DeepSeek 1 request + AMap 8 requests + Bailian TTS 1 + ASR 1.

## Limitations

- contest uses real DeepSeek + project Mock business (official contest boundary)
- A5 is component-only; real browser A5 is ZCode responsibility
- official T0/T/T2 and statistical window unknown/null
- a2 failures: real-model multi-step planning missed independent follow-up steps
- a2_fault independent-step completion 40% (honest failure 100%)
- A4 paired token increase 55.09% > internal 50% target; accuracy unchanged 80%
- m6_a1 32/40 and memory probes 8/10; internal window delta -47.47%, official threshold unknown
- semantic 4/6 with sem-04/sem-06 retained as historical protected
