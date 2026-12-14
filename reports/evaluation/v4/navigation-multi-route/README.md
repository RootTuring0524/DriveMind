# 多路线导航专项证据（feature/v4-navigation-multi-route）

- 基线：`candidate/v4-f4-final` @ `7e8d02fa184b742eb742293195c90ceafcf1fe61`
- 专项分支：`feature/v4-navigation-multi-route`
- V4.1 交付修复（2026-12-14）：
  - “还是走刚才第二条路线”按实际序号选择（不再统一第一条）；越界/无法解析序号回退正常规划。
  - 确定性后续指令仅接受短路线选择/比较白名单；带新起点/新目的地、重新规划、跨域任务或额外内容的请求交给正常模型规划。
  - `Amap.driving()` 恢复 `strategy=0` 单路线初版行为；`driving_multi(strategy=10)` 专供多路线导航，DriveJourney/trip/能源保持原语义。
  - “不走高速”明确标注为基于高德步骤/道路文本的**推断**（`no_highway_inferred=true`、UI 徽标“不走高速·推断”、回复提示非绝对保证）。
- 范围：仅多路线导航相关后端、工具参数、会话路线状态、前端地图/卡片和多轮测试；不重新打包、不改正式候选。

## 1. 真实高德 API（`real-amap-multi-route.json`）

请求起终点：合肥大学 → 大众汽车（安徽）有限公司，`extensions=base`：

| 策略 | 实际 paths |
| --- | ---: |
| `strategy=0`（旧单路线） | 1 |
| `strategy=10`（多路线） | **3** |

`strategy=10` 实际返回：
- 6.21 km / 约 754 s / 收费 0 元 / 8 段道路
- 4.61 km / 约 729 s / 收费 0 元 / 4 段道路
- 4.01 km / 约 726 s / 收费 0 元 / 3 段道路

另用短途真实请求（约 1.2 km）验证 **provider 实际仅返回 1 条**：`single_route_paths=1`；
工具在单路线时如实追加“高德本次仅返回1条路线，未编造其他备选路线。”（单元测试覆盖）。

未编造任何路径；响应中的 key 已不存在于记录，原始响应裁剪为可核对字段。

## 2. 真实产品多轮（`product-live-multi-route.json` / `product-live-v41.json`）

真实 DeepSeek 慢路径 + 真实高德：
- 初始请求：`从合肥大学导航到大众汽车（安徽）有限公司`
  - `path=slow`，真实 LLM 1 次，真实高德调用；返回 3 条真实候选；
  - 导航状态保存起点/终点/3 候选/当前第 1 条。
- 后续全部 `path=fast`、`llm_calls=0`、无额外高德调用：
  - 有别的路线吗？ → 列出 3 条
  - 哪条路线最快？ → 选中第 3 条
  - 哪条路线最短？ → 选中第 3 条
  - 给我几个备选路线。 → 列出 3 条
  - 有没有不走高速的路线？ → 从高德返回步骤未出现“高速”的候选中选择
  - 有没有收费更少的路线？ → 按实际 `tolls` 比较（本次均为 0 元，如实选择第 1 条）
  - 选择第二条路线。 → 选中第 2 条
  - 还是走刚才第一条路线吧。 → 回到第 1 条

`product-live-ledger.jsonl` 为产品会话原始 JSONL 账本（含真实 usage、调用记录；无密钥）。

**V4.1 复验（`product-live-v41.json` + `product-live-v41-ledger.jsonl`）**：
- “还是走刚才第二条路线吧。” → `path=fast`，选中路线 2（序号识别修复生效）；
- “还是走刚才第一条路线吧。” → 选中路线 1；
- “有没有躲避拥堵的路线？” → 重新规划后 `path=fast`、`llm_calls=0`；
- **新目的地**“从合肥大学导航到合肥南站” → `path=slow`、真实 LLM 1 次，状态已更新为“合肥南站”3 条候选（未被旧路线选择逻辑截断）；
- 其余 9 条后续指令全部 `fast / llm_calls=0`。

## 3. 真实地图/卡片截图

- `01-multi-route-initial.png`：真实高德底图 + 3 条候选，蓝色为已选，灰色为备选；底部路线卡片/右侧结果卡片带推荐、最快、最短、少收费、不走高速等实际标签。
- `02-multi-route-selected-second.png`：自然语言“还是走刚才第二条路线吧”后，地图蓝线、路线卡片、助手回复同步切换到第 2 条。
- `03-multi-route-list.png`：“有别的路线吗？”后仍保留 3 条候选。
- `04-multi-route-click-third.png`：直接点击第 3 张路线卡片后同步切换（`ui-v41.json` 记录初始/自然语言第二条/列表/点击第三条的实际 DOM 状态）。

`ui-initial.json`、`ui-selected-second.json` 是从浏览器实际 DOM 提取的卡片文字/选中状态。

## 4. 自动化验证

| 检查 | 结果 |
| --- | --- |
| 后端全量 pytest | **889 passed, 1 warning in 116.44s** |
| 前端 `vue-tsc --noEmit` / `vite build` | 通过（dist 已生成） |
| 公共契约 `generate-v3-contract.py --check` | 通过 |
| Chromium E2E 全量 | **71 passed**（含新增多路线 spec） |
| 新增多路线 spec | 2 passed：3 条折线颜色/卡片/卡片点击/地图折线点击/无地图降级 |
| V4.1 定向回归 | 序号识别、新目的地/跨域守卫、`driving()` strategy=0、`no_highway_inferred` 标记均新增断言 |
| DriveJourney / 原导航回归 | 全量 pytest 中既有 journey/navigation 测试通过 |

测试方式：provider 使用 `httpx.MockTransport` 离线 mock（不花钱）；真实供应商路径由上面的 live 证据验证。真实截图使用本机 Chrome + 真实高德 JS Key + 真实产品 live 服务。

## 5. 已知限制

- AMap 的 `strategy=10` 实际返回 1~3 条；若只返回 1 条，不编造。
- “不走高速”标签来自高德返回的步骤文本（instruction/road）是否出现“高速”；不是绝对道路属性，UI/回复不把它表述为不可推翻的保证。
- “躲避拥堵”请求：优先使用高德 `strategy=4` 真实重新规划；若重新规划不可用，则只按预计耗时选最快并明确提示不能声称已核实拥堵程度；不伪造拥堵数据。
- 若候选路线没有可信的“不走高速”标识，会再用高德 `strategy=6` 真实重新规划；仍不可用才如实说明。
- dev/contest 的 Mock 导航仍为单路线，保持既有赛事 Mock 契约和单 item 断言；多路线能力只在 live 真实高德路径启用。
- 地图 JS 在无 Key 的 CI 中用测试替身；真实底图/折线由本目录 live 截图验证。

## 6. 复现命令

```powershell
# 后端全量
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
.\.venv\Scripts\python.exe -m pytest -q

# 前端
npm --prefix frontend run build
$env:PLAYWRIGHT_CHROMIUM_EXECUTABLE='C:\Program Files\Google\Chrome\Application\chrome.exe'
npm --prefix frontend run test:e2e

# 契约
.\.venv\Scripts\python.exe scripts\generate-v3-contract.py --check
```

真实 live 截图由本地 live 服务 + Chrome 实际执行；无密钥、无账单信息落入证据。
