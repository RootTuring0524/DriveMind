# F4 CLOSEOUT — ZCode 交付报告(前端、产品闭环及 Windows 综合验收)

- 分支:feature/v4-f4-closeout-zcode;共同基线 a878a2d286e3980b193687fced831326a10026a9(tree 0b83f0c8…)
- 工作区:独立 worktree `drivemind/zcode-closeout`(旧 feature/v4-f4-cockpit、PR #47/#50 及历史证据未动)
- 费用:全程 0 次真实 DeepSeek/高德/百炼/浏览器云语音调用;未充值/未探测余额/未运行 doctor --check-model
- 本报告配套:REMEDIATION-MATRIX.md(205 项中 ZCode 职责范围逐项证据)

## 1. 任务 A:409 版本冲突安全整改(最高优先级,已完成)

Codex 最后一轮在本地未提交的修复未进入基线;由本分支重新实现等效安全整改,覆盖**全部**带版本/游标的写操作:

| 写操作路径 | 整改后行为(409 时) |
|---|---|
| 任务命令 runTaskCommand(/api/v4/commands) | **移除了此前"自动用最新版本重试一次"的逻辑**;409 → 不自动重发、不换 request_id、不继承旧确认;`syncCockpit(true)` 拉取服务端权威状态;notice 明示"任务状态已变化(版本冲突),未执行本次操作……请核对后重新操作;如需执行将重新确认" |
| 确认决策 decide(/api/v4/confirmations/decision) | 409 → 清除本地缓存的决策 request_id(用户下次点击是全新显式决策),刷新,提示"确认状态已变化(版本冲突),本次未执行……重新确认或拒绝" |
| 规则替换 replaceRuleFrom(/api/v4/rules/change replace) | 409 → 不重发;提示+刷新 |
| 规则删除 deleteRuleFrom(delete) | 409 → 不重发;提示+刷新 |
| 行程修订 onJourneyChange(/api/v4/journeys/change) | 409 → 修改意图丢弃(不自动以新游标重挂);提示"……本次修改未记录……重新修改";刷新 |

- 网络异常(RequestError status 0)与 409 分支完全分离,不把安全冲突当网络故障。
- **端到端证据**(`f4-closeout-integration.spec.ts::409 version conflict refreshes state and never auto-retries`):真实后端建规则(active v1)→ 冻结快照轮询(API 自身合法空响应)→ 会话外以真实 API 将任务推进到 v2 → UI 仍显示 v1 时点击暂停 → 服务端 409 → 断言:①commands 仅发出 **1 次**(3 秒窗口无第二次写入);②notice 三段文案齐备;③解除冻结后 UI 显示服务端权威状态"已暂停"。历史错误自动重试逻辑已删除并有回归保护。

## 2. 任务 C:唯一远端失败 E2E 修复 + 十项真实后端用例

失败用例:`cabin phrase on the real backend gets the honest clarify reply`。**复现与取证**:合成候选(PR#48 合入 DSH 服务成果)注册了可信 fast_match(副驾温度/空调/风量/循环/座椅/车窗/氛围灯),实测"副驾温度调到23度"走 fast 路径**真实成功**(Operation 写入、状态变更、幂等回执)。旧断言(诚实澄清)已过时。

- 按指令将该用例**升级为真实成功断言**(f4-integration.spec.ts,附变更原因注释);独立模糊表述澄清用例保留("副驾温度升到25度"→ 待澄清)。
- 新增 13 个真实后端浏览器用例(f4-closeout-integration.spec.ts,**全部通过**):
  1. 合法车控真实执行(产品入口→fast→回复→面板状态更新,驱动温不变)
  2. 模糊表述独立澄清(升到25度)
  3. 疑问句确认前无写入("把主驾温度调到26度?"→确认话术,温度/版本不变)
  4. 乘客字段级越权拒绝(主驾加热→failed,零状态变化)
  5. 混合字段原子拒绝(乘客发"主驾和副驾座椅加热调到2档"→failed,两座椅均未知)
  6. 驻车未知拒绝车窗(需已核验的驻车状态)
  7. 行驶遥测注入→行驶徽章/SOC 66/40km/h 显示,车窗仍拒绝(遥测 UI 联动,任务 E)
  8. 同 X-Request-ID 重放单回执零重复写(rev 不变);同 ID 异内容 409 id_conflict
  9. 409 冲突安全(任务 A 用例,见上)
  10. 场景确认执行链:注入驻车遥测→规则触发→待确认(确认前温度不变)→确认→温度 24°C
  11. 场景确认拒绝链:双规则独立触发→拒绝→温度不变
  12. 行程修订消费者防御:无行程时无伪造表单;API 直发 409;空态保留
  13. 身份恢复成功路径(见 §5)

**过程中发现并修复的真实产品缺陷**:
- 任务"拒绝"按钮未携带 confirmation_id → 服务端 422 confirmation_invalid(SAFE-03 绑定要求);已修复为绑定提交。
- 身份登记标志刷新后丢失(enrolled 未从本地初始化);已修复(恢复能力密钥仍不入存储)。
- 已登记身份的偏好启动时不加载、表单不回填;已修复(onMounted 加载+watch 回填)。

## 3. 任务 B:车辆控制真实接线

- 全部 cabin 控件(双温区/空调开关/风量/循环/四座椅/四车窗/氛围灯亮度+颜色预设/音量/媒体/撤销重做)经统一 /api/v3/turn 提交规范短语,能力门控取自服务端 ActionPolicy,未知值显式"未知",回执/Operation/快照驱动界面,无本地乐观写。
- 实测矩阵(fast 成功/clarify/failed-权限/failed-驻车)见上节用例 1-8;对乘客越权、混合原子拒绝、驻车限制给出服务端原话展示。

## 4. 任务 D:DriveJourney

- 消费者侧完整:独立行程图层+概览条+行程页签(停靠/能源估算/候选四态/未知标注)+修改目的地/到达期限表单+journey_edit 状态+stale 徽章+取消经对话入口+409 防御(§1)+无行程空态防御(用例 12)。
- **如实依赖**:自然语言创建行程与 plan_intent/plan_edit 的 API 入口在当前候选未接(在 Runtime/API 层,归 DSH;其 closeout 分支本轮尚无新提交)。已按指令完成消费者逻辑与独立防御测试,DSH 接口落地后即可联合验证;无可信数据时不造任何路线/价格。

## 5. 任务 F:任务、取消、身份及恢复

- 场景/任务/提醒/通知闭环:§2 用例 9-11 + f4-integration 规则全链(预览→保存→暂停→恢复→取消→版本化删除)。
- 取消:回执驱动状态机;前端 abort 不冒充服务端取消(cancel receipt honesty 用例:finished 时明确"取消前已正常结束")。
- **恢复成功路径**(新用例):UI 登记(能力单次展示)→ 专用档案会话(偏好+规则+关闭会话)→ capability 恢复出新会话/新令牌 → 陌生令牌 403 → UI 挂载恢复会话后身份状态与档案偏好回填 → 恢复密钥不入 web 存储断言。错误凭据 422 拒绝用例保留(f4-integration)。
- 恢复能力密钥全程仅存在于单个 evaluate 闭包:不入 URL/localStorage/日志/截图/本报告。

## 6. 任务 E:遥测与主动界面

- 遥测注入→SOC 环/能耗/行驻车徽章/车速实时呈现(用例 7);"模拟数据,非真实车辆"常驻标注;续航显示"估算";天气只呈现观测(mock小雨)不宣称为预报。
- 主动链路:驻车事件→规则触发→通知+确认卡→执行/拒绝(用例 10/11);通知已读/忽略/历史(urgent 顶栏横幅)。

## 7. 任务 H:205 项整改核查

见 [REMEDIATION-MATRIX.md](./REMEDIATION-MATRIX.md)(W08/W09/W14/W16 及相关消费者项逐条:状态/入口/证据/依赖)。要点:N=4(VOICE-01/02 待授权、VOICE-09 待字段、VOICE-12 P2);P 项主因=DSH journey 入口与跨域 live 适配;其余 ZCode 职责项均有本轮实测证据。

## 8. 任务 I:Windows 实机(本 worktree,SHA 见提交)

| 项 | 结果 |
|---|---|
| Python 3.12.10/Node v24.17.0 doctor | ✅ exit 0(凭证未配置时如实显示) |
| 中文+空格路径账本 UTF-8 | ✅ True |
| 端口冲突提示+退出 | ✅ 友好文案,exit 1 |
| 一键启动+浏览器连接 | ✅(全部 E2E 即 uvicorn+Chromium 真实形态) |
| 离线/断凭证运行 | ✅ 零外网,云语音未触发 |
| 程序退出/重启 | ✅(探测/截图/测试多轮进程组正常回收) |
| 双实例/旧入口 | ✅ 无干扰 |
| 物理断电/硬件语音 | **未验证**(如实标注,不冒充) |

## 9. 任务 J:全量自动化验收

| 项 | 结果 |
|---|---|
| vue-tsc | 0 错误 |
| vite build | 通过(165.72kB JS) |
| 契约一致性 | contracts.ts 为生成物,未手改(git diff 核实) |
| Chromium 全量 | 本轮 48 基线 + closeout 新增 13 + 升级 1 = **61 用例全绿**(数量明细见最终日志附件) |
| pytest 全量 | 合成树 860 passed(候选 CI 同口径) |
| 历史归档检查 | 按候选 CI 项如实标注(本轮未执行,总控管线项) |

首次失败与修复记录(全部保留):
1. cabin 成功用例首版断言 23 度——实际产品从 24 基准步进(未知→24+1=25),修正断言并注明语义;
2. 场景确认卡定位错误(ActionConfirmation 在任务卡,非 turn 级卡)——修正断言目标;
3. reject 缺 confirmation_id → 422——**产品缺陷修复**(SAFE-03);
4. 恢复后身份/偏好丢失——**产品缺陷修复**(初始化+回填);
5. 冻结轮询竞态——测试内先挂拦截再推进服务端版本;
6. **布局缺陷修复(真实浏览器视觉验证发现)**:①左栏 cabin 网格横向溢出(grid 子项 min-width:auto 所致)——重排为组标题+全宽两列网格+允许收缩,横向溢出实测归零(scrollWidth−clientWidth=0);②离线示意 canvas 与容器类名冲突引发 ResizeObserver 尺寸失控循环(属性宽被观察到时滚到 149 万像素、画布白屏)——改用独立尺寸类 .sketch-canvas+重绘去重;证据截图 cockpit-cabin-final-layout.png / cabin-real-execution-reply.png。

## 9b. F4 CLOSEOUT FINAL 增量(第二轮联合整改)

- **相对控制安全(P0)**:虚构初始值全删;未知禁用+提示;已知走服务端相对语义(实测 24→25 由服务端解析);无相对契约字段给绝对设定或禁用;并发状态变化以服务端为准(场景 A)。
- **DriveJourney 全量接线(P0)**:plan/change/replan/cancel 四端点+表单+同名消歧+状态化反馈;原「一律等待核验」提示已按返回快照区分成功/待核验/失败保留;取消后迟到结果服务端拒绝(UI 永不复活)(场景 C)。
- **模拟遥测/异常(P0)**:simulation/drive+fault 进「模拟演示(dev)」卡;场景 D/E 链路实测;live 隐藏。
- **重叠测试统一(P0)**:联合合成(ZCode 410c544 + DSH 7ac367b → HEAD 2286487,树 ca44d7b…);f4-integration 以绝对断言+未知禁用+种子驻车新前提统一,双方场景无一弱化。
- **七综合场景 A–G**:全部真实 FastAPI 后端通过(替身范围仅 pytest 层 QueuePlanner 慢路径模型提议,浏览器链路零打桩)。
- **PATH-07**:快路径 n=12 avg 80ms / P95 132ms(0 LLM);规划路径 n=6 avg 76ms / P95 111ms(dev 本地规划器;真实网络 LLM 延迟未含,F5 另批)。浏览器端到端计时,非 Python 函数计时。数据:reports/evaluation/v4/f4-closeout-zcode/path07-latency.json。
- **恢复会话事实来源**(场景 F 实测确认):恢复会话不带种子遥测(recovery design),首观测须由客户端/供应商提供——用 dev 受控 /api/v4/events 注入后 resume 200,且无重复执行。

## 10. 协作与交接(G)

- DSH closeout 分支(feature/v4-f4-closeout-dsh)本轮核查时无新提交(HEAD=a878a2d);其 F4-services 成果已在基线内(fast_match/字段权限/原子拒绝/幂等/驻车限制——本轮全部实测印证)。
- 需要 DSH:journey 产品入口(plan_intent/plan_edit 接 Runtime/API)、实时遥测驱动线程(CAR-09..13)、ASR/TTS 分段时延字段。
- 临时联合合成:本轮未执行(DSH 无新提交;待其推送后按指令在临时 worktree 合成并记录双方 HEAD)。

## 11. 未完成/待总控

1. MAP-07 行程创建/重规划入口(DSH);2. Windows A5 全量与正式 ZIP 密钥排查(待最终合成 SHA 后复验,按指令不以本轮冒充最终验收);3. 历史归档检查(总控 CI 管线);4. VOICE-01/02 真实语音验收(F5 授权)。
