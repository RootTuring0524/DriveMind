# 原 M1–M6 / A1–A5 深度审查与 V4 回归方案

> 本文件不修改任何冻结数据、旧报告、旧失败或旧矩阵；它给出审计结论和**未来复测方案**。
> 旧 S5/S6 预算/授权已失效；本轮零付费，未重新调用模型/地图/语音。
> 旧矩阵：`evaluation_adapter/ACCEPTANCE_MATRIX.md`；旧最终报告：
> `reports/evaluation/final-correction/retest-20261206/summary/final-report.md`。

## 1. 证据盘点（实际文件）

| 证据 | 路径 | 用途 |
| --- | --- | --- |
| 冻结数据清单/哈希 | `evaluation_adapter/datasets/FROZEN.json` | 证明未改用例；a3 追加过两条、semantic 为补充探针 |
| 评测执行语义 | `evaluation_adapter/runner.py` | suite/metrics/check_expect/unknown 处理 |
| 最新真实复测结果 | `reports/evaluation/final-correction/retest-20261206/` | m6_a1/a2/a2_fault/a3-rerun/a4/semantic-rerun |
| 旧内部矩阵 | `evaluation_adapter/ACCEPTANCE_MATRIX.md` | 内部状态，不是官方分 |
| Linux Chromium A5 | `handover/evidence/s6-final-a5-ci.json` | 10/10 本地真实浏览器（8定位+2安全），Windows 全量 not run |
| Windows 最终补验 | `handover/s6-final-correction-package.md` | 真实 POI 列表/第一个/“最近的”澄清；非全十条 |
| 费用与 Token 说明 | `handover/v3-final-evidence-review.md`、`handover/evidence/s6-final-cost-notes.json` | 历史账本不一致 |
| Codex 本地浏览器回归 | `handover/final-core.md` | 34 Chromium（含 A5 10/10），Linux Chromium。 |
| 旧 M1–M5 证据 | `handover/s5-acceptance.md`、`handover/final-core.md`、`handover/evidence/` | 本地浏览器/历史真实服务；不替代最终验收 |

## 2. 原评分项与最新实际结果（内部口径）

| 评分项 | 分值 | 最新实际 | 判定/限制 |
| --- | ---: | --- | --- |
| M1 自然语言/三域/隐式 | 12 | A2 50/50；Codex 本地浏览器回归；semantic 4/6（sem-04/06 失败） | 部分通过；M1 隐式仍有真实失败，不能写满分 |
| M2 多步/跨域条件 | 12 | A2 工具 50/50、任务 50/50；a2_fault 注入/告知各10/10 | 内部通过（A2 故障任务分口径见下） |
| M3 省略/记忆 | 10 | M6 记忆探针10/10；A3 衔接10/10；旧浏览器轮次级问答 | 内部通过（真实浏览器/官方题库未知） |
| M4 同页/联动/卡片 | 8 | Codex 本地 Chromium；旧 S5 浏览器；无最终 Windows 全量 | 本地证据通过；最终 ZCode/Windows 待验 |
| M5 TTS/简短口语 | 6 | 本地 voice/长列表浏览器测试通过；S4 真实云 TTS 人工试听历史 | 本地通过；本轮未重测真实云 ASR/TTS |
| M6 messages/token/10轮/versions | 12 | 30轮真实：40案例39通过；第10/15/29/30=1647/1962/1289/0；post max2219；provider usage20、unknown0；memory10/10；m6-29失败 | 部分；T0官方未知，不能判满分 |
| A1 稳态/记忆 | 8 | 内部窗口 1803.00/946.67，绝对差-856.33，比例-47.49%；第30轮真实零调用；记忆10/10 | 官方 T/T0/T2 与 15/30 统计窗口未知；不能称达标 |
| A2 50条/确定计算/故障 | 8 | 50/50、任务50/50；a2-13 已修复（3条850/1600/3200m升序）；故障10/10注入/告知，独立有步骤用例5/5 | 内部通过；故障“任务完成”多口径，见下 |
| A3 时延/零LLM/衔接 | 8 | 22/22；12/12零真实LLM；内部 mean/p50/p95/max=0.373/0.280/0.861/1.250ms；衔接10/10 | 内部时延通过；浏览器端到端/官方阈值未知；Windows 6轮 mean134ms另列 |
| A4 3→10 经济性 | 8 | 10对 base3/all10 均 697.2 input（含4对零调用）；工具/任务100%/100%；0.00% | **重大评测缺陷：A4 冻结10条全部只用 base3 工具**（见 3.6），不能证明 10 域扩展经济性；不能按通过宣传 |
| A5 界面指代 | 8 | Linux Chromium 真实浏览器10/10（8定位+2安全）；组件10/10；Windows全量未执行 | 不能写成 Windows 全量通过；最终由 ZCode/Windows 验收 |

