# DriveMind V3 · S4 前端交接（ZCode / fix/v3-s4-frontend）

统一基线 `15adae30d97fd218113155952baed2ccc8da7167`（含 S3 集成与回归修复 #25/#26）。本分支仅改 `frontend/` 与本交接文件，未触碰核心契约、后端业务与其他 Agent 文件。

## D-006 WAV 录音（本轮核心交付）

`frontend/src/v3/services/speech.ts` 重写录音路径：

- **真实 16kHz 单声道 PCM16 WAV**：AudioContext 捕获（suspended 时显式 `resume()`，headless/自动播放策略下可用），ScriptProcessor 累积单声道浮点帧（4096 样本/块，Node 已弃用但全浏览器可用，注释中说明 AudioWorklet 迁移路径）；线性插值重采样至 16kHz；手工封装标准 RIFF/WAVE 头（PCM、mono、16000Hz、16bit、byteRate 32000）。
- **正确 MIME/文件名**：blob type `audio/wav`；`services/api.ts` 按 blob 类型派生扩展名并以 `input.wav` 作为 multipart 文件名上传（音频部分 `Content-Type: audio/wav`）。
- **取消与设备释放**：录音中显示 ✕ 取消按钮（`mic-cancel`）；取消丢弃帧并停止全部 track + 关闭 AudioContext，不上传；成功路径同样释放设备。E2E 通过注入 getUserMedia 钩子断言所有 track `readyState==='ended'` 且无 transcribe 请求发出。
- **空录音**：极短点击先轮询等待首帧（≤600ms）而非直接判空；仍无样本返回 null，前端提示「未能录到声音」。
- **5MiB 上限**：客户端预检（16000Hz×16bit≈32KB/s，超限提示不上传），服务端 413 语义映射保留。
- **降级链保留**：云 ASR 失败→浏览器识别（复用提示「改用浏览器识别」）；TTS 云失败→浏览器合成并标注「播报：浏览器」；麦克风/识别不可用→纯文字。结构化失败原因（413/415/503/504/cross_origin→中文提示）不变。

## 高德地图

- 地图配置消费 `GET /api/v3/map/config`（serviceHost 代理模式，no-store）；仅 gcj02 条目上图；降级三态（unavailable/404/SDK 加载失败）保留。
- **新增餐饮/补能卡片渲染回归**（fixture 替身，map.spec）：dining 条目渲染 ¥价格/评分/距离/地址/来源标签，energy 充电站（kind poi）渲染地址与距离（3.2 km 格式化）；三条目作为带来源标签的标记上图。覆盖 S4_TASKS 中「餐饮和补能卡片」要求（dev base3 不加载十域工具，故用标注替身；DSH 真实数据上线后无需前端改动——线格式经 attributes 扩展，contracts.ts 未变）。
- **真实探测：待凭据（见下）**。负责人已批准本轮经协调的最少浏览器探测；但截至交接时，仓库根 `.env`、shell 环境变量、Windows 用户/机器级环境变量中均未找到 `AMAP_JS_KEY`/`AMAP_JS_SECURITY_CODE`（仅做存在性检查，未读取任何值）。已向负责人报告，凭据就绪后立即执行：live 启动→页面加载→采集 SDK 实际请求路径/内容类型（不含密钥值）→与代理白名单（`/_AMapService/v4/map/styles`、`/v3/vectormap`）对照→缺失路径以网络证据报 Codex，不自行开放任意代理。

## 实测结果（Windows 10.0.26300 实机，全部真实执行）

| 命令 | 结果 |
| --- | --- |
| `npm --prefix frontend run typecheck` | 通过（0 错误） |
| `npm --prefix frontend run build` | 通过（js 94.55kB / gzip 37.50kB） |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<chromium-1228>/chrome.exe npm --prefix frontend run test:e2e` | **17/17 通过 ×2 轮**（24.2s / 36.1s）：13 项既有全保留（含模拟 404 与真实 dev 配置降级两项地图测试）+ 3 项 WAV + 1 项餐饮/补能 |
| `powershell scripts/start-v3.ps1 -NoBrowser -Port 8774` | 一键启动：health 200（2s）→ 页面 200 → `map/config` 正确返回 dev unavailable |
| IAB 浏览器实测（8774 dist） | 快路径 23°C→快捷 +1°C→24°C、版本号联动正常；录音取消按钮逻辑在 E2E 确定性覆盖（IAB 无麦克风权限，走降级链属预期，未见错误提示） |

E2E 期间修复的问题：headless 下 AudioContext 默认 suspended 导致 `onaudioprocess` 不触发（显式 resume 修复）；极短录音在首帧到达前停止判空（改轮询宽限）。WAV 二进制断言（RIFF/WAVE/fmt/PCM/mono/16000Hz/16bit/data 长度一致性）在测试内逐字节校验。

## 真实服务验证状态（如实标注）

- **高德 SDK 真实加载与代理：未验证，待凭据**。本机任何位置均未发现配置；探测流程与对照清单已就绪，属本分支唯一待办。
- **百炼新协议（Paraformer/CosyVoice）真实端到端：按授权待 DSH 完成并合并后进行**；本轮未运行任何真实语音请求，未将旧适配器故障当新协议结论。
- **本轮真实 API 调用 0 次，费用 0 元**；未运行批量付费测试。
- 人工审核状态：ZCode 自写自审，待负责人 PR 审核。

## 待决事项

1. **AMAP_JS_KEY / AMAP_JS_SECURITY_CODE 配置位置**：请负责人在仓库根创建 `.env`（`DRIVEMIND_MODE=live` + 两项密钥；`.gitignore` 已忽略，不会提交）或告知已配置位置；我随即执行真实探测并补充网络证据。
2. 若真实 SDK 请求超出代理白名单的路径，按 S4_TASKS 由 Codex 依据我的网络证据决策，前端不做任何代理扩展。
3. 百炼真实端到端在 DSH 适配器合并后补做；届时仅需 live 凭证 + 本分支（无前端改动预期）。
