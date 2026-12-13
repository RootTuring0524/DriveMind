# ZCode F1 准备交付报告(2026-12-13)

- 执行人:ZCode(W08 语音 / W09 UI / W14 任务UI / W16 实机)
- 基线核实:管理提交 b32fcb3(=integration/v4-final HEAD),产品树 e19aeb0;`git merge-base --is-ancestor 5f61e48 b32fcb3` 核实 S4 语音修复(真实 16kHz WAV 录制、CI marker 竞态修复)已在基线内
- 合规:全程零付费调用(无 DeepSeek/高德/百炼/浏览器云语音);无远端分支、无推送、无 main 修改;npm ci 仅开源包下载(与既有 setup 流程一致);未提交任何文件到 git(交付物为本地未跟踪文件)
- 交付物目录:`ZCode/handover/v4-f1-zcode/`(本地未跟踪,交总控审查)

## 按负责人 13 项要求逐项

**1. 实际检查的前端源码和真实问题** → `01-frontend-audit.md`
逐行实读 12 个前端文件(1355 行)+ drivemind/api.py(239 行)。A 类缺陷 7 项(语音永久闩死、刷新即丢、零事件通道、行程随最后一轮消失、Vehicle 契约仅 5 字段、无取消/超时/幂等、快捷车控走 NL);B 类 10 项(布局是聊天网页非座舱、技术指标裸露等);C 类 9 项。

**2. 原始目标图片核查情况**
**确认缺失**。task_state.yaml `original_ui_image: missing` 属实:全盘核查 `Desktop/drivemind/` 下 Materials/Reference/Release/testdrive 等目录,仅存在本产品自身验收截图;`Reference/` 目录存在但为**空**。未用任何新搜参考图冒充原图。视觉细节**未冻结**(F-D010),03 号文档为可逆草案。

**3. 智能座舱完整设计方案** → `03-design-system.md`
"Quiet Tech Cockpit"立场(MBUX Zero Layer + 理想分区 + 蔚来车辆可视化 + 小米卡片,反炫技约束);布局/Token/字体/状态色彩语义(真实●绿/模拟●琥珀/估算●蓝/未知●灰/降级●黄,必须配文字)/网格/行驻车双态/分辨率适配。

**4. 高质量布局及交互原型** → `05-prototype/index.html`(自包含 HTML,零网络依赖)
已在真实浏览器验证:1440×900 与 1280×720 截图见 `05-prototype/screenshots/`(SOC 环形仪表、双温区、示意路线+路线概览条、对话+结果卡+确认卡、任务页签场景开关、提醒横幅、Dock 全部呈现)。交互可点:页签切换/行驻车切换/确认卡处置/技术详情抽屉/toast。

**5. 统一视觉规范草稿** → `03-design-system.md` §3(色板/字体层级/圆角/间距/触达尺寸/图标策略/动效约束/地图样式一致性)。

**6. 各业务面板及任务中心设计** → `03` §4-§6(车辆中心/助手/任务中心三页签含待确认、场景、任务、提醒记录四区)+ `04-interaction-design.md`。

**7. 地图、能源和持续任务交互方案** → `04-interaction-design.md`
双层图层(持久 journey + 会话卡片)解决"路线随最后一轮消失";定位三级来源;POI↔地图双向联动;补能"未知"诚实标注;离线示意由后端 offline_sketch 驱动;能源面板全能力驱动,无假开关。

**8. 真实语音交互改进方案** → `07-voice-improvements.md`
核心缺陷确认:`asrCloudDown/ttsCloudDown` 一次故障**会话内永久闩死**(实读 Cockpit.vue:176-178/271-281,四种错误语义混同)。改进:双通道独立状态机 + 后台退避探测自动恢复(30s→300s 封顶);录音 60s 上限+倒计时;麦克风抢占打断;提醒/回复/手动播报三级优先;音乐 ducking;分段时延 ring buffer;离线诚实降级(并指出 Chrome SpeechRecognition 并非本地引擎,离线主兜底是文字输入)。

