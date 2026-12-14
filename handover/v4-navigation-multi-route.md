# V4.0 决赛专项：真实高德多路线导航（V4.1 交付修复）

- 基线：`candidate/v4-f4-final` @ `7e8d02fa184b742eb742293195c90ceafcf1fe61`
- 专项分支：`feature/v4-navigation-multi-route`
- V4.1 打包前定向修复：
  1. `navigation_plan` 的“还是走刚才第 N 条路线”按实际序号选择；无法解析/越界时回退正常规划。
  2. 确定性后续指令增加范围守卫 + 白名单：新起点/目的地、重新规划、跨域任务或额外内容交给正常 planner，不被旧路线选择截断。
  3. `Amap.driving()` 恢复 `strategy=0` 单路线行为；多路线仅用 `driving_multi(strategy=10)`。
  4. “不走高速”标明为步骤/道路文本推断（`no_highway_inferred=true`、UI“不走高速·推断”、回复非绝对保证）。
- 范围：仅多路线导航相关后端、工具参数、会话路线状态、前端地图/卡片和多轮测试；未改正式候选分支、未重打包、未制作视频/报告。

## 实现摘要

### 真实高德

- `drivemind/services/amap.py`
  - `Amap.driving_multi(origin, destination, strategy=10)`：真实请求高德 `/v3/direction/driving`，解析**全部** `route.paths`，按几何/距离/耗时去重，保存真实 `strategy/tolls/toll_distance/traffic_lights/roads`；`strategy=10` 为多路线策略。
  - `Amap.driving()` 保持原单路线返回形态（首条路径，请求 `strategy=0`），供 `DriveJourney`/trip/能源规划原调用方兼容；多路线调用方使用 `driving_multi(strategy=10)`。
  - 单条路径时不合成第二/第三条。
- `drivemind/services/navigation.py`
  - `navigation_route` 在 live 下返回多个 `RouteItem`（同一 `ToolResult` 卡片），每个含稳定 id、路线序号、距离、耗时、收费、途经道路、是否推荐/最快/最短/少收费；`no_highway` 仅由高德步骤文本推导，并带 `no_highway_inferred=true`，UI 标为“不走高速·推断”。
  - 单路线时保持原文本，并明确“高德本次仅返回1条路线，未编造其他备选路线”。
  - 新增 `selection`/`route_index` 可选工具参数，使用已有候选集合做**确定性**筛选/切换；无模型、无多余高德调用（除非显式要求高德策略重规划）。
  - 对真实候选无“不走高速”标识/躲避拥堵请求，分别按 `strategy=6`/`strategy=4` 做一次真实重规划；失败才如实限制说明。
- `drivemind/core/navigation_state.py` + `Session.navigation`
  - 保存当前导航起点/终点、完整候选集合、已选路线；`draft/commit` 与工具隔离状态正确传递。
- `drivemind/core/runtime.py`
  - 初始真实导航后保存状态；后续“有别的路线吗/最快/最短/不走高速/收费更少/选择第二条/回到第一条”走快路径，零模型调用。

### 前端

- `MapPanel.vue`：真实 AMap 下同时绘制所有候选路线，选中蓝色、未选灰色；支持折线 click 切换；`setFitView` 仅在候选集变化时触发；无 Key 时本地示意也绘制全部候选并支持点击命中。
- `Cockpit.vue`：当前选中路线由服务端 `attributes.selected` 决定；卡片/地图点击发送确定性 turn；路线索引使用服务端 `route_index`，不受排序影响。
- `ResultCard.vue`：路线选择卡片显示推荐/最快/最短/少收费/不走高速、距离、耗时和实际收费；隐藏内部属性，不倾倒原始 JSON。
- `MapPanel` 底部增加简要路线选择卡片；当前选中/备选状态与地图、助手回复同步。

## 真实证据

`reports/evaluation/v4/navigation-multi-route/`
- `real-amap-multi-route.json`：真实高德 strategy=0（1 条）vs strategy=10（3 条），起终点为合肥大学/大众汽车（安徽）有限公司；另含真实短途单路线（1 条）。
- `product-live-multi-route.json` + `product-live-ledger.jsonl`：真实 DeepSeek + 高德的完整多轮，8 条后续指令均 `path=fast`、`llm_calls=0`，选中路线同步。
- `01/02/03-*.png`：真实高德底图、多路线、选中第二条和列表截图。
- `ui-*.json`：浏览器实际卡片/选中状态。

## 验证

- 后端全量 pytest：889 passed（本地最终验证；新增 5 条多路线/定向回归测试）
- 前端 build/typecheck：通过
- 公共契约检查：通过（attributes-only，无生成契约变更）
- Chromium E2E：全量 71 passed，其中新增 `tests/v3/multi-route.spec.ts` 2 条
- API 异常、单路线诚实、去重、DriveJourney/原导航回归均随原测试套件通过

## 尚存限制

- AMap 实际可能只返回 1 条；不编造。
- “不走高速”来自高德步骤文本推导，非道路权威属性；重规划策略失败时如实说明。
- “躲避拥堵”使用 AMap strategy=4 真实重规划，但没有独立核验的拥堵指数时不把估值冒充为拥堵程度。
- dev/contest 仍保持单路线 Mock 契约；多路线只在 live 真实高德路径启用。
- 现有导航卡片在普通非导航 turn 后从视图消失（后端 `Session.navigation` 保留，后续仍可发起路线切换）；未新增 CockpitSnapshot 契约字段。

## 未做（按本轮范围）

未重新打正式 ZIP、未制作视频、未修改技术报告、未合并正式分支；等待总控审查。
