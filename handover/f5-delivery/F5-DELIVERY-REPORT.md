# DriveMind V4.0 — F5/F6 DSH 最终交付报告

- 仓库：`RootTuring0524/DriveMind`
- 正式候选分支：`candidate/v4-f4-final`
- **候选 SHA**：`7e8d02fa184b742eb742293195c90ceafcf1fe61`
- **候选 Tree**：`66bae41a0dabf42107a884abc27bcce3137931e9`
- **综合 CI**：GitHub Actions run `49118331419`，**success**
  （pytest、契约检查、frontend build、Chromium E2E、离线证据检查全部成功）
- 交付负责人：DSH（真实 API、后端评测、源码 ZIP、预配置、一键启动、评委指南）
- 报告日期：2026-12-13（Asia/Shanghai）

## 1. 正式源码 ZIP（实际生成并验收）

| 包 | 绝对路径 | 字节 | 文件数 | SHA256 |
| --- | --- | --- | --- | --- |
| **评委专用预配置 ZIP** | `C:\Users\Root Turing\Desktop\DriveMind_V4_Final_Submission\DSH\DriveMind-V4-评委预配置.zip` | 1,178,845 | 490 | `1545942a62228e2c1ef81b172fa83171ce551971d43a4801520434d4021086a1` |
| **安全源码 ZIP（无真实凭证）** | `C:\Users\Root Turing\Desktop\DriveMind_V4_Final_Submission\DSH\DriveMind-V4-源码-安全.zip` | 1,178,285 | 489 | `7fe9643d1c5219b4816be9cf60738c0dce2e51c161b2d3212fde47aefe5aee0d` |

两个包均：
- 从候选 SHA 的 git tracked tree + 同 SHA 构建的 `frontend/dist` + 交付脚本/说明/证据生成；
- 不含 `.git`、`venv/.venv`、`node_modules`、模型权重、缓存、`.drivemind`；
- 安全包不含 `.env`；评委包仅在根目录包含经负责人授权的产品 API 配置，**不上传 GitHub**；
- CRC、路径安全、大小（<200MB）、必需文件、密钥模式扫描通过（评委包仅豁免根 `.env`）；
- Windows 中文+空格路径实际解压、启动、健康检查、真实 API、浏览器页面、停止验证通过。

## 2. 真实 API 验收（全部实际联网）

证据目录（包内）：`reports/evaluation/final-delivery/`

### 2.1 供应商直连探针

| 服务 | 实际结果 |
| --- | --- |
| DeepSeek | 真实模型列表 + chat/completions HTTP 200；provider usage 返回 |
| 高德 | weather、geo、POI（餐饮/加油/停车）、driving route 均 `status=1` |
| 百炼 | CosyVoice TTS + Paraformer ASR 请求成功 |

请求：DeepSeek 1、AMap 8、TTS 1、ASR 1；估算 0.004384 CNY；raw usage/来源见 `live-probe.json`。

### 2.2 正常产品 live（HTTP `/api/v3/turn`，`mode=live`）

- `查一下上海天气` → success；实际 weather_lookup `source=real`；高德真实观测，非未来预报。
- `推荐上海的餐厅` → success；dining_search `source=real`。
- `先查上海天气，然后推荐附近适合下雨天的餐厅` → success；两个真实工具。
- `把主驾空调调到24度` → fast，`llm_calls=0`，模拟车辆状态变更。
- `导航到上海外滩` → 无可靠当前位置时诚实 `origin_required`，不伪造路线。
- 产品健康：`mode=live`、`configured={model,map,location,speech}=true`。
- 每个 slow turn 的真实 `usage.input_tokens/output_tokens/llm_calls/model_attempts` 记录在证据中。

### 2.3 赛事量化（contest = 真实 DeepSeek + 项目 Mock 业务）

- 真实模型：`deepseek-flash`；catalog `all10`；93 次真实请求。
- 总 input **170,105**、output **4,125** tokens；估算 **0.41426310 CNY**（cap 100；账单以供应商控制台为准）；unknown usage = 0。
- 结果（真实、未美化）：

| Suite | 结果 |
| --- | --- |
| m6_a1 | 32/40；记忆探针 8/10；28 次真实 LLM；messages 证据 20 轮；内部 14–16/28–30 窗口 -47.47%；官方 T0/T/T2 null |
| a2 | 任务 43/50；工具选择 43/50（86%）、按位置 86.44%；45 次 LLM |
| a2_fault | 任务期望 7/10；注入确认 100%、诚实失败 100%、独立步骤完成 40% |
| a3 | 12/12 快路径零真实 LLM；连续性 10/10；后端 `TurnResult.latency_ms` 平均 1.219ms |
| a4 | base3 813.2 → all10 1261.2 input token（+55.09%）；正确率 80%→80%；超出内部 ≤50% 目标 |
| semantic | 4/6（66.67%）；sem-04/sem-06 历史差异保留 |
| a5 | component 10/10；仅组件，真实浏览器 A5 由 ZCode |

完整逐条失败、usage、预算账本见 `eval-real/` 与 `eval-summary.json`；未修改冻结数据/旧证据。
总费用（估算，非账单）：评测 0.414 CNY + live probe 0.0044 CNY + 产品联调约 0.01–0.02 CNY；
供应商控制台为准。未充值、未换供应商、未关 TLS。

## 3. L1/L2 映射

- L1：M1/M2/M3 由 a2/m6 真实模型证据；M4/M5 由前端/真实语音浏览器验证（ZCode）；
  M6 真实 messages/usage 20 轮证据，官方阈值 unknown。
