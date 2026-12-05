# DriveMind V3 · S3 前端交接（ZCode / feature/v3-frontend）

冻结基线 `f5c175362f43a9fd60cb1d67160f3ec97886d205`。S3 分工见 S3_TASKS.md；语音与地图公共契约经负责人批准后按 Codex 核心 S3 交接（`feature/v3-core` @ `21eb11d81ccaa6b9fef21d5cb0968eb1aee020b8`，PR #22）对齐。

## 契约对齐（负责人批准 + Codex core.md 为准）

| 接口 | 契约 | 前端消费 |
| --- | --- | --- |
| 地图配置 | `GET /api/v3/map/config` → `{status:"available"\|"unavailable", provider:"amap", js_key, security_service_url}`，no-store | 加载 SDK 前设置 `window._AMapSecurityConfig={serviceHost}`；仅 gcj02 条目上图；不可用/404/加载失败均显式降级并保留结构化卡片 |
| 云 ASR | `POST /api/v3/speech/transcribe`，multipart 单一 `audio` 字段，≤5MiB，WebM/Ogg/WAV/MP3/MP4 | 录音整段上传；200 `{status:"ok",transcript}` 自动按 `input_source:"transcript"` 提交；失败按结构化 reason 提示并降级 |
| 云 TTS | `POST /api/v3/speech/synthesize`，`{text}` 1–300 字符 | 成功播放音频字节；停止播报中止请求、暂停音频并释放对象 URL；失败降级浏览器合成并显示「播报：浏览器」 |
| turn/UI | 沿用 S2 `TurnRequest.ui`（view_id/revision/visible_ids/selected_id）与 `ToolContext.ui_target` | visible_ids 按实际显示顺序上报；视图变更清除过期选中，不猜测沿用 |

本分支后端仍为 S2 基线（无 map/speech 端点），前端对 404 走显式降级；与 core 分支联调用一次性 worktree（`git worktree add ../core-smoke origin/feature/v3-core`，已删除）+ vite 代理完成，未合并、未改动 core 代码。

## 改动清单（人工审核状态：ZCode 自写自审，待负责人审核）

- `frontend/src/v3/Cockpit.vue`：重写编排层。轮次流（含 UI 快照上报、选中失效语义）、语音输入编排（云优先→浏览器降级）、云/浏览器播报（AbortController+URL 释放）、地图条目提取（gcj02 过滤、wgs84 计数）、逐轮元数据（path/llm_calls/tokens/latency）。
- `frontend/src/v3/components/`：新增 `DialoguePanel`（对话线程、麦克风、播报/停止、自动播报）、`VehiclePanel`（权威状态+快捷车控，全部走同一 `/api/v3/turn` 快路径语句，不做客户端写状态）、`MapPanel`（AMap JSAPI 渲染路线/POI、标记带来源标签、降级状态机）、`ResultCard`（按 kind 结构化渲染：route 里程/时长、seat 排号/可选、dining/poi 地址与 price_cny/rating/distance_m，纯文本卡可选中）、`types.ts`。
- `frontend/src/v3/services/`：`api.ts`（turn/health/map config/transcribe/synthesize 客户端，结构化错误映射）、`speech.ts`（MediaRecorder 录音、浏览器识别/合成封装）、`amap.ts`（SDK 加载器，serviceHost 安全代理）。
- `frontend/src/v3/cockpit.css`：座舱布局重写（顶部状态徽标、快捷控制、地图画布、卡片条目、麦克风录音动画）。
- 删除 `frontend/src/v3/ResultCard.vue`（旧位置，被 `components/ResultCard.vue` 取代）。
- `frontend/playwright.config.ts`：加虚拟麦克风启动参数与权限（语音流程可无头测试）。
- `frontend/tests/v3/`：保留原 cockpit.spec.ts（真实 API 快路径+条件+指代回归），新增 voice/map/ui-reference/failure 四组用例与 `helpers.ts`（**标注替身**：仅用于本分支无对应端点时的 UI 验证，不冒充产品证据）。

不属前端范围的文件未改动：`drivemind/**`、`contracts.ts`（生成物，归 Codex）、scripts/。

## 实测结果（Windows 10.0.26300 实机，全部真实执行）

