# DriveMind V3 · S5 前端验收与交付准备交接（ZCode / test/v3-s5-acceptance）

基线 `ef8c904886d14da7c9b4e3e60cff84986a8bd84e`（Release 工作区，`.env` 原样保留）。产物:`handover/s5-acceptance.md`(本文件)、`handover/s5-a5-frozen-cases.md`(执行前冻结)、交付素材 `Desktop/drivemind/Materials/`。

## 预算与协调

- 预检:DeepSeek 余额 11.79 元、模型 `deepseek-flash` 可用(`/user/balance`,密钥仅脚本内存使用,未打印)。
- **实际消耗**(账本 contest 轮次统计):20 次 DeepSeek outbound(全部 `thinking={"type":"disabled"}`),输入 36714 / 输出 678 tokens,**估算 ≈0.09 元**,远低于本方 4 元切片;高德请求全部免费额度。无失败重试、无追加预算。
- 负责人指示:DSH 批量评测运行期间暂缓付费调用——本方全部付费轮次在此之前已完成,此后零付费;后续仅离线工作。

## 第一部分 M1–M5 contest/all10 实机验收(真实 DeepSeek + Mock 业务,浏览器实测)

| 项 | 指令(实测) | 结果 | 判定 |
| --- | --- | --- | --- |
| M1 隐式·冷 | 「我有点冷」 | 升温至 24°C(模型合理解读,非固定+1) | ✓ |
| M1 隐式·闷 | 「车里有点闷」 | 切换通风模式 | ✓ |
| M1 隐式·嗓子干 | 「嗓子有点干，想喝点东西」 | 意图→餐饮/饮品;模型澄清城市(未虚构)→补城市后工具真实执行(北京无匹配饮品,空结果如实) | ✓ |
| M1 变体 | 「请把车内的空调温度调整到24度」 | 24°C | ✓ |
| M2 条件跨域 | 「查上海的天气，如果下雨就播放音乐」 | 上海小雨→音乐播放(条件分支正确) | ✓ |
| M2 多步顺序 | 「把空调调到25度，音量调到50，然后播放音乐」 | 三步全部执行 | ✓ |
| M3 相对/省略 | 「再高两度」(快路径 0 LLM)、「音量再高一点」 | 25→27;50→60 | ✓ |
| M3 十轮+召回 | 13 轮后「之前调到的音量是多少」「那温度呢」 | 「第9轮从50%调高到60%」「第8轮从25°C调高两度」——轮次级精确 | ✓ |
| M4 卡片/状态 | 全程 | 结构化卡片(非原始JSON)、来源标签、权威状态版本号逐轮联动 | ✓ |
| M5 播报 | 负责人亲自试听 | 可听、停止有效;**零 Markdown/JSON/代码符号**(账本全量扫描 32 条 speech) | ✓ |

模式合规:contest 业务全部 Mock 并如实标注「模拟」(负责人问询后已说明该标注为赛事合规要求);地图在 contest 降级并如实展示;S4 live 云语音证据与本次 contest 浏览器播报**分别标注**,未重复收费云语音测试。

## 第二部分 A5 十条冻结用例(真实页面+产品运行时,无 scripted seed)

冻结文件:`handover/s5-a5-frozen-cases.md`(执行前定稿)。断言以执行当时实际 DOM 顺序为准,账本核验请求 `ui.visible_ids` 与响应 `ui_target.id`。**逐例脱敏证据(含 DOM 顺序、visible_ids、目标 ID、模型调用、回复、首次失败与重跑)见 [s5-a5-evidence.md](s5-a5-evidence.md)。**

### 场景区分声明(负责人指派,如实标注)

- **列表替换**:A5-07 实机执行 ✓(视图更换后指代跟随新列表首项,不命中旧列表)。
- **同一列表实际重排**:产品流中不存在原地重排路径(每卡片轮新 view_id);该断言未在端到端执行、**不写为通过**;组件级补充证据:`frontend/tests/v3/ui-reference.spec.ts` + DSH a5 组件用例(性质:离线/组件级)。
- **无选中项指代**:A5-08 重跑实机执行 ✓(澄清 ui_reference_ambiguous)。
- **旧 revision 引用**:产品前端只发送当前视图(设计使然);实机意外覆盖 **A5-补1**:空结果视图上指代 → `ui_context_invalid`「页面结果已失效」澄清,不臆测执行;另引后端 runtime 单测(组件级)。
- 首次失败与重跑(前置未成立/空结果)均如实记录,断言未改、失败未删。

### 播报合规归档

32 条 contest speech 全量扫描(零 Markdown/JSON/代码符号)归档于 `handover/evidence/s5-speech-scan.txt`;contest 会话截图 `handover/evidence/s5-contest-session.png`。负责人试听记录:S4 CosyVoice(可听,音色机械)+ S5 浏览器合成(可听)分别标注。