- L2：A1 m6 曲线/记忆；A2 a2 + a2_fault；A3 12/12 零 LLM；
  A4 配对 token/准确率；A5 component（浏览器归 ZCode）。
- 详细见 `reports/evaluation/final-delivery/L1-L2-REPORT.md`、`real-api-validation.md`。

## 4. 一键运行与解压实测

### 启动脚本

```text
DriveMind-V4\一键启动.bat        （双击；start.bat 为 ASCII 别名）
DriveMind-V4\停止.bat            （停止本包启动的后端）
DriveMind-V4\离线演示.bat        （dev 零外网演示）
DriveMind-V4\delivery\start.ps1  （实际启动实现）
DriveMind-V4\delivery\JUDGE-GUIDE.md
```

启动流程实测：
1. 自动定位解压目录，兼容中文/空格路径；
2. 查找 Python 3.12 / 创建 `.venv` / 安装缺失依赖（首次联网）；
3. 使用包内预构建 `frontend/dist`，无需 Node；
4. 自动读取根 `.env`；
5. 自动选择空闲端口、启动 `uvicorn drivemind.api:create_app --factory`；
6. 健康检查 `/api/v3/health`，打印模式/目录/配置，打开浏览器；
7. 写入实际监听 PID；`停止.bat` 可停止；重复启动/重启已验证；
8. 首次启动失败会打印 `logs/server.stderr.log`（不包含 .env 内容）。

### 实测记录

- 解压路径：`C:\Users\Root Turing\Desktop\DriveMind_V4_Final_Submission\DSH\unpack final 中文 空格\DriveMind-V4`
- 首次自动安装依赖 + 一键启动：在同脚本的先行包 `unpack 中文 空 格 7e8d v3` 上实际成功（venv 创建、依赖安装、启动、页面/API）；最终包 `unpack final 中文 空格` 在已安装依赖的干净目录再次启动成功（脚本/内容一致，仅最终报告/证据与 PID 监听修复差异）。
- 页面 `/`：HTTP 200，返回 415 字节 V4 SPA；
- 健康：`live/all10/configured` 全 true；
- 真实天气 turn：success，工具来源 `real`；真实 DeepSeek usage；
- 快路径：success/fast/`llm_calls=0`；
- `停止.bat` 后端口释放；`start.bat -Port 18892` 批处理启动成功且返回 0；
- 安全包：解压无 `.env`，ZIP 489 文件；评委包 490 文件（+ root `.env`）。\n- 包完整性清单：`ZIP-MANIFEST.json`、`ZIP-CONTENTS.txt`；CRC 通过、无 forbidden 路径；两个 ZIP 均 <200MB。

## 5. 评委预配置与合规

- 评委包根 `.env` 由负责人已有配置生成，仅包含产品必需字段：
  DeepSeek、AMap Web/JS/security、DashScope ASR/TTS 模型/voice、mode/catalog/timeouts/ledger。
- 从未在报告/日志/截图输出密钥值；评委包仅本地交付，不上传 GitHub/公开网盘。
- 安全包完全不含 `.env`；`frontend/dist` 为预构建产物，不包含源 credential。
- 赛事规则如明确禁止预配置凭证，使用安全包 + 评委自行配置；当前按负责人明确授权生成评委包。
- 建议赛事结束后轮换/撤销相关凭证。

## 6. 已知限制/未完成

1. **真实浏览器 A5/语音实机**由 ZCode 负责；本报告不把后端/组件结果冒充真实浏览器成绩。
2. 官方 T0/T/T2、统计窗口、官方题库未知；A4 +55.09% 超内部目标，不能称达标。
3. 真实模型 a2 的 7 条失败、a2_fault independent completion 40%、m6 32/40 均保留，未改冻结数据。
4. 天气仅当前观测；路线无可靠位置时拒绝；模拟车辆/音乐/影片/票务/手册明确标注。
5. 首次启动需要 Python 3.12 与网络安装依赖；已带预构建前端，通常无需 Node。
6. `candidate/v4-f4-final` 最终冻结以总控验收为准；本报告不宣布正式冻结。

## 7. 正式评测启动命令

产物启动后（或任意安装好依赖的源码根目录）：

```powershell
# 评委产品（真实 API）
一键启动.bat

# 官方评测入口（contest = 真实 DeepSeek + Mock 业务）
.\.venv\Scripts\python.exe -m drivemind.evaluate --mode contest --catalog all10 `
  --input judge-turns.jsonl --output answers.jsonl --summary summary.json `
  --ledger .drivemind\judge-ledger.jsonl

# 真实供应商探针（可选复验）
.\.venv\Scripts\python.exe -m evaluation_adapter.live_probe --allow-paid-calls `
  --budget-cny 1.0 --out reports\evaluation\final-delivery\live-probe.json

# 内部量化 suite（示例；逐 suite 运行）
.\.venv\Scripts\python.exe -m evaluation_adapter --suite a2 --mode contest --catalog all10 `
  --allow-paid-calls --budget-cny 100 --budget-ledger .drivemind\live-budget.json `
  --out-dir reports\evaluation\final-delivery\a2
```

## 8. Codex/证据交接

- 证据目录已复制：`reports/evaluation/final-delivery/`（live probe、产品真实 turn、eval 结果、L1/L2、A4-expanded）。
- 原始 JSON/JSONL 及逐条失败均保留；未包含密钥。
- 一键包路径、ZIP SHA256、启动方式、评测命令已在本报告。
- 本报告将提交到独立证据分支供 Codex 读取；不修改 `candidate/v4-f4-final`。