| 命令 | 结果 |
| --- | --- |
| `npm --prefix frontend run typecheck` | 通过（vue-tsc --noEmit，0 错误） |
| `npm --prefix frontend run build` | 通过（dist/index.html 0.42kB + css 4.99kB + js 92.88kB，gzip 36.77kB） |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<chromium-1228>/chrome.exe npm --prefix frontend run test:e2e` | **12/12 通过**（14.5s）：基线快路径/条件/指代回归 1 + 语音 3 + 地图 3 + 界面指代 2 + 失败反馈 3 |
| `powershell scripts/start-v3.ps1 -NoBrowser -Port 8773` | 一键启动通过：自动构建 → uvicorn → `/api/v3/health` 200（2s）→ `/` 200 → `POST /api/v3/turn` 快路径 24°C，0 LLM 调用，0.877ms |
| IAB 浏览器实测（8773 dist 真实服务） | 「查北京天气，如果下雨就开启除湿，无论如何把音量调到40」：晴天除湿跳过、音量 40% 执行，卡片带来源；「第二个」界面指代定位成功并高亮；快捷车控 −/+1°C、±10 音量、除湿/通风/播放/暂停全部经同一入口生效 |
| IAB 浏览器实测（core 分支后端 18901，vite 代理联调） | 快路径 24°C/0 LLM/1.68ms；跨域「查上海天气，然后播放音乐」双卡片；`/api/v3/map/config` 按新契约返回 unavailable 并显式降级；TTS 503 → 「播报：浏览器」徽标 + 停止播报生效 |

期间发现并修复两个真实缺陷：录音 `Recorder.stop()` 先等 `onstop` 而无人调用原生 `stop()` 造成死锁；选中保持逻辑误用 push 后的 computed 导致旧选中泄漏进新视图请求（ui-reference 用例覆盖）。

## 真实服务验证状态（如实标注）

- **高德地图真实渲染：未验证**。本机无 `AMAP_JS_KEY`/安全码，live 模式未配置；SDK 加载、`_AMapService` 代理转发与真实点位绘制只通过了 E2E 替身与降级路径测试。需负责人在已配置环境验收。
- **百炼 ASR/TTS 真实音频：未验证**。本分支无语音端点（S2 后端 404→浏览器降级路径已测）；cloud 200/503/413/415 语义按 core.md 实现，E2E 用替身覆盖。
- **DeepSeek live 模式对话：未验证**（无凭证，未发生任何真实付费调用，本轮真实 API 费用 0 元）。
- 麦克风真实拾音（非虚拟设备）与 Windows 中文 TTS 音色未实机验证；浏览器降级链路已用虚拟设备实测。

## 已知问题与建议

1. Playwright 1.65.1 在本机下载 chromium-1255 失败（CDN 错误），用本地已有 chromium-1228 的 `chrome.exe` 经 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 注入后全部通过；E2E 依赖 `npm run build` 产物，**跑测试前需先构建**（后端服务的是 dist 静态文件）。
2. dev 模式下地图必然降级（`map_available` 要求 live + JS Key + 安全码），这是 core 契约的预期行为；演示时如需真实地图须用 live 配置启动。
3. 快捷车控「舒适」模式无快路径语法（会走慢路径澄清），故快捷按钮只提供除湿/通风；舒适可经文字/语音在 live 模式使用。

## 待决事项（需负责人/Codex/DSH）

1. 集成时由 Codex 再生成 `frontend/src/v3/contracts.ts`（当前本地类型在 `services/api.ts`/`components/types.ts` 内联，与 core.md 线格式一致，无冲突）。
2. E2E 中替身路由（transcribe/synthesize/map config/turn fixture）在 Codex 端点合并后可切换为真实端点回归；建议集成分支保留 404 降级用例。
3. DSH 适配器若不支持浏览器 WebM/Opus，需按 core.md 先给转换方案结论；前端录音格式无需改动（blob 按实际 MIME 上传）。

## 复现

```powershell
npm --prefix frontend ci --no-fund --no-audit
npm --prefix frontend run build
PLAYWRIGHT_CHROMIUM_EXECUTABLE="<chrome.exe 路径>" npm --prefix frontend run test:e2e
powershell scripts/start-v3.ps1 -NoBrowser -Port 8773
# 浏览器打开 http://127.0.0.1:8773
```
