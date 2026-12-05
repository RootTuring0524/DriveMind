# reports/evaluation/s4-backend — S4 真实服务专项证据

> 本目录是 DSH `fix/v3-s4-backend` 的真实服务最小探测与回归证据。真实调用仅用于验证供应商
> 协议/凭证/模型是否可用，不是批量评测，也不是组委会官方评分；未知评分阈值保持 null。
> 所有文件已脱敏：不含 API Key、Authorization 头或 `.env` 内容；真实账单以供应商控制台为准。

## 真实服务最小探测

| 文件 | 说明 |
| --- | --- |
| `live-probe.json` | 最终成功探测（DeepSeek 规划、高德天气/餐饮 POI/加油 POI/驾车路线、CosyVoice TTS、Paraformer ASR） |
| `live-probe-ledger.jsonl` | 最终探测的运行时脱敏账本（messages/usage/attempts 证据） |
| `live-probe-attempt1-tls-error.json` | 首次尝试：本机 TLS 拦截代理导致 DeepSeek TLS 校验失败（未计费），后续通过系统 CA 配置解决 |
| `live-probe-attempt2-default-timeout.json` | 产品默认 8s 超时下的模型/高德降级证据 |
| `live-probe-attempt3-partial.json` / `live-probe-attempt4-route-tool-timeout.json` | 高德链路波动与路线工具超时降级证据 |
| `live-probe-attempt{1..4}-ledger.jsonl` | 对应尝试的脱敏账本 |

最终结果摘要（2026-12-06，本机 Windows）：DeepSeek `deepseek-flash` 单次规划成功（prompt 546 /
completion 46 tokens）；高德天气/餐饮 POI/加油站 POI/驾车路线均 `source="real"`；CosyVoice
`cosyvoice-v3-flash` 合成 20 计费字符并返回合法 16kHz/单声道 WAV（容器长度已修正）；Paraformer
`paraformer-realtime-v2` 真实转写与合成文本完全一致。证据记录估算费用合计约 0.0147 元，
保守上限 ≤0.05 元（共享 20 元探测池；未充值）。详细账目与价格来源见
`handover/s4-backend.md`。

已知环境限制（需负责人/核心协调，未擅自修改核心）：

- 本机对外端点经 TLS 拦截代理，真实 DeepSeek 需要系统 CA（`SSL_CERT_FILE`）配置；
- 产品默认 8 秒超时在高延迟链路上触发模型超时与高德 Mock 降级，需核心提供可配置超时或调整网络路由。

## 回归证据

| 文件 | 说明 |
| --- | --- |
| `evidence-pytest-v3.log` / `evidence-pytest-full.log` | V3 / 全量 pytest 结果（2 项 core Windows 本地编码既有失败，CI Linux 通过） |
| `evidence-evaluation-regression.log` / `regression/` | `python -m evaluation_adapter --suite all --mode dev` 内部套件回归 |
| `evidence-contract-check.log` / `evidence-contract-normalised-compare.txt` | 契约生成检查（Windows CRLF 字节比较差异；规范化内容一致） |
| `evidence-frontend-build.log` | 前端构建（本分支未改前端，确认无回归） |

重新生成真实探测（需负责人授权与本地凭证，会真实计费）：

```powershell
.venv\Scripts\python.exe -m evaluation_adapter.live_probe --dry-run
.venv\Scripts\python.exe -m evaluation_adapter.live_probe --allow-paid-calls --budget-cny 1.0 --timeout-s 45 --out reports/evaluation/s4-backend/live-probe.json
```
