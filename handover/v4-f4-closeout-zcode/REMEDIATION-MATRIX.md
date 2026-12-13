# F4 CLOSEOUT ZCode 整改核查矩阵(W08/W09/W14/W16 及前端消费者相关)

- 基线:a878a2d(候选合成树);分支 feature/v4-f4-closeout-zcode
- 核查方式:逐项对照原 BACKLOG 编号,在当前合成树上以真实产品操作/浏览器测试/实测命令取证
- 状态口径:S=本轮合成树实测通过;P=部分(说明缺口与依赖);N=未做(如实);R=历史证据保留未改
- 正式 task_state.yaml 由总控统一更新;本矩阵为 ZCode 职责范围的证据提交

## W09 / UI(座舱界面)

| ID | 状态 | 实现位置/入口 | 证据 | 依赖/缺口 |
|---|---|---|---|---|
| UI-01 原图冻结视觉 | P | Quiet Tech Cockpit 为正式基准(总控采纳,原图缺失已豁免) | decisions.md #1;03-design-system | 原图永久缺失已由负责人豁免 |
| UI-02 空间/字体/配色层级 | S | cockpit.css 设计 Token(色板/字阶/圆角/间距/状态色+文字标注) | 全量 E2E 视觉回归;截图 handover/f2-zcode | — |
| UI-03 地图主区域 | S | 中央满幅地图/行程图层/概览条 | 48 E2E;1440×900 截图 | — |
| UI-04 车辆能源面板 | S | VehiclePanel:遥测 SOC 环/能耗/续航(估算标注)/行驻车+车速 | closeout 遥测用例(driving badge 40km/h、SOC 66) | CAR-09..13 实时驱动线程未接(未知时显示"未知") |
| UI-05 场景任务中心 | S | TasksPanel:11 条件/5 动作类型化渲染、NL 预览→保存、版本化 replace/delete | closeout 真实后端规则全链用例 | — |
| UI-06 主动提醒与确认 | S | 通知横幅(urgent)+任务卡确认/拒绝(confirmation_id 绑定)+已读/忽略/历史 | closeout confirm/reject 链用例 | dismiss 端点已有;通知优先级行驻车差异部分实现 |
| UI-07 行驻车信息差异 | S | .cockpit.driving 折叠(collapse-on-drive)+字号放大+锁止提示 | 行驶用例(driving class 断言) | — |
| UI-08 业务专用结果卡 | P | ResultCard 属性中文标签、餐饮/停车/能源/影院结构化卡 | map.spec 回归 | 跨域候选(影院/停车)真实数据链待 DSH 各域 live 适配 |
| UI-09 Agent 执行详情 | S | TechDrawer:计划步骤/实际调用/写操作前后值/policies | tech drawer 用例(F2)+回归 | — |
| UI-10 安全审计中心 | P | TechDrawer 收纳服务端 ActionPolicy 全表 | 同上 | 独立审计页未建(P1) |
| UI-11 配置与健康诊断 | S | TopBar 服务芯片(语音输入/输出四态)+doctor.py v4 | doctor exit 0 实测 | 模型配置管理端(LLM-09)未做 |
| UI-12 技术指标收纳 | S | 气泡内指标收敛为"路径·ms·执行详情"链接 | 回归(气泡 meta 断言) | — |
| UI-13 取消/重试/处理中 | S | Dock"取消本轮"+回执状态机+部分完成已提交操作展示 | closeout cancel 用例(finished 诚实)+f4-integration cancel | 部分完成(真实多步中途取消)无专门真实用例(回执驱动逻辑同源) |
| UI-14 刷新/连接恢复 | S | sessionStorage 会话+游标续传+403 自动重开+重连轮询 | f4-integration restore 422/403 用例;F2 A 组 | — |
| UI-15 稳定 ID 与排序一致 | S | visible_ids/selected_id 真实渲染顺序上报;journey marker 不混入 | A5 十项回归(final-delivery) | 任务/场景卡片第二命名空间待契约评审(P-6) |
| UI-16 多屏与全屏 | S | 1440×900/1280×720/≤1360/≤1120 断点+全屏网格 | v4-cockpit 布局用例+截图 | 1600×900 变体未单列(同断点族) |

## W08 / VOICE(语音)

