# F1 浏览器与 Windows 完整验收方案(W16 前置设计;现有测试保留为资产)

现状基线(探查代理实测汇总):`frontend/tests/v3` 共 34 个测试全绿路径,viewport 单一 1280×720,全部打桩零外网;`tests/integration/` 存在但不在 `testDir`(playwright.config.ts:25 `testDir: 'tests/v3'`),属孤儿目录需确认;`scripts/doctor.py --check-model` 是唯一真实付费调用路径(手动 opt-in)。

## 1. 分辨率与布局矩阵(UI-16)

| # | 用例 | viewport | 断言 |
|---|---|---|---|
| R1 | 三栏完整形态 | 1440×900 | 左中右三栏可见,地图≥55% 宽,无横向滚动 |
| R2 | 收窄形态 | 1280×720 | 左 280/右 360,地图仍≥55%,Dock 可用 |
| R3 | 全屏 | 1440×900 F11 | 满幅无留白,地图贴边 |
| R4 | 任意窗口拖拽 | 1100×700 → 1920×1080 | 布局自适应,无遮挡无溢出 |
| R5 | 长文本卡片 | 1440×900 | 超长路线名/地址换行,卡片内滚动,不破格 |

实现:`playwright.config.ts` projects 增加 `Desktop-1440`(viewport 1440×900)与现有 1280 并行;全屏用 `page.evaluate(document.documentElement.requestFullscreen())`。

## 2. 新增 E2E 用例(在现有 34 个之上;全部零外网)

**A 组:会话与恢复(UI-14/ROB-09)** — 依赖快照+事件契约
- A-1 刷新恢复:建立会话→set 车控→`page.reload()`→快照恢复断言温度/卡片/行程仍在
- A-2 断线恢复:route.abort 模拟后端停机→顶部"服务未连接"→ unroute→自动重连+快照重拉
- A-3 事件驱动:dev/simulate 注入 vehicle_event→断言车辆面板在无 turn 情况下更新
- A-4 迟到响应:延迟 turn 响应→用户取消→UI 复位可再输入

**B 组:确认/取消/拒绝(SAFE/UI)**
- B-1 确认卡确认→执行成功回显
- B-2 取消→零执行;拒绝→提醒记录出现+抑制标注
- B-3 确认卡过期→状态"已过期"→重新发起

**C 组:任务中心(UI-05)** — 依赖 TaskRecord/ScenarioRule 契约
- C-1 NL 创建场景→预览卡→确认→列表出现(开关 on)
- C-2 开关/删除→事件同步;C-3 触发→任务状态 pending→running→completed 全链
- C-4 新任务/场景卡片指代("取消第一个场景""这个任务怎么了")→ ui.visible_ids 覆盖任务卡(扩展 A5)

**D 组:地图/行程联动(MAP-05/06)**
- D-1 规划路线→下一轮问天气→断言路线仍在地图(持久层)
- D-2 POI 列表↔marker 双向选中;D-3 补能站"未知"徽标;D-4 离线示意切换与恢复

**E 组:语音(见 07 号文档 §4)**:降级/恢复/打断/超时/取消释放,全 stub。

**F 组:回归保护**:现有 34 测试原样保留;testid 变更必须先迁移测试。

## 3. 语音测试合规红线
- 所有 E2E 使用 `--use-fake-device-for-media-stream` + page.route 打桩(现有模式);
- **禁止**任何测试触达 webkitSpeechRecognition 真实服务:统一 addInitScript 注入 stub 覆盖(现有 wav.spec.ts:8-16 模式推广到全部 voice 用例);
- `DRIVEMIND_MODE=dev` + 凭证清空(现有 playwright.config.ts:7-10 机制保留)。

## 4. Windows 实机验收清单(DEP-01..10)

| # | 项 | 方法 | 现状/缺口 |
|---|---|---|---|
| W1 | 中文路径 | 在含中文+空格路径部署启动(如 `C:\测试\DriveMind`) | start-v3.py 无特殊处理但 Python3.12+Node24 默认 OK;需实测 |
| W2 | 一键启动 | 干净目录 `start.ps1 -Install` | 已有;**已知风险**:DSH 证据显示 `.drivemind` 目录 WinError 5 PermissionError(1 failed, 601 passed),需 doctor 增加该目录写权限预检 |
| W3 | 端口冲突 | 预占 8773 再启动 | start-v3.py:27-36 SO_EXCLUSIVEADDRUSE 已有,报错文案需实测确认友好 |
| W4 | 已装依赖离线启动 | 断网 + 已有 venv/node_modules | start-v3.py 总是 `npm run build`(44 行)——离线可过(纯本地)但**首次必须联网**;验收前预装 |
| W5 | 完全干净目录+断网 | 不可行(需 pip/npm),明确标注为"不支持,需先联网安装" | 如实记录,不冒充 |
| W6 | 证书 | health 为 http loopback 无 TLS;若启用 SSL_CERT_FILE 按配置实测 | 低风险 |
| W7 | 配置≠可用 | doctor 输出与 health `configured` 分项对照,启动后 UI 显示服务分项状态 | DEP-09,需新增 doctor 分项 |
| W8 | 启动失败诊断 | 故意断 key/占端口/坏 venv 三种故障,记录诊断输出 | DEP-10 |
| W9 | ZIP 排查 | package_release.py 产物内 grep 密钥模式 + 无 venv/node_modules 断言 | DEP-01 |
| W10 | 冻结评审 | 每阶段产物 SHA 记录 + CI 通过截图 | G1 门槛 |

## 5. 验收证据规范
- 每用例:实际命令+退出码+关键断言输出(截图仅辅助,不作为功能证据);
- 失败原样保留(不重跑覆盖),与 EVAL 系列一致;
- 全部测试在凭证清空环境运行(playwright.config 现机制),doctor.py 默认不带 --check-model。

## 6. 需负责人/总控决定事项
1. `tests/integration/` 两份 spec 是否归档(当前不在 CI 范围,含 v1 WS 覆盖);
2. viewport 矩阵是否进 CI(时长代价)或仅验收阶段执行;
3. Windows 实机由谁执行窗口(F5 授权时)。