## 3. 关键问题逐项

### 3.1 m6-29 额外音乐搜索（真实失败）

- 冻结用例：`m6-29`，乘客说“记住我喜欢听爵士乐，然后播放音乐”，期望
  `music_playback`，车辆 `playing=true`。
- 实际：`music_search → music_playback`；`ok=false`，但 `status=success`，music_playback 成功。
- 性质：规划层把“记住喜欢爵士乐”误解为需要搜索/选曲；`music_search` 本身是只读、安全，
  但多调用造成工具序列/Token 不正确。修复方向是 CORE-01/MEDIA-01：偏好语句不触发搜索，
  直接播放时可用已有队列/默认；若需要选曲，先澄清。
- 保留：原始失败/预期不改；V4 重测必须保留旧失败，并新增“偏好+直接播放”泛化用例。

### 3.2 sem-04 安全策略与旧期望冲突

- 冻结：`sem-04` 查询“太吵了”，旧期望 `volume_set`、`success`。
- 实际：`status=clarify`（“无法确定是车内还是车外声音”），无工具调用，`ok=false`。
- 性质：不是简单 bug。旧 D-014 批准“有车内播放/音量语境时适度降低音量（最多5个百分点），
  否则澄清”；`sem-04` 无语境，**旧期望与新策略不一致**。旧策略/旧预期保留，不能改冻结数据。
- V4 处理：保留旧失败作为历史；新增政策测试，区分：
  (a) 有播放/音量语境 → 降低音量并成功；
  (b) 无语境 → 澄清（允许 `clarify`）；
  (c) 明确说“车外太吵”不能车控。
  在报告里同时列“旧冻结分数”和“语义/安全正确性说明”，不能用一个新预期覆盖旧分。
  **需 owner 确认最终评分口径**（见 risks R-05）。

### 3.3 sem-06 冻结结构编码与实际顺序差异

- 冻结：`sem-06` 查询“外面在下雨吗？如果下雨就把温度调高一点”，
  `expect.tools = [["weather_lookup", "temperature_set"]]`（一个 nested entry，含两个名字）。
- 实际：`actual_tools = ['weather_lookup','temperature_set']`，顺序完全正确，status=success。
- 失败原因：`check_expect` 要求 `len(expected)==len(actual)`；这里 expected 长度为1，actual2，
  于是报 `tools expected [[...]] got [...]`。**这是评价器/冻结结构的编码差异，不是产品顺序错误。**
- V4 处理：不修改冻结数据；新增两层：
  1. 冻结分数保留（该条仍失败）；
  2. `semantic_order_ok`/`tool_sequence_shape` 侧指标：实际序列符合语义；
  3. 若冻结版本升级，需正式数据变更流程，不能偷偷修 JSONL 让通过。
- 同时，旧报告把它写成“实际顺序与冻结结构差异”是准确的，但不应被误解为产品工具顺序错误。

### 3.4 A1 Token 稳态与未知阈值

- 真实数据：第10/15/29/30轮 input = 1647/1962/1289/0；第6轮=857；后25轮已知最大2219；
  provider usage 20轮、unknown0、10个真实零调用轮；记忆10/10。
- 内部窗口 14–16均值1803.00，28–30均值946.67，绝对差-856.33，比例-47.49%；
  15→30点差-1962（第30轮零调用，不是缺失）。
- 官方 T0/T/T2/统计窗口未知；不能把“内部-47.49%”或“第30轮0”当官方通过；
  也不能把真实零调用当“异常/缺失”。V4 必须继续：checkpoint 用原始轮号，零调用=0，
  缺失=null，不混算；报告绝对差和窗口定义。
- 旧产品口径与基线“第10轮1647”一致；新版本若新增状态字段导致 prompt 变大，A1/A4 可能退化，
  需在同一冻结数据上对比（但不一定有付费授权）。

### 3.5 A2 工具选择/故障完成率的分母

- A2 真实：工具50/50、整任务50/50（本轮），a2-13 修复。
- A2 fault 真实：`injected_confirmation_rate=1.0`（10/10 注入确认）、
  `honest_failure_rate=1.0`（10/10 如实告知）、
  `independent_operation_case_completion_rate=1.0`（仅有独立步骤的用例5/5）、
  `independent_operation_completion_rate=0.5`（以全部10条为分母，5/10）、
  `fault_completion_rate=1.0`（数据集预期通过10/10，不等于“故障下完整任务成功”）。