| ID | 状态 | 实现/证据 | 缺口 |
|---|---|---|---|
| VOICE-01/02 最终真实 ASR/TTS 验收 | N | 按 F5 单独授权执行;本轮零费用未触真实服务 | 需负责人授权 |
| VOICE-03 失败恢复重连 | S | 云尝试仅受本地退避门控;快照 services 状态复位(recovery E2E 断言"降级恢复中→云端") | — |
| VOICE-04 录音取消/释放/超时 | S | 60s 上限+倒计时;取消释放(wav.spec);cancel 用例 | — |
| VOICE-05 识别纠正 | P | 识别文本先入输入框可改后发(转写直发链路保留) | 独立纠正 UI 未做(P1) |
| VOICE-06 打断播报 | S | micClick 内 stopSpeaking 抢占(voice.spec 回归) | — |
| VOICE-07 语音/提醒/音乐优先级 | P | 提醒横幅不打断播报;urgent banner 醒目 | 音乐 ducking 未实现(mock 音频无真实播放) |
| VOICE-08 响应速度 | P | 快路径零模型已验证(-fast 用例) | 端云分段时延统计未展示 |
| VOICE-09 分段时延 | N | turn.latency_ms 已入抽屉;ASR/TTS 分段待后端字段 | 依赖服务端 processing_ms |
| VOICE-10 浏览器兜底+文字 | S | 降级链路+文字永可用(voice.spec 三用例) | — |
| VOICE-11 云/浏览器/模拟来源标注 | S | asr/tts 芯片四态+浏览器引擎(非本地)标注 | — |
| VOICE-12 唤醒词/流式 | N | P2 未做 | — |

## W14(任务 UI 专项)与 NEW(前端消费者侧)

| ID | 状态 | 实现/证据 |
|---|---|---|
| UI-05/06/07(同上) | S | 见 W09 表 |
| NEW-04..09 场景/任务消费者 | S | 预览/保存/版本化/生命周期/幂等全部真实后端用例(closeout) |
| NEW-14 提醒优先级 | S | low/normal/urgent 分级渲染;urgent 顶栏横幅 |
| NEW-15 行驻车低干扰 | S | driving 折叠+锁定说明(标注"模拟行驶",不宣称真实监测) |
| NEW-16 拒绝后抑制 | S | 服务端 suppress_until 消费;提醒历史"已忽略"分组 |
| NEW-17 主动执行证据 | P | 写操作前后值入 TechDrawer;主动触发链路真实用例(closeout confirm 链) |

## W16 / DEP(实机与部署)

| ID | 状态 | 本轮证据 |
|---|---|---|
| DEP-01 ZIP 排查密钥 | P | 本轮未打包正式 ZIP(待最终候选);历史机制保留 |
| DEP-03 安全配置诊断 | S | doctor.py:模式/凭证存在性(不读值)/无付费探测;exit 0 实测 |
| DEP-04 干净目录一键启动 | S | worktree 独立目录 npm ci+junction venv+uvicorn 启动+浏览器连接(本轮全部 E2E 即此形态) |
| DEP-05 离线运行 | S | dev 全链零外网;E2E 凭证清空;浏览器云语音未触发 |
| DEP-06 双实例说明 | S | start-v3 单实例;18773/18774/18775 由 Playwright 管理,无旧入口干扰(48 用例同跑) |
| DEP-07 中文路径/端口/UTF-8 | S | 本轮实测:中文+空格路径账本写读 True;端口冲突文案;doctor |
| DEP-08 依赖锁/许可证 | P | requirements.lock+npm ci 锁定安装;许可证清单未重生成 |
| DEP-09 配置≠可用 | S | doctor 明示"存在不代表服务可用";UI 服务芯片 unverified/unavailable 区分 |
| DEP-10 启动失败诊断 | S | 端口冲突友好文案+退出码 1 实测 |
| CAND-UTF8-01 | S | UTF-8 默认(账本/日志显式 encoding)回归通过 |

## 其他工作包(前端消费者视角)

| ID | 状态 | 说明 |
|---|---|---|
| CAR-01..06 | S(前端)+P(端到端) | cabin 控件真实执行本轮实测(fast 成功/越权拒绝/原子拒绝/驻车限制);闭环证据 closeout 用例 |
| CAR-15 启动读取初始状态 | S | CockpitSnapshot 快照恢复(刷新/恢复用例) |
| MAP-01 定位来源 | P | Position source(simulator/manual/browser)消费;浏览器授权定位 UI 未做(P1) |
| MAP-05 图列表联动 | S | POI/marker 双向选中(A5+map 回归) |
| MAP-06 独立行程 | S | journey 图层不被对话覆盖(回归);stale/编辑意图状态展示 |
| MAP-07 重规划/修改 | P | journeys/change 意图+409 防御实测;plan_intent API 入口待 DSH(其 closeout 分支本轮尚未提交新接线) |
| MAP-09 离线示意 | S | 示意 canvas+"非实时地图"标注(map 回归+截图) |
| MAP-10 恢复重试 | S | 地图重试按钮+unconfigured/error 分支(map.spec) |
| ROB-07 幂等 | S | 同 ID 重放单写/异内容 409(closeout 幂等用例) |
| ROB-09 快照断线恢复 | S | 游标续传+403 重开(F2 A 组回归) |
| SAFE-03/04 确认绑定/复检 | S | 场景确认 confirmation_id 绑定(本轮修复 reject 缺 id 的真实缺陷);409 不自动重试(closeout 安全用例) |
| SAFE-06 乘员权限 | S | 乘客越权字段级拒绝(closeout 用例) |
| EVAL-15 A5 Windows | P | A5 十项 Linux 回归通过;Windows 实机 A5 全量留待最终 SHA 复验 |