**9. 前后端公共契约详细反馈** → `02-contract-feedback.md`(已按时供 Codex 12:45 冻结参考)
13 节:会话快照★、事件通道★(核实 v1 已有 /ws/events 先例可复用,cursor 续传必须补)、VehicleTelemetry★(字段级清单)、确定性车控入口★、JourneyPlan★、TaskRecord/ScenarioRule★、语音状态探测★、Notification、ActionConfirmation、错误码+幂等、稳定 ID、dev 注入入口、明确不需要项。全部为新增可选字段/接口,不破坏 v3 /turn 兼容。

**10. 后续需要修改的文件及依赖** → `04-interaction-design.md` §5
新增 `frontend/src/v4/`(stores×5/services×3/components 五域/styles/tokens.css);现有 v3 页面与 34 个测试保留为回归资产;无新增运行时依赖(图标内联 SVG);契约 TS 走既有 openapi-typescript 生成管线。

**11. 浏览器与 Windows 完整验收方案** → `06-acceptance-plan.md`
分辨率矩阵 5 例;新增 E2E 六组(A 会话恢复/B 确认取消拒绝/C 任务中心/D 地图行程/E 语音/F 回归);语音测试合规红线(E2E 永不触真实云);Windows 10 项清单(含已发现的 `.drivemind` WinError 5 权限风险——DSH 基线日志 1 failed/601 passed);测试覆盖缺口 10 项(现状:34 测试全 stub 零外网、viewport 单一、无刷新/恢复用例、tests/integration 为孤儿目录)。

**12. 实际执行的离线检查和测试结果**
| 检查 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `npm run typecheck`(vue-tsc --noEmit) | **通过,零错误** |
| 生产构建 | `npx vite build`(产物入临时目录已删) | **通过**,23 modules,JS 98.84kB/CSS 5.45kB,2.57s |
| 原型渲染 | 真实浏览器 1440×900 + 1280×720 + 页签交互 | **通过**(截图存档) |
| 现有 E2E 冒烟 | `npx playwright test cockpit.spec.ts` | **未执行(环境阻塞)**:基线检出缺 Python venv,webServer 报"系统找不到指定的路径";完整回归留待 F1 候选 CI(G1 门槛),如实记录 |
| 付费调用 | 全程 | **0 次** |

**13. 潜在风险、阻塞及需负责人决定的问题**
- **R1 原图缺失**:视觉冻结被阻塞。选项:①负责人补发原图→按图校准;②豁免并批准 03 草案为准;③维持三栏原则继续,细节后置。
- **R2 契约时间**:12:45 内部目标已到,Codex 冻结若晚于 15:30 高风险新增线,F2 三线并行窗口被压缩。
- **R3 `.drivemind` 目录权限**(WinError 5):Windows 实机风险,建议 doctor 增加写权限预检(DEP-10)。
- **R4 tests/integration 孤儿目录**:含 v1 WS 双 tab 用例,不在 testDir;是否归档请总控定夺。
- **R5 浏览器 ASR 合规**:Chrome SpeechRecognition 实为云引擎(非本地),离线或无 Google 连通时不可用;建议产品文案明确"浏览器引擎"而非"本地",主兜底为文字输入。
- **R6 node_modules 变更**:为验证在 v4-audit 检出执行了 `npm ci`(gitignored,不影响树);E2E 未跑因缺 Python venv。
- **待决问题汇总**:①视觉基准(R1);②任务/场景卡片纳入 A5 指代的 ID 前缀方案(契约 §11 需 Codex 确认);③`GET /speech/status` vs 快照+事件二选一(契约 §7);④tests/integration 归档(R4)。

## 交接与下一步
- 等待:F1 契约冻结 + 正式前端开发授权(F2);
- 收到授权后:按 03/04/07 实施 tokens.css→v4 stores→四面板→任务中心→语音状态机→E2E 扩展,每步带真实浏览器证据;
- 本目录全部文档与原型可随时供总控与 Codex/DSH 查阅。