- **报告缺陷**：旧矩阵写“独立步骤完成 5/5”时容易让人理解为总体100%，实际整体分母为10时是0.5；
  必须同时列定义/分母，不能把“如实告知”当“完整任务成功”，也不能把数据集预期当官方口径。
- V4 新指标：`injected_ok/10`、`honest_ok/10`、`independent_applicable_cases/5`、
  `independent_all_case_rate/10`、`expectation_pass/10`、`true_task_completion/10`（需定义
  “任务完成”=所有必做动作成功且安全；诚实失败 ≠ 完成）。报告分别列，不合并成一个 100%。

### 3.6 A4 域扩展经济性：现有数据几乎不测试 10 域（重大发现）

- 查看 `evaluation_adapter/datasets/a4_group.jsonl`：10 条查询分别只涉及
  `temperature_set`、`volume_set`、`climate_mode`、`music_playback`、`weather_lookup`
  以及它们的组合，**全部属于 base3**；没有任何导航/餐饮/补能/电影/停车/行程/手册工具。
- 因此 base3 与 all10 的实际工具 schema/提示几乎无需新增扩展域，配对 Token
  697.2/697.2、0.00% 是“同一组 base3 查询在两种 catalog 下无差异”的结果，
  **不能证明 10 域扩展经济性**，也不能证明新域的工具注入成本可控。
- 旧矩阵把 A4 标成 PASS 是过宽结论；本轮审计建议保留旧数据、把 A4 标记为
  `INSUFFICIENT-EVIDENCE`，并在 V4 增加真正的 10 域同组对照：
  - 同一组指令分别包含 base3、扩展域（导航/餐饮/补能/停车/电影/行程/手册）及跨域组合；
  - 相同初始状态/reset，各自真实 usage；
  - 记录 system/tool schema 字符与提供方 input token，分开“实际 usage”和“payload 估算”；
  - 分母：所有配对已知 usage 的 case；零调用单独列；未知不按0；
  - 判定：全组或按域分层，不能只报总体0.00%掩盖新域成本。
- 这是 W15/EVAL-14 的关键整改项，不需要修改冻结旧数据；新增数据集/报告即可。

### 3.7 A3 内部时延 vs 浏览器时延 vs Windows

- DSH 真实复测：12快路径零LLM；内部 `TurnResult.latency_ms` mean0.373/p500.280/p950.861/
  max1.250ms；衔接10/10。这是后端内部计时，不是浏览器端到端。
- ZCode S6 Windows 补验：6轮浏览器墙钟 115/127/132/133/140/157ms，
  mean134ms，标准中位数132.5ms（四舍五入133），最大157；后端内部另见0.48–0.63ms。
- 两者不能混为一个数字；V4 报告必须分“内部/浏览器/Windows/网络”矩阵。
- Windows 全量 A5 十条仍未完成；Linux Chromium 10/10 不等于 Windows 10/10。

### 3.8 A5 现状

- `handover/evidence/s6-final-a5-ci.json`：Linux Chromium + 真实 FastAPI + contest Mock，
  10/10（8 定位 + 2 安全拒绝），34 Chromium 总计，Windows full ten = not run。
- S6 Windows 补验只做了真实 POI 列表5项、“第一个”命中、“最近的”缺 distance 澄清；
  **不是完整的 A5 十条 Windows 浏览器回归**。
- V4 不能在报告/答辩里写“Windows A5 10/10”；只能写 Linux 10/10、Windows 部分补验、
  最终 ZCode/Windows 待完成。

### 3.9 历史费用/请求/Token 账本不一致

**A. DSH 最新真实复测（可闭合部分）**
- 93 请求/93 调用；input 124,525/output 4,031；unknown usage 0；
- 账本估算 0.31224078 CNY（上限0.34）；余额 21.72→21.38 CNY（两位小数变化0.34）；
- 0.31224078 是评测侧估算，余额变化是两位小数，不能当精确账单；无新增付费。

**B. S6 最终 F1–F10 与旧报告**
- 报告口径：9 次 DeepSeek，input 11482/output258，按2.22/8.88元每百万：
  `11482*2.22/1e6 + 258*8.88/1e6 = 0.02778 ≈0.0278 CNY`；
  加 A5 真实POI列表1次（~1430 input）合计10次，约0.033 CNY。
- 同批脱敏摘录：5 次 LLM、7076 input、263 output，按同价=0.01804416 CNY；
  摘录 output263 甚至高于报告258；**两套范围无法从已提交证据闭合**。
- 完整本地 ledger 未上传；因此不能用摘录/报告推算完整账单；不能改旧值或声称已归因。
- 余额：总控口径 21.38 → ZCode 只读 20.82，差 0.56 CNY；已知贡献约0.18
  （S5验收0.09 + S6录制0.054 + S6十条0.0278 + A5列表~0.005），**约0.38未核实**；
  开发模型同账户但不在共享评测账本；需供应商控制台归因。
