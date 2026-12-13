# ZCode F2/F3 交付报告(feature/v4-cockpit,W08/W09/W14/W16)

- 基线:feature/v4-cockpit = 冻结管理提交 689ca94(integration/v4-final HEAD,F1 产品契约 PR#44 已合入,CI 49076149231 success)
- 授权:负责人已一次性批准 F2/F3;task_state.yaml `stage: F2_F3_authorized_pending_release_gate`,`zcode: {branch: feature/v4-cockpit, packages: [W08, W09, W14, W16]}`
- 费用:全程 0 次真实 DeepSeek/高德/百炼/浏览器云语音调用;测试全部 dev + Mock transport + page.route 打桩

## 一、实现范围(全部落在冻结契约上,未新增端点、未手写类型)

| 工作包 | 实现 | 契约依赖 |
|---|---|---|
| W09 三栏座舱 | Quiet Tech Cockpit 正式化:左车辆能源/中地图出行/右助手·任务·行程三页签/底部快捷 Dock;Topbar 含行驻车徽章+速度、时钟、模式、语音健康芯片、技术详情入口;1440×900、1280×720、≤1360/≤1120 断点、全屏网格 | CockpitSnapshot(cursor/vehicle/telemetry/view/journey/tasks/confirmations/services) |
| W09+CAR | 车辆能源中心:遥测 SOC 环(未知→"未知",不冒充 0)、估算续航(仅 JourneyPlan.energy 绑定观测时显示)、能耗/容量、行驻车+车速;双温区(主驾可写,副驾"未接入控制"只读)、音量±(修复边界钳制,5→"音量调到0"而非 -5)、空调模式、音乐;CabinControls 其余字段一律只读+"业务工具待注册"标注,无假按钮 | Vehicle.cabin / VehicleTelemetry / ActionPolicy.fields |
| MAP-06 | 独立持续行程:快照 journey 图层(选中候选路线+停靠点+补能站 marker)与每轮 view 卡片分层,普通对话轮次不覆盖行程;journey_stale 徽章(地图+行程页+Dock);行程页签:停靠点(充电可用/不可用/未知)、能源估算+assumptions、候选路线 verified/conditional/unknown/infeasible + violations/unknowns;地图未配置/故障时本地示意 canvas(ResizeObserver 自适应,角标"本地示意·非实时地图")+ 重试按钮 | JourneyPlan/JourneyStop/JourneyCandidate/EnergyEstimate |
| W14 | 任务中心:进行中/待确认与历史分组;条件与动作以服务端数据渲染(soc_below/motion/time_window、set/adjust_temperature);待确认任务暴露 ActionConfirmation → POST /api/v4/commands(task_id+version+request_id+confirmation_id),409/404 显式文案;TaskRecord.notification → 横幅(urgent 红条);确认/拒绝/暂停/恢复/取消全部走命令端点,UI 不自行授权 | TaskRecord/ActionConfirmation/TaskCommand |
| SAFE | Turn 级确认卡置顶(impact/条件依据/说话人/截止时间/确认·拒绝·取消),沿用 Codex decideTurn 幂等(request_id 按决策缓存),回执六态逐一映射文案 | TurnConfirmation/TurnDecision/TurnDecisionReceipt |
| W08 语音 | 修复 F1 前闩死缺陷:云语音尝试仅受本地失败退避门控(30s→60s→120s→300s 封顶),快照 services.speech_input/speech_output 驱动诚实标签(ready/unverified/degraded/云端未配置)并在服务端观测 ready 时立即复位;芯片明确"浏览器引擎(非本地)"不冒充本地;麦克风抢占打断播报;录音 60s 自动停止+倒计时;取消释放设备(原有保留) | ServiceStatus/ServiceHealth |
| UI-12 | 技术详情抽屉:turn_id/session/耗时/tokens(0 次如实)/计划步骤/实际调用/车辆写操作(前→后,可撤销依据)/服务端 ActionPolicy 全 26 条;气泡内指标收纳为"路径 · ms · 执行详情"一行链接;与座舱完全隔离 | TurnResult.outcomes/actual_calls/operations/usage、CockpitAccess.policies |
| UI-15 | A5 兼容:view_id/revision/visible_ids/selected_id 上报保持;journey marker 选中仅本地高亮,不混入 selected_id | ViewReference |
| W16 | doctor.py 重写:v4 导入+sys.path 自举(无需 PYTHONPATH)、退出码真实、凭证只报存在不读值、真实连通性探测移除(需单独授权);端口冲突文案实测;中文路径+空格+UTF-8 账本写入实测通过(C-06/C-07 Windows 复验) | — |

## 二、验证证据(全部真实执行)

| 项目 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `npm run typecheck`(vue-tsc) | ✅ 零错误 |
| 生产构建 | `npm run build` | ✅ 136.41kB JS / 16.35kB CSS |
| Chromium E2E | `npx playwright test`(dev/live/contest 三后端,凭证清空) | ✅ **42/42 通过**(原 34 项全部保留 + 新增 8 项:行程持久/任务命令/语音恢复/技术抽屉/行驻车/cabin 只读/1440×900 布局) |
| 后端回归 | `.venv312/Scripts/python.exe -m pytest tests/ -q`(Python 3.12.10) | ✅ **702/702 通过**(含 F1 契约与 CLOSE 回归;此前 DSH 日志中 `.drivemind` WinError 5 失败已在 Codex C-06 修复后复验通过) |
| doctor | 3.12 下 `scripts/doctor.py` | ✅ exit 0(3.11 venv 如实 exit 1) |
| 端口冲突 | 占用 8773 后 check_port | ✅ "Loopback port 8773 is already in use or unavailable." |
| 中文路径 | `.tmp-wincheck/中文路径测试 目录/` Ledger 写读 | ✅ UTF-8 往返成功 |
| 截图 | 真实浏览器 dev 模式(见本目录 PNG) | ✅ 1440×900 / 1280×720 / 技术抽屉 |
| 付费调用 | — | **0 次** |

本轮测试曾暴露并已修复的问题(全部留痕):
1. 结果排序下拉溢出遮挡发送按钮(聊天页签 flex 溢出几何缺陷,A5 十项回归抓出)→ 对话/结果两块按 3:1 比例分配固定空间并各自滚动;
2. 语音失败计数为非响应式变量导致降级芯片不更新 → 改为 ref;
3. dev 后端语音状态为 unavailable 时前端误硬门控云端尝试 → 语义修正:服务端状态负责标注与恢复复位,本地退避负责尝试节流(契约"仲裁交后续 UI");
4. 示意画布未随面板尺寸重绘 → ResizeObserver;
5. 测试桩时间戳过期/构造签名不匹配 → 修正。

## 三、边界与如实声明

- 未实现/待协作:场景 NL→结构化预览表单(等 Codex 规则预览端点暴露)、副驾温区等 cabin 写工具(DSH 注册后 UI 即接入)、通知 dismiss 端点(冻结契约未含,横幅仅展示)、任务/场景卡片纳入 A5 指代的第二命名空间(matrix 中"后续阶段开发");
- 行驶态低干扰为 CSS 折叠实现,标注"模拟行驶",不宣称真实驾驶员监测;
- 截图与操作记录来自 dev 模式 Mock 数据,全部带"模拟数据"标签;真实 API 验收等 F5 单独授权;
- doctor.py 属启动公共设施,本次按负责人 W16 授权重写,PR 中已注明请 Codex 复核。

## 四、产物

- 分支:feature/v4-cockpit(1 个实现提交 + SHA 见 PR)
- 变更:frontend/src/v3(Cockpit.vue、cockpit.css、VehiclePanel/MapPanel/DialoguePanel/ResultCard、新增 JourneyPanel/TasksPanel/TechDrawer、api.ts +postTaskCommand)+ frontend/tests/v3/v4-cockpit.spec.ts(新)+ scripts/doctor.py
- 证据截图:本目录 3 张 PNG(1440×900 座舱、技术详情抽屉、1280×720;F4 联调时随分支入库)
