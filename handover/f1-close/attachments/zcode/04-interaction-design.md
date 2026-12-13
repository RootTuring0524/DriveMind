# F1 交互设计:地图/能源/持续任务/行驻车(等契约冻结后实施)

依赖:02 号文档的 §1 快照、§2 事件通道、§3 VehicleTelemetry、§5 JourneyPlan、§6 TaskRecord/ScenarioRule、§8 Notification。前端状态层将重写为事件驱动 store(后端权威),Cockpit.vue 退化为纯视图。

## 1. 地图与出行中心

### 1.1 状态来源与生命周期(修复"路线随最后一轮消失")
```
journey(权威,服务端) ──事件 journey.updated──> store.journey ──> 地图渲染 + 行程页签 + 路线概览条
view.cards(每轮) ──> 结果卡片(右栏) ──派生──> 临时 POI/marker(仅当前轮)
```
- 地图图层分两层:持久层(journey:路线/停靠/补能站/约束)+ 会话层(当前轮 POI 卡条目)。会话层不覆盖持久层。
- 生命周期:创建(经 turn 或 control)→ active → 用户取消/完成 → 清除。前端永远不因"新轮次没有地图结果"清除持久层。
- 刷新恢复:snapshot.journey 直接重建(快照没有 journey 字段时按契约反馈要求补)。

### 1.2 起点/定位(MAP-01/02)
- 三级来源,优先级与标注:浏览器授权定位(真实,标"浏览器定位")> 手动选择(用户在地图上点选,标"手动位置")> 车辆仿真位置(CAR-13,标"车辆仿真")。
- 无任何来源时:不显示起点,提示"请授权定位或在地图上选择起点",绝不默认北京天安门冒充定位。
- 定位授权失败是正常路径:一键改用手动模式,不弹反复授权。

### 1.3 地图列表双向联动(MAP-05)
- 列表(卡片或行程停靠)hover/点击 → marker 高亮 + panTo;marker 点击 → 列表滚动到对应条目 + 选中态(`selected_id` 继续上报,保持 A5 兼容)。
- 选中条目出现操作行(能力驱动):`导航去这里`(创建/修改 journey)、`加入途经点`(waypoint append)、`在此充电`。每个按钮对应一个确定性后端动作,禁用态显示原因。

### 1.4 补能与能源呈现(TRIP-04/05/07 / NEW-10/11)
- 补能站是独立图层元素:图标+预计到达 SOC+充电时长;价格/空位未知时显示"未知"徽标,绝不显示"可立即充电"。
- 到达 SOC 估算一律标"估算";低于约束时路线概览条变琥珀并弹出 critical 提醒(NEW-14 优先级策略)。
- 能量约束(最低到达 SOC/安全余量)由后端计算;前端只做展示与提醒,不做任何自行估算。

### 1.5 降级与恢复(MAP-09/10)
- 未配置:整栏替换为"离线示意"画布(原型已实现),后端 offline_sketch 提供直线距离/估算时长,角标"本地示意 · 非实时地图"。
- 加载失败:自动重试 1 次 → 失败显示"重试"按钮;每 60s 不自动循环。
- 恢复:service.health 事件 map=available 时自动切回真实地图并 toast 告知。

## 2. 能源信息(车辆中心)

- SOC 环形仪表 + 续航(标估算)+ 能耗;`soc/续航/能耗` 任一未知显示"未知"灰点,不显示 0。
- 充电中:显示充电状态条(目标 SOC/剩余分钟);`charging=null` 隐藏区块。
- 能耗明细折叠:近 50km 平均/本次行程/空调功耗(数据具备后逐项启用,capabilities 驱动)。
- 主副驾温度独立拨片(CAR-01):±步进调用确定性车控端点;等待响应时控件进入 pending 态,失败回滚显示并 toast 错误码(不是静默)。
- 全部控件状态永远以遥测 revision 回显为准,不做本地乐观写(除 pending 视觉态)。

## 3. 场景与持续任务中心(UI-05 / W14)

### 3.1 信息架构(右栏"任务"页签,驻车全量,行驶折叠)
```
待确认(置顶,红点计数)   → ActionConfirmation 卡:标题/参数摘要/有效期倒计时/确认·取消·拒绝
场景(已启用/停用)        → ScenarioRule 卡:display_text 条件→动作、开关、冷却、编辑/删除
任务                     → 分组:等待触发(next_eval_at 倒计时) / 执行中(progress 步条) / 历史(最近 10,可展开 trace)
提醒记录                 → 已拒绝/已抑制列表(NEW-16),可恢复
```

### 3.2 场景创建流(NL→预览→确认)
1. 用户在任务页签输入自然语言("下雨就开除湿");
2. `POST /rules/preview` 返回结构化草稿;
3. 预览卡逐项显示:条件 chip、动作 chip、冷却、过期时间;校验错误内联标红(哪个词无法解析);
4. 用户点"保存场景" → `POST /rules` 落库 → rule.updated 事件 → 列表出现(新场景默认 enabled);
5. 全程不允许"没确认就生效"。

### 3.3 任务状态呈现
- 每个状态一个明确视觉(见 03 号文档 tstate);`triggered→running` 转换必须有即时反馈(执行中条目上移+进度条);
- 失败任务:显示 `last_run.status` + 友好错误 + "重试"按钮(幂等 request_id);
- 过期任务自动沉入历史并标注"已过期"。

### 3.4 主动提醒(UI-06)
- 四级呈现(critical 弹窗+打断播报 / high 横幅+播报 / normal toast / low 角标),行驻车差异见 03 §7;
- 横幅操作:处理(执行关联动作)/ 稍后(suppress_until)/ 拒绝(POST dismiss decision=reject,记录并抑制);
- 提醒不进对话气泡,避免冲刷历史;但"处理"产生的执行在对话流留一条摘要。

## 4. 行驶/驻车状态机(UI-07 / NEW-15)

```
drive_state 变化(vehicle.updated 事件) → store.driveState → 全局 CSS class 切换
```
- 进入行驶:字号放大、右栏收窄到对话、折叠低频控件、非 critical 弹窗转横幅、卡片折叠一行;
- 进入驻车:恢复全量;若行驶中有被折叠的确认卡,驻车后置顶补展;
- 模拟行驶徽标常驻;文案模板:"模拟行驶中:xx 已锁定(驻车后可调)" —— 明确仿真语义,不宣称驾驶监测。

## 5. 前端实现结构(F2 实施蓝图,F1 仅设计)
```
frontend/src/v4/
  stores/vehicle.ts | journey.ts | tasks.ts | notifications.ts | speech.ts   (事件驱动,服务端权威)
  services/api.ts(扩展) | events.ts(SSE/WS+cursor) | speech/(recorder|player|detector)
  components/vehicle/… | map/… | assistant/… | tasks/… | dock/… | common/
  styles/tokens.css
```
- 现有 v3 页面与测试保持可运行,v4 面板逐个替换并迁移 testid(测试是回归资产)。