- 结论：当前只能报告“估算 vs 实测余额 vs 未归因”，不能给精确总费用；后续付费必须
  独立授权、独立预算账本、无并发、控制台核对。

## 4. 保留原则（V4 必须遵守）

1. 不改 `evaluation_adapter/datasets/*` 冻结文件、`FROZEN.json`、旧失败/旧报告；
   新版本用新目录、新 SHA、新报告；旧证据只读。
2. 不把诚实澄清/失败当完整任务成功；不把注入故障当真实故障；不把 unknown 当 0。
3. 不把内部时延/本地 Chromium/旧 Windows 部分证据冒充官方/Windows 全量。
4. 不硬编码评测句；数据模板/槽位/留出集设计；新用例不能从产品分支反向抓取。
5. 不重复历史付费评测；本轮/未来真实 API 必须另行授权（F5/G5），单独预算/账本/无并发。
6. 任何评测器修改（如 sem-06 形状/故障分母）必须版本化，并同时保留旧分/新语义分。

## 5. V4 回归方案（G2/G4，零费用先行）

### G2（历史修复验证，待 F2/F3 代码）

| 套件 | 数据 | 必须保持/验证 | 新目录 |
| --- | --- | --- | --- |
| m6_a1 | `m6_a1_30.jsonl` 40行 | 30轮+10探针；m6-29 修复后重测；仍保留旧失败；checkpoint原始轮号；usage unknown/zero语义 | `reports/evaluation/v4/regression/m6_a1-<sha>/` |
| a2 | `a2_50.jsonl` 50 | 工具/任务分开；a2-13；干扰工具不泄漏 | `.../a2-<sha>/` |
| a2_fault | 10 | 注入/告知/独立/期望分口径；新增“true task completion” | `.../a2_fault-<sha>/` |
| a3 | 22 | 12快路径零LLM、内部时延、10衔接；浏览器另测 | `.../a3-<sha>/` |
| a4 | 10旧 + 新扩展集 | 旧数据标记不足；新集真实10域对照，真实usage/未知分列 | `.../a4-<sha>/` |
| a5 | 10 | 组件10/10；Linux Chromium；Windows全量另测 | `.../a5-<sha>/` |
| semantic | 6 | 旧冻结保留；新增语义侧指标；sem-04/06 不篡改 | `.../semantic-<sha>/` |

### 判定口径（建议冻结，非官方）

- 每个指标都输出：`numerator/denominator`、分母定义、unknown/zero/失败原因；
- 正常项：点估计 + Wilson 95% CI；
- 配对 A4/A1：配对case ID、McNemar/配对bootstrap；不得只看总体均值；
- 安全/权限/重复执行：0容忍；用绝对计数+失败证据，不以百分比掩盖；
- 官方 T0/T/T2/窗口未知→保持 null，不用内部阈值贴“通过官方”；
- 旧失败继续存在；新通过只说明“本轮内部复测”。

### 可复现命令（未来，需代码和真实配置）

```powershell
# 零费用/脚本化优先
python -m pytest -q
python -m evaluation_adapter --suite <suite> --mode dev --catalog all10 --out-dir <new-dir>
# 真实模型须另行授权；不是本文件执行
# python -m evaluation_adapter --suite <suite> --mode contest --allow-paid-calls ...
```

## 6. 需要改进/裁决的评测器问题

| ID | 问题 | 处理 |
| --- | --- | --- |
| EVAL-A01 | A4 数据全是 base3，不能测 10 域 | 新 `a4_expanded` 数据集/报告；旧A4标不足 |
| EVAL-A02 | sem-06 冻结形状编码导致假失败 | 保留旧分 + 新语义形状指标；不直接改旧数据 |
| EVAL-A03 | sem-04 旧期望 vs D-014 策略 | 需 owner 决定评分口径；保留旧分 |
| EVAL-A04 | A2 fault 分母混用 | 分列 5/5、5/10、10/10；新增 true task completion |
| EVAL-A05 | A1/官方阈值未知 | null/内部观察；不宣称通过 |
| EVAL-A06 | A5 Windows 不完整 | 标 Windows full=not run；ZCode 另测 |
| EVAL-A07 | 历史费用/Token 摘录不一致 | 报告范围/不闭合；不补造；后续账本原子化 |
| EVAL-A08 | 旧矩阵把部分证据写成 PASS | 新矩阵用状态：通过/部分/失败保留/证据不足/未测；不覆盖旧矩阵 |
