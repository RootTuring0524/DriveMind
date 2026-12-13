# F1 前端源码审计报告(实际逐文件阅读,非文档推断)

- 审计对象:b32fcb3 检出(v4-audit 目录,产品树=e19aeb0 初赛唯一基线,含 S4 语音修复 5f61e48 —— 已用 `git merge-base --is-ancestor` 核实 5f61e48 在基线中)
- 审计时间:2026-12-13 上午(本地)
- 方法:逐行阅读下列全部文件 + 实际产品截图比对 + 后端路由清单核对 + 全仓 grep 事件通道/快照端点

## 一、实际读取文件清单

| 文件 | 行数 | 说明 |
|---|---|---|
| frontend/src/v3/Cockpit.vue | 353 | 唯一座舱页:轮次流程/选择指代/地图数据派生/语音收播全部内联 |
| frontend/src/v3/cockpit.css | 121 | 全部视觉 |
| frontend/src/v3/components/DialoguePanel.vue | 106 | 对话+输入+麦克风 |
| frontend/src/v3/components/VehiclePanel.vue | 60 | 车辆状态 |
| frontend/src/v3/components/MapPanel.vue | 109 | AMap 渲染 |
| frontend/src/v3/components/ResultCard.vue | 110 | 结构化卡片 |
| frontend/src/v3/components/types.ts | 23 | 前端类型 |
| frontend/src/v3/services/api.ts | 160 | HTTP 客户端 |
| frontend/src/v3/services/speech.ts | 164 | 录音/浏览器兜底 |
| frontend/src/v3/services/wav.ts | 71 | 16k PCM16 WAV |
| frontend/src/v3/services/amap.ts | 78 | AMap loader |
| frontend/src/v3/contracts.ts | 787 | OpenAPI 生成(不手写,正确) |
| drivemind/api.py | 239 | v3 全部端点:health / turn / map/config / map代理 / transcribe / synthesize |

后端仅 6 个端点(grep 核实,`backend/api/` 的 admin/chat/events 等是 v1 时代遗留,v3 只有 drivemind/api.py 中 6 个)。**无** session snapshot、**无**事件流(SSE/WS,全仓 grep `EventSource|WebSocket|stream` 无 v3 实现)、**无** vehicle state GET、**无**确认/任务/通知端点。

## 二、已实现且可复用的资产(决赛要保留的底盘)

1. **单一权威入口**:一切经 `/api/v3/turn`,前端零本地状态写——符合 V4 架构红线,保留。
2. **UI 指代闭环**:前端上报 `view_id/revision/visible_ids/selected_id`(真实渲染顺序),后端解析"这个/第N个"——A5 的根基,保留并扩展到任务/场景卡片。
3. **稳定 ID 方案**:`步骤ID.业务ID`,卡片 key 稳定,wgs84 不上地图(诚实标注)。
4. **来源与降级标注**:mock/real/cache/simulator 四源 + degraded 提示;模式徽章 dev/live/contest。
5. **语音硬件链路**(S4 修复后):16kHz 单声道 PCM16 WAV、ScriptProcessor 采集、suspend resume、600ms 首帧等待、cancel 释放设备、5MB 上限、404/501 显式 missing 语义。
6. **地图加载契约**:同源安全代理 serviceHost、12s 超时、失败显式三态(unconfigured/error/ready)。
7. **生成契约管线**:OpenAPI→TS,`scripts/generate-v3-contract.py` 存在。
8. **浏览器自动化**:Playwright 多 spec(覆盖缺口见 06 文档)。

## 三、问题清单(按严重度)

### A 类:决赛 P0 直接挡路

- **A1 语音一次故障永久闩死(VOICE-03)**:`asrCloudDown`/`ttsCloudDown` 置 true 后无任何复位路径(仅刷新页面)。且语义混淆:
  ::code-comment{title="[P0] 语音降级永久闩死" body="ttsCloudDown 置 true 后整个会话没有任何恢复路径(仅刷新页面);blob 为 null 涵盖了网络失败、404 端点未部署、临时 5xx、content-type 异常四种语义完全不同的情形,全部被当作永久故障处理。需要状态机+后台探测恢复(方案见 07-voice-improvements.md)。" file="<本机目录>\\Desktop\\drivemind\\v4-audit\\frontend\\src\\v3\\Cockpit.vue" start=176 end=178 priority=0}
  ::code-comment{title="[P0] ASR 降级同样闩死" body="recognizeFile 对 missing(网络不可达/端点未部署)与 unavailable(临时故障)统一执行 asrCloudDown=true,一次网络抖动即永久放弃云端识别,违反 VOICE-03 失败后恢复重连。" file="<本机目录>\\Desktop\\drivemind\\v4-audit\\frontend\\src\\v3\\Cockpit.vue" start=271 end=281 priority=0}
- **A2 刷新即全丢(UI-14)**:onMounted 只调 health;无 snapshot 端点可调,turns/view/vehicle/行程/任务全空。评委刷新页面后座舱变空壳。
- **A3 无事件通道(ROB-09/CAR-13/NEW-02)**:模拟车速/位置/低电量/任务触发/主动提醒前端全部不可见;车辆状态只在 POST /turn 后更新。事件引擎(NEW-02)即使后端做好,现有前端也无法呈现。
- **A4 持续行程随最后一轮消失(MAP-06)**:地图与结果卡片都派生自 `last.answer.view`,下一轮问天气时路线、补能站从地图上消失。违反"持续行程不能仅依赖最近一轮对话结果"。
- **A5 Vehicle 契约仅 5 字段**:contracts.ts `Vehicle`={revision,temperature_c,volume,climate,playing}。SOC/续航/能耗/行驻车/车速/位置/双温区/座椅/车窗/氛围灯全部缺失——UI-04 车辆能源面板无米下锅。
- **A6 无请求取消/超时/幂等(UI-13/ROB-07)**:postTurn 无 AbortController、无超时、无 client_request_id;慢轮次期间输入框/麦克风全被 busy 闸死,无法取消,只能等浏览器默认超时(可达分钟级)。
- **A7 快捷车控走自然语言**:VehiclePanel 拼中文句进 /turn,依赖措辞、产生对话气泡噪声、3→10 域评测有误入慢路径风险。需 §4 确定性车控端点(契约反馈已提)。

