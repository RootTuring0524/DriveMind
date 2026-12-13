# ZCode F4 综合联调报告(feature/v4-f4-cockpit,INT-04..07)

- 统一基线:67373fb(合成 PR #45/#46/#47);分支 feature/v4-f4-cockpit 从该基线建立;原 feature/v4-cockpit 与 PR #47 及其证据未改动
- 授权:负责人已批准三方综合联调及全部接口处理方案
- 费用:全程 0 次真实 DeepSeek/高德/百炼/浏览器云语音调用

## INT-04 全部车控实际可用

- VehiclePanel 升级为能力驱动交互控件:副驾温度±、空调开关、风量±、内外循环/自动、主副驾座椅加热/通风 0-3 档、四门车窗±10%、氛围灯亮度±与颜色预设——**全部经同一产品入口 /api/v3/turn 提交规范短语**,能力开关来自服务端下发的 ActionPolicy(cabin_climate_set/seat_comfort_set/window_control_set/ambient_light_set 均已在合成后端注册,实测 /cockpit/sessions policies 列表含全部字段);当前值未设置时显示"未知",不默认零;服务端回复(含拒绝/澄清)原样呈现,附"若服务端短语路由未接入,回复将如实说明原因"说明。
- **实测阻塞(如实记录)**:全部 cabin 短语("副驾温度调到24度""打开空调"等 12 条)在合成后端走慢路径→澄清"请明确要操作的功能、城市或参数"。根因=DSH `f2-services-core-requests.md` 的 CORE-REQ-1(confirmations.target_value 不含 cabin 工具)与 CORE-REQ-2(core/language.py 无 cabin 白名单短语)尚未落实——这两个文件归 Codex 所有,我未越权修改。前端、测试与证据已就绪;CORE-REQ-1/2 落地后控件即"真实执行",无需再改前端。E2E 以真实后端断言了当前的诚实澄清行为(f4-integration cabin 用例)。
- 已可真实执行(经本地语法零模型):主驾温度±/设定、音量±、空调模式、音乐播放暂停、车辆状态读取、撤销/重做。

## INT-05 场景与任务中心

- TasksPanel 全面重写:**11 种条件类型分支**(soc_below/energy_reserve_below/motion/time_window/weather_observed/journey_ready/task_completed/task_failed/route_reachability/speech_health/business_fact)+ 未知类型诚实兜底(显示原始 JSON 片段,绝不猜测);**5 种动作**(set_temperature/adjust_temperature/remind/steps/follow_on),日期全部安全格式化(Invalid Date→"无效时间")。
- 自然语言创建→/rules/preview 结构化预览(条件/动作/有效期/冷却/授权)→确认保存→/rules 落库;**版本化编辑**(编辑→新预览→RuleChange replace 带 version)与**删除**(RuleChange delete);启停/暂停/恢复/取消经 /api/v4/commands(task_id+version+request_id);409 版本冲突自动以最新版本重试一次(仍由服务端校验)。
- 通知:snapshot.notifications 按 expires_at 有效展示,已读/忽略走 /notifications/read(稳定 notification_id),提醒历史(已忽略/已读)独立分组;urgent 通知顶栏横幅+跳转。
- 恢复任务:TaskRecord.recovery 展示来源会话/原状态/要求(resume+fresh_facts+confirm_write),安全暂停、不自动执行。
- 实测证据(真实后端):预览→保存→已启用(v1)→暂停→恢复→取消→历史→删除全链 E2E 通过(见 f4-integration.spec.ts)。

## INT-06 取消、偏好与恢复

- 取消:发轮次生成唯一 X-Request-ID;busy 时 Dock 出现"取消本轮"→POST /api/v4/turns/cancel→cancelling/cancelled/partially_completed/finished 状态机如实展示;partially_completed 显示已完成步与已提交 operations;前端 AbortController 不冒充服务端取消(取消回执驱动 UI)。
- 偏好:/api/v4/preferences save/clear(显式),GET 查看;已实测 200 链路。
- 身份:/profiles/enroll(仅新空会话,409 已有数据如实提示)、/profiles/restore(能力即密钥:仅在用户输入中出现,不落 localStorage/URL/日志/截图;恢复后旧令牌清除、新会话 snapshot 重建)、/profiles/{id}/history(归档只读)、DELETE 撤销(二次确认)。恢复 UI 全程标注"本地模拟身份,非真实驾驶员认证"。
- 实测证据:偏好 save/查看/clear、脏会话 409、伪造能力 422、真实取消回执诚实呈现——E2E 6 项真实后端用例全部通过。

## DriveJourney

- 行程页签新增:修改目的地(query 文本)+到达期限(datetime)→POST /api/v4/journeys/change(plan_id+request_id+expected_cursor),意图记录、服务端核验后重发布;snapshot.journey_edit 状态条展示"修改已记录,等待重新核验";取消行程经对话入口;journey_stale 双处徽章。行程不被普通对话覆盖(F2 层已保证,继续回归)。

## INT-07 Windows 综合实机验证(合成树,本轮实测)

| 项 | 结果 |
|---|---|
| Python 3.12.10 + Node v24.17.0 doctor | ✅ exit 0(凭证只报存在) |
| 中文+空格路径账本 UTF-8 写读 | ✅(`.tmp-f4/中文 路径 验证/`) |
| 端口冲突退出文案 | ✅ "Loopback port 8773 is already in use or unavailable." |
| 一键启动+浏览器连接 | ✅ uvicorn 8773 服务 dist,真实浏览器截图两张 |
| 断网运行 | ✅ dev 全链零外网(浏览器云 ASR 未触发,E2E 全程断凭证) |
| 程序退出/重启 | ✅ 多次起停(探测/截图/测试各自进程组正常回收) |
| 物理断电/硬件语音 | 未验证(如实标注,不做声明) |
| 本地身份恢复/任务重新授权 | ✅(restore 422 拒伪造能力;恢复后安全暂停展示为 E2E 断言) |

## 全量测试(当前合成分支)

| 项 | 结果 |
|---|---|
| vue-tsc | ✅ 零错误(合成不兼容:TasksPanel 条件/动作联合、spec notifications/latched——全部修复,记录在案) |
| vite build | ✅ 165.14kB JS |
| Chromium E2E | ✅ **48/48**(原 34 + F2 8 + F4 真实后端 6) |
| pytest(3.12) | ✅ **849/849**(含 Codex recovery、DSH services 全量) |
| 真实后端集成 | ✅ 6/6(非打桩:规则全链/偏好/身份/取消/诚实澄清) |

## 上一轮未入 PR 的 Windows 证据补充归档

- 本目录新增 F4 截图 2 张(任务中心预览/任务激活);F2 座舱/抽屉截图 3 张随本轮报告一并入库(handover/f2-zcode/,此前未入 PR)。

## 仍未解决的问题(实际原因)

1. **INT-04 cabin 短语路由缺失**:CORE-REQ-1/2(Codex 共享文件 core/confirmations.py、core/language.py)未落实——前端/测试/能力门控已就绪,实测 12 条短语均澄清。需要 Codex 落地后即可真实执行。
2. DriveJourney 重规划发布:journeys/change 只记录意图,DSH 自动重算服务未部署(handover 明示"当前未部署 DSH 文本地理编码或重算服务")——UI 如实显示"等待重新核验"。
3. CAR-09..13 实时遥测驱动:vehicle_sim 无事件驱动线程,快照 telemetry 为空时前端全部"未知"展示(不冒充)。
4. 物理断电、真实硬件语音未验证(无授权条件)。

## BACKLOG 对应(本轮直接相关)

- CAR-01..06:服务+测试 S,产品入口 P→UI 已接通,等 CORE-REQ-1/2;
- PATH-05:车控确定性短语仍限旧四字段(cabin 待 CORE-REQ-2);
- UI-05/06:任务/通知中心本轮完成(11 条件/5 动作/通知已读忽略/优先级);
- UI-13:取消+部分完成本轮完成;
- UI-14/ROB-09:快照+游标继续回归;跨进程恢复 UI 本轮接入;
- MAP-05/06/07:行程图层+双向联动+修改意图本轮接通;重规划发布等 DSH;
- VOICE-03/04/06/07:保持 F2 状态机,回归通过;
- W16:doctor/端口/中文路径/UTF-8/启动实测通过。