| # | 前置/列表 | 指代 | 实际目标 | 判定 |
| --- | --- | --- | --- | --- |
| A5-01 | 上海餐厅 4 家(真实模型生成) | 第二个 | 巷尾面铺(DOM#2) | ✓ |
| A5-02 | 复用同视图 | 评分最高 | 江畔茶餐厅(4.7 唯一最大) | ✓ |
| A5-03 | 复用同视图 | 最便宜 | 巷尾面铺(¥32) | ✓ |
| A5-04 | 点击第3项→aria-pressed=true | 查看这个餐厅的详情 | 江畔茶餐厅详情(地址/人均/评分/距离全一致,ui_target 经 ToolContext 传递) | ✓ |
| A5-05 | 北京充电站 2 家 | 第一个 | 青禾广场快充站(DOM#1) | ✓ |
| A5-06 | 复用同视图 | 最近 | 青禾广场快充站(1.3km) | ✓ |
| A5-07 | 上海加油站 3 家(视图替换) | 第一个 | 云杉路综合能源站(新列表#1,未命中旧列表) | ✓ |
| A5-08 | 视图更换后无选中(停车场列表) | 就这个 | **澄清 ui_reference_ambiguous**,不臆测执行 | ✓ |
| A5-09 | 电影列表 7 部 | 第二个 | 山城夜话(DOM#2,含"不代表真实排片"标注) | ✓ |
| A5-10 | 民谣列表 4 首 | 第二个 | 山谷里的回声(DOM#2) | ✓ |

- **10/10 通过**。指代轮全部 `path=ui`、0 LLM(0.27–0.76ms);列表生成轮为真实 DeepSeek 规划。
- 账本核验:`visible_ids` 与 DOM 顺序一致;A5-07 请求 `selected_id=null` 证明前端在视图更换后清除过期选中;A5-08 首次执行因前置未成立(合法连续指代,正确延续到同视图目标)而重跑,已如实记录——不是迁就断言,断言本身未改。
- 过程中两次空结果(饮品/音乐关键词)均如实反馈,重新组织查询后执行,不掩盖。
- 证据截图:`Materials/screenshots/contest-m5-a5-session.png`(列表卡片、指代回复 0 LLM、状态联动)。

## 观察项与最小修复建议(均为非阻塞,未擅改)

1. **播报音质「机械」**:contest 浏览器播报=Windows 系统 TTS 音色(live 云 CosyVoice 为 16kHz)。备选方案已在 S4 报告:采样率提升(DSH `services/speech.py` 单参数)与 `DASHSCOPE_TTS_VOICE` 自然音色;未擅自更换。
2. **列表播报偏长**:列表类 speech 131–196 字(逐条朗读)。建议后续做摘要化播报(「找到4家,评分最高的是…」),归属 core describe/前端播放策略,S5 不动。
3. **召回轮状态标记**:历史召回回复正确但 `status=clarify` 使 UI 显示「待澄清」badge,语义归 core(建议 core 对带 message 的召回轮返回 success),前端如实呈现,未改。
4. **dev 十域规划范围**:dev 规划器仅覆盖基础三域语法,contest/live 由真实模型承担——设计如此,已在报告与视频中避免误导表述。

以上均不影响本次评分项演示;第 3 项建议 Codex 在 S5 core 分支评估,属一行语义修正。

## 第三部分 初赛交付准备(Desktop/drivemind/Materials,与测试证据分离)

- `tech-report/技术报告大纲.md`:≤10页结构;**DSH PR #33 冻结基线已填充**(M6/A1 30轮曲线与探针 9/10、A2 94%/92%、A3 12/12 零LLM+0.62ms、A4 增幅 0.00%、A5 本方 10/10),全部标注「S5 冻结基线(优化前版本)·内部口径·非官方评分」,版本声明置于文档头部。
- `demo-video/演示视频脚本.md` **v2**:按负责人指定权重重排——跨域规划→隐式语义→30轮记忆→零LLM快路径→十域扩展→界面指代;字幕数字仅引用冻结基线并带「内部基线(优化前)」角标。
- `package/打包方案.md`:核查清单补依赖锁完整性、versions.md 人工记录复核项;`git archive` 首选方案与无密钥扫描不变。
- `screenshots/`:S4 live 地图覆盖物 ×2 + S5 contest 会话 ×1(脱敏,无密钥)。
- 负责人参与事项:预算协调决策(暂停并发付费)、M5 试听确认、contest「模拟」标注问询说明;最终打包/视频录制/提交由负责人批准执行。

## 复现

```powershell
cd Desktop\drivemind\Release   # 已在 test/v3-s5-acceptance @ ef8c904
# dev 离线回归:
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
npm --prefix frontend run test:e2e            # 22/22
# contest 实机:
$env:DRIVEMIND_MODE='contest'
powershell -ExecutionPolicy Bypass -File scripts\start-v3.ps1 -NoBrowser -Port 8773
# 账本核验:
node .drivemind\s5-verify.cjs
```

付费记录:本轮 20 次 DeepSeek、估算 0.09 元(4 元切片内),证据为本地账本 `.drivemind/ledger.jsonl`(未提交,报告引用脱敏统计);无批量评测、无充值。