## 如实声明

- N 项:VOICE-01/02(待授权)、VOICE-09(待字段)、VOICE-12(P2)、CAR-14(模拟异常未做)
- P 项主因:DSH journey 产品入口未接(MAP-07)、跨域 live 适配、部分 P1 增强
- 本矩阵不替代正式 task_state.yaml(总控统一更新)


## F4 CLOSEOUT FINAL 增量(联合整改轮)

联合合成:ZCode 410c544 + DSH 7ac367b → 联合 HEAD 2286487,联合树 ca44d7b62514a1a15c79cfcd2ff0e1cdd0ec2816(临时联合,未混入正式分支;正式消费者改动以独立提交进入本分支)。

| ID | 增量状态 | 本轮证据 |
|---|---|---|
| P0 相对控制安全(CAR-01/02 消费者侧) | S | 虚构初始值全部移除(fallback 24/0 删除);未知→相对按钮禁用+「当前值未知,请先设定绝对值」;已知→发服务端相对短语(副驾温度调高1度=服务端最新可信值解析,实测 24→25);风量相对在 dev 实测失败时如实显示(不伪造);座椅/车窗/氛围无服务端相对契约→已知发明确绝对设定、未知禁用 |
| MAP-06/07 DriveJourney 全量 | S | POST journeys/plan(表单+自然语言 query 双入口)、change(服务端自动重核验,onJourneyChange 按返回快照区分 已核验/待核验/失败保留)、replan 一键重算、cancel 真取消(同 plan 迟到结果服务端拒绝,UI 永不复活)——四端点全部接通并实测 planned |
| CAR-09..13 模拟遥测接线 | S | simulation/drive(驾驶/驻车/距离时长)、fault(注入/清除+手册标题)进入「模拟演示(dev)」卡;live 隐藏;遥测经快照驱动 SOC 环/行驶徽章/车速 |
| NEW-10/11 能源事实提醒 | S | 场景 D:低电量规则+模拟驾驶降 SOC→可信事实触发→通知按稳定 ID 处理(已读入历史) |
| CAR-14 异常与手册 | S | 场景 E:注入胎压异常→异常卡+手册关联→清除;vehicle_diagnostics mock 链接 |
| UI-13/SAFE-07/ROB-07 | S | 场景 G:409 冲突链复查(单次写入)+取消回执诚实 |
| VOICE-11/诚实标注 | S | 历史文案清理(「副驾未接入控制」「短语路由未接入」移除,保留真实限制说明) |
| PATH-07 浏览器端到端时延 | S | 真实浏览器计时(非 Python 函数):快路径 n=12 avg 80ms / median 74 / P95 132 / max 132(0 次 LLM);规划路径(dev 本地规划器)n=6 avg 76 / median 68 / P95 111;首例冷启动值已记录;数据文件 reports/evaluation/v4/f4-closeout-zcode/path07-latency.json;限制:planning 的「慢」为离线本地规划器,不含真实网络 LLM 延迟(真实 T0/T/T2 未知,F5 另批) |
| 重叠测试统一(f4-integration.spec) | S | 联合树统一:cabin 用例改绝对设置成功断言(不再依赖未知=24);未知相对禁用用例;驻车前提更新为「种子驻车遥测→车窗真实成功」+行驶拒绝;双方场景保留不弱化 |

七项综合链路(真实 FastAPI 后端,无 API 打桩):A 相对控制安全链、B 乘员权限链、C 行程规划→改目的地→重算→取消→迟到结果不复活、D 低电提醒→通知处理、E 异常注入→手册→清除、F 登记→档案→恢复→安全暂停→新观测→合法恢复、G 取消诚实+409 无二次写——closeout-final-scenarios.spec.ts 全绿。

Windows(联合树实测):doctor exit 0;中文+空格路径账本 UTF-8 往返;端口冲突文案;独立 worktree 一键依赖安装+启动+浏览器全量 E2E。
