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
| `npm --prefix frontend run build` | 通过（js 94.61kB / gzip 37.53kB） |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<chromium-1228>/chrome.exe npm --prefix frontend run test:e2e` | **22/22 通过 ×2 轮**：13 项既有全保留（含模拟 404 与真实 dev 配置降级）+ 3 项 WAV + 1 项餐饮/补能 + 5 项 WAV 纯函数单元回归 |
| `powershell scripts/start-v3.ps1 -NoBrowser -Port 8774` | 一键启动：health 200（2s）→ 页面 200 → `map/config` 正确返回 dev unavailable |
| IAB 浏览器实测（8774 dist） | 快路径 23°C→快捷 +1°C→24°C、版本号联动正常 |

## PR #28 CI 失败修复（负责人指派）

CI 47540500648 中餐饮/补能地图测试「预期 3 个标记，实际读取 0 个」：本地侥幸通过、CI 必现。根因是**测试在标记渲染完成前单次读取**——地图渲染链（config 获取 → SDK 脚本加载 → 建图 → 画覆盖物）为异步，其中 `loadAmap` 以 200ms 轮询探测 `window.AMap`，卡片断言先通过而覆盖物尚未绘制。修复（未删除、未放宽任何断言）：

1. `services/amap.ts`：SDK 脚本 `onload` 事件即时 resolve，轮询仅作兜底——消除 200ms 竞态窗口（产品侧延迟同样受益）。
2. 两个地图渲染测试改为**条件等待实际结果**：`page.waitForFunction(() => (window.__amap?.markers?.length ?? 0) === N, { timeout: 10000 })`（路线测试 N=1+1 条折线，餐饮/补能测试 N=3），等待后再执行原逐项断言。

## speech.ts 健壮性修复（负责人指派）与单元回归

纯 WAV 数学抽至 `services/wav.ts`（导入期无 DOM 访问，可单元测试）；`speech.ts` 只保留采集接线。最小修复三处：

1. **零帧异常**：`resampleTo16k([], rate)` 此前会读 `frames[0].length` 抛 TypeError（空录音路径从未走到提示而是未处理 rejection）；现返回空数组，`stop()` 依 `pcm16.length===0` 返回 null → UI「未能录到声音」。
2. **跨帧插值边界**：位置落入帧尾与下一帧首样之间的缝隙 `(len-1, len)` 时，此前钳制到帧尾造成波形台阶；现跨缝插值（帧尾→下一帧首样），缝内与缝后数值连续；任意输入不含 NaN（`Number.isFinite` 兜底归零）。
3. **设备释放顺序**：`stop()` 将封装放入 `try/finally release()`——即使打包抛错（死上下文/OOM）麦克风轨道与 AudioContext 也必被释放。

新增 `tests/v3/wav-encode.spec.ts` 5 项纯函数回归：零帧/全空帧安全、帧内中点插值、精确采样点、跨缝插值（比例 3.5 时位置 3.5 → (尾0.5+首0.25)/2=0.375）、逐字节容器校验。比较容差 4 位小数=PCM16 量化步长（1/32767≈3.05e-5），非断言放宽。

## 高德真实 SDK 探测（负责人批准，脱敏证据）

凭据经负责人本地 `.env` 配置（仅存在性核查：`DRIVEMIND_MODE`/`AMAP_JS_KEY`/`AMAP_JS_SECURITY_CODE`/`AMAP_WEB_KEY` 均 set，未读取、未打印任何值）。探测流程：live 后端（127.0.0.1:8775）→ Playwright Chromium 单次页面加载，**不发送任何 turn、不触发任何服务端付费工具**，等待地图就绪后静置 6 秒采集网络证据（查询串整体剥离，不含密钥）。

**结果：真实地图渲染成功**——北京中心路网、地标 POI、高德 Logo 完整显示，「高德地图 · 真实渲染」徽标、`map-live` 状态可见、无降级提示（截图存 `.drivemind/amap-probe.png`）。

脱敏网络证据（21 个相关请求，全部 200 除注明外）：

| 主机 | 路径（查询串已剥离） | 方法 | 状态 | 类型 | 走代理? |
| --- | --- | --- | --- | --- | --- |
| webapi.amap.com | `/maps` | GET | 200 | application/javascript | 直连 CDN（SDK 主脚本） |
| 127.0.0.1:8775 | `/_AMapService/v3/log/init` | GET | **404** | （空） | **是（serviceHost）** |
| jsapi.amap.com | `/web/init`、`/web_map/get_tile` ×3 | GET/XHR | 200 | application/json | 直连（SDK 自带凭据参数） |
| jsapi-service.amap.com | `/mapsplugincdn` | GET | 200 | application/javascript | 直连 |
| webapi.amap.com | `/theme/v2.0/logo@1x.png` | GET | 200 | image/png | 直连 |
| o4.amap.com | `/style/2.0.2.45/v1/pbf/1_0_s_migrate`、`/icon/2.0.2.45/v1/1_0_s/icons_*` ×4 | GET | 200 | protobuf/png | 直连 |
| jsapi-data1–5.amap.com | `/tile/.../v2/building_region_road_transit/pbf/0/…` ×4、`/tile/.../v2/poi_region_road_transit/pbf/0/…` ×4 | GET | 200 | application/x-protobuf | 直连 |

**关键发现（供负责人/Codex 决策，未自行开放任何代理）**：

1. SDK（样式版本 2.0.2.45）通过 serviceHost 代理**只请求了 `/_AMapService/v3/log/init`（GET，SDK 遥测初始化）→ 404**——超出 Codex 现行白名单（`/v4/map/styles`、`/v3/vectormap`）。
2. 白名单内的两条路径在本次 SDK 版本下**未被调用**：矢量瓦片与样式改由 SDK 直连 jsapi-data*.amap.com / o4.amap.com（请求自带 JS Key 参数）。
3. 404 的 `v3/log/init` 未影响地图渲染（画布可见、瓦片全部 200）。

**选项**：(a) 保持白名单不变——渲染正常，仅 SDK 遥测丢失，零改动；(b) Codex 将 `/_AMapService/v3/log/init` 增补进白名单（上游按其映射规则推断为 webapi.amap.com 同路径，须 Codex 核实）以消除 404；(c) 结合 (a)/(b) 并将 SDK 版本钉住防止后续偏移。推荐 (a) 或 (c)：证据显示白名单差异无功能影响，扩大代理面反而增加凭据泄漏面；最终由负责人决定。

**费用**：全部请求为 JSAPI 地图展示类（脚本/样式/矢量瓦片/图标），属 JSAPI 免费展示配额；未调用任何 Web 服务付费 API；本轮真实费用 **0 元**，请求数 21（单次页面加载，最少化）。

## 真实服务验证状态（如实标注）

- **高德 SDK 真实加载与地图渲染：已验证**（live 凭据单次页面加载，证据见上）。路线/POI 覆盖物渲染基于替身测试（真实业务条目需 DSH live 数据后联测）；SDK 遥测路径 404 待负责人决策（见选项 a/b/c）。
- **百炼新协议（Paraformer/CosyVoice）真实端到端：按授权待 DSH 完成并合并后进行**；本轮未运行任何真实语音请求，未将旧适配器故障当新协议结论。
- **本轮真实费用 0 元**（JSAPI 展示配额 21 请求）；未运行批量付费测试。
- 人工审核状态：ZCode 自写自审，待负责人 PR 审核。

## 待决事项

1. **代理白名单增补决策**（证据见上）：是否为 `/_AMapService/v3/log/init` 开放白名单由负责人决定；前端不做任何代理扩展。
2. 百炼真实端到端在 DSH 适配器合并后补做；届时仅需 live 凭证 + 本分支（前端按 core.md 协议消费，无预期改动）。
3. CI（PR #28）本次推送后以 GitHub 运行结果为准。