### B 类:产品观感与交互(决赛竞争力)

- **B1 布局形态是"聊天网页"而非座舱**:2 栏(对话 1.7fr 主导),地图 240px 高缩在右下(cockpit.css:101)。与"地图成为主要区域"(UI-03)相反;与三栏草案(车/图/助手+底部 dock)不符。实测截图见 Materials/screenshots/s4-windows-live-cockpit.png。
- **B2 技术指标裸露在气泡内(DialoguePanel:78-83)**:每条回复显示"模型调用 N 次 · 输入/输出 tokens · 352603ms"。评委要看的数据与驾驶员要看的界面没有分离(违反 UI-12/W14 行驻车低干扰)。
- **B3 视觉体系未建立**:无设计 token、无层级网格、字号 16px 密排、通用 web 表单观感;车辆面板是 4 个文本格子,无 SOC 环、无温度拨片、无能耗曲线等座舱语汇。
- **B4 结果卡片领域化不足**:ResultCard 仅通用列表;extraAttributes 直接裸印英文 attribute key(ResultCard.vue:95-97);无天气卡/补能卡/停车卡/媒体卡/任务卡的专用形态;条目无"导航去这里/加入途经点"等动作(BIZ-06 联动缺口)。
- **B5 对话无加载过程感**:busy 只有"正在处理…"一行;无步骤级反馈(outcomes 数据在响应里都有,但只在完成后一次性出现)。慢轮次体验接近挂死。
- **B6 地图交互贫弱**:无定位起点(MAP-01,默认北京天安门)、无 POI 列表与地图双向联动面板(MAP-05 目前仅 marker click→卡片高亮,无反向 hover/pan)、无补能站图层、无路线备选切换、无"回到行程"按钮、加载失败无重试按钮(MAP-10)。
- **B7 行驻车无差异(UI-07)**:不存在 drive_state 概念;行驶中依旧全功能密集界面。
- **B8 语音体验机械**:无录音音量反馈、无识别中间结果(interimResults 开了但 UI 不显示)、无打断播报的麦克风抢占、无提醒播报优先级、无录音超时(VOICE-04)、浏览器识别不可取消。
- **B9 通知不存在**:无提醒中心/横幅/toast/角标体系(UI-06 无落点)。
- **B10 窄分辨率适配只到 900px 断点**:1280×720 未实测;`.cockpit` max-width 1320px,全屏时两侧留白,不是座舱满幅形态。

### C 类:健壮性细节

- **C1 notice 单槽位覆盖**:全局一个 notice 字符串,新消息冲掉旧消息(录音失败、轮次失败、地图 WGS84 提示共用)。
- **C2 amap loader 无重试**(MAP-10):加载失败终态,无手动重试。
- **C3 fetchHealth 仅启动一次**:后端重启后前端无感知,直到下一次 turn 失败;顶部"连接未确认"不会自动更新(ROB-05)。
- **C4 health 3.5s 超时硬编码**,启动慢的机器上首屏误报"服务暂未连接"。
- **C5 speaking 状态在浏览器兜底时`:speaking` 属性传递正常,但云端播放 `onerror` 与 `onended` 双触发时 resetSpeaking 幂等(无碍);audio 元素不释放(仅 revoke URL,元素引用置 null,可接受)。
- **C6 排序选择器在 view 变化时重置为 original**(Cockpit.vue:131),若用户正以"价格排序"浏览被静默重置——应在同 view_id revision 内保留。
- **C7 DialoguePanel welcome 快捷按钮 3 条硬编码查询**——可作为设计"建议指令"体系的雏形,但需数据驱动。
- **C8 `micReady` 只检测 API 存在**,不检测权限被拒后的状态;权限拒绝时 startRecording 静默返回 null → "麦克风不可用,请使用文字输入"(可用但首次无引导去开权限)。
- **C9 录音无最大时长**:5MB≈160 秒上限只在事后报错,应自动停止+倒计时(VOICE-04)。

## 四、与决赛目标差距总评

当前前端 = 合格的评测界面(A1–A5 兼容底盘扎实),但作为"智能座舱产品"完成度约 30%:布局、视觉、车辆能源、持续地图、任务中心、主动提醒、行驻车差异、语音体验七项全部需要成体系重建;好在一/oring 架构(单一权威入口+生成契约+稳定ID)完全正确,重建是"换皮+扩状态层",不是推翻重写。

预计 F2/F3 阶段工作量(供排期):状态层重构(事件驱动 store)≈ 核心;四面板重建 + 设计体系;任务/场景/通知中心新增;语音状态机重写;E2E 扩到 ~40 用例。详细方案见 03/04/07 号文档。

## 五、Windows 启动与测试概览(细目见 06 号文档)

- `scripts/start-v3.ps1 / start-v3.py / doctor.py` 存在(探索代理汇总中,待补细节)。
- Playwright spec 9 个文件,viewport 与覆盖缺口汇总中。
- 未发现任何前端测试/启动脚本在正常路径触发真实付费调用(汇总中复核)。
