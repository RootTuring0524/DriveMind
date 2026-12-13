# 真实 API 联调与验收证据（最终候选 7e8d02f）

- 候选 SHA：`7e8d02fa184b742eb742293195c90ceafcf1fe61`
- 环境：Windows，Python 3.12.10；本地根 `.env`（评委专用包内置，安全包不含）
- 模式：live/all10；`/api/v3/health` 返回 `status=ok`、`mode=live`、
  `configured={model:true,map:true,location:true,speech:true}`。
- 原始凭证从未写入本目录、日志或截图；以下只记录状态、来源、模型名、请求计数和 usage。

## 1. 供应商直连探针（评估适配层 live_probe）

证据：`live-probe.json`、`live-probe-ledger.jsonl`、`live-probe-console.log`

| 步骤 | 结果 |
| --- | --- |
| DeepSeek planner turn | ok=true；真实 provider usage |
| AMap weather | source=real，status=1 |
| AMap dining POI | source=real |
| AMap fuel POI | source=real |
| AMap driving route adapter | source=real |
| Bailian speech | TTS + ASR 请求成功 |

请求计数（供应商实际请求数）：

```text
AMap HTTP: 8（geo/weatherInfo/geo/weatherInfo/text/text/text/driving）
DeepSeek HTTP: 1
Bailian TTS: 1
Bailian ASR: 1
```

估算费用（供应商账单为准）：约 **0.004384 CNY**；DeepSeek usage 已知，
AMap 按免费额度假设，ASR billing duration 标注 unknown/assumption。

## 2. 正常产品 live turn（HTTP `/api/v3/turn`）

证据：`product-live-turns.json`

| 用户请求 | 结果 |
| --- | --- |
| 查一下上海天气 | success；weather_lookup source=**real**；真实 AMap 观测 |
| 推荐上海的餐厅 | success；dining_search source=**real** |
| 先查上海天气，然后推荐附近适合下雨天的餐厅 | success；两个工具均 source=**real** |
| 把主驾空调调到24度 | success fast；0 LLM；模拟车辆状态更新 |
| 导航到上海外滩 | 工具 source=real，但没有可信当前位置时诚实标记 `origin_required`，不伪造路线 |

每轮 `TurnResult.usage` 记录真实 `input_tokens/output_tokens/llm_calls/model_attempts`；
健康接口和实时天气 provenance 均标明 `amap`，天气 `unknowns` 包含 `forecast`（当前观测不是未来预报）。
产品会话真实调用本身也产生了 DeepSeek 用量（另行记录在 `product-live-turns.json` 的 `usage` 中）。

## 3. 赛事量化评测（contest = 真实 DeepSeek + 项目 Mock 业务）

证据：`eval-summary.json` / `eval-summary.md` 及各 suite 目录。

- 总请求：**93 次**外部模型调用（预算账本 `requests=93`），
  输入 170,105 token、输出 4,125 token，估算 **0.41426310 CNY**（cap 100 CNY，
  provider 控制台账单为准），unknown-usage=0。
- 模型：`deepseek-flash`；真实 provider usage 均来自返回体；无真实币值填充。

实际结果（不美化）：

| Suite | 结果 |
| --- | --- |
| m6_a1 | 40 轮中通过 32；记忆探针 8/10；28 次真实 LLM；内部 14–16/28–30 窗口 -47.47%；官方 T0/T/T2 仍 null |
| a2 | 50 条中 43 条任务完成；工具选择 43/50（86%）、按位置 86.44%；45 次 LLM |
| a2_fault | 10 条中 7 条满足任务期望；注入确认 100%、诚实失败 100%、独立步骤完成率 40% |
| a3 | 12/12 高频快路径；零真实 LLM 12/12；连续性 10/10；后端平均 1.219ms |
| a4 | 10 对前后 catalog 配对：base3 813.2 → all10 1261.2 input token（+55.09%）；正确率 80%→80%（未降） |
| semantic | 6 条中 4 条完全正确（66.67%）；tool selection 83.33%；保护用例 sem-04/sem-06 仍记录失败差异 |
| a5（组件） | 10/10 component-only；真实浏览器 A5 由 ZCode 负责 |

A4 +55.09% 超出内部 ≤50% 目标（官方阈值未知）；a2 的 7 个失败集中在真实模型漏掉独立后续步骤；
a2_fault 的 independent-step 完成率 40% 是实际限制。以上均进入报告，不改冻结数据。

## 4. 复现命令

```powershell
# 真实探针（live 配置）
.\.venv\Scripts\python.exe -m evaluation_adapter.live_probe --allow-paid-calls `
  --budget-cny 1.0 --out reports\evaluation\final-delivery\live-probe.json

# 赛事量化（每个 suite 独立输出；contest 真实 DeepSeek + Mock 业务）
.\.venv\Scripts\python.exe -m evaluation_adapter --suite m6_a1 --mode contest --catalog all10 `
  --allow-paid-calls --budget-cny 100 --budget-ledger .drivemind\live-budget.json `
  --out-dir reports\evaluation\final-delivery\m6_a1
# 依次 m6_a1 → a2 → a2_fault → a3 → a4 → semantic；a5 --mode dev
```

## 5. 边界

- contest 业务数据为比赛要求的 Mock；模型真实。
- live 产品使用真实高德/百炼；车辆、音乐、影片/票务、车辆手册仍模拟并明确标注。
- 无可靠位置时不生成路线；天气只提供当前观测与来源，不冒充未来预报。
- 真实费用/余额以 DeepSeek、高德、阿里云控制台为准；本报告中的费用是 usage×公开单价的估算。
