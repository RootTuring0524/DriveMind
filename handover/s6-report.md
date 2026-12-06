# DriveMind V3 · S6 最终技术报告交接（DSH）

- 任务分支：`release/v3-s6-report-final`（基于最终集成交付源码 `5ba0d6e48572ac3b92755ea581af09f814a56647`）
- 最终集成交付 CI：47628753655（590 pytest、27 Chromium E2E、契约与构建通过）
- 报告角色：最终技术报告、可编辑源、图表、最终交付实机截图、指标引用核对、handover；
  **未改产品代码、未新增付费评测、未充值、未改 main、未合并、未提交比赛**
- 队名/联系人：负责人未提供真实信息，封面保留“负责人确认后填写”占位，**未编造**

## 1. 交付物

- 本地正式 PDF：`C:\Users\Root Turing\Desktop\drivemind\Materials\tech-report\DriveMind-V3-技术报告.pdf`
  - **10 页**
  - **1,399,825 bytes**
  - SHA256：`0C7612ECFC9763D8A42D0166F9DD67808B0A101FCDB21C65CDED260819AFCF04`
- 本地可编辑源：`Desktop/drivemind/Materials/tech-report/source/`（HTML/CSS、构建脚本、data、charts、screenshots、README）
- GitHub 报告归档（本 PR）：`release_materials/report/`（HTML/CSS 源、`build_html.py`、`build_charts.py`、
  `extract_data.py`、`render_pdf.cjs`、`data/report-data.json`、4 张图表、2 张 HD 实机截图、README）与本文件
- 报告 10 页结构：封面/摘要、最终交付架构、M1/M2、M3/M6 Token 曲线、A1/A3、A2/A4、
  双模式座舱/隔离架构/可见条目、S5 量化与最终交付版本、创新/开源/人工贡献、部署/限制/总结

## 2. 版本角色与数据边界（严格区分）

| 角色 | SHA / CI | 报告口径 |
| --- | --- | --- |
| S5 真实量化产品 | `9521a69d13a84f2edefe00e50ed43b4b27d6b7b7` | 全部真实量化指标只来自该版本；S5 证据 `02e644` |
| S5 量化证据归档 | CI 47606570291 | 历史 583 pytest / 22 E2E；不代表最终交付版本测试数 |
| baseline 产品 | `ef8c904886d14da7c9b4e3e60cff84986a8bd84e` | 优化前产品；`56f16e0` 是 baseline 评测证据提交，不是产品 SHA |
| HD 视频录制候选 | `5fa224b142e6539c0f91e9ec6cea9a34f199e850` | 图 4/5 的 live 实机截图来源；未重新量化 |
| 最终集成交付 | `5ba0d6e48572ac3b92755ea581af09f814a56647` | 最终源码与最终 CI 47628753655（590/27）；未重新付费评测 |

- S5 量化在 `9521a69` 上完成，全部旧指标、Token 曲线、分母、失败记录（a2-13、sem-04、sem-06）与官方未知项保持原样。
- `5fa224b`（HD 候选）和 `5ba0d6e`（最终交付）只做双模式、界面、测试与交付整合；本报告**没有**把 S5 结果称为新版本重测结果。
- 新增最终自动化测试结果：`5ba0d6e` 最终 CI 47628753655 为 **590 pytest / 27 Chromium E2E**。
- 真实/模拟边界：真实 DeepSeek 规划与真实 usage；真实高德地图/路线/POI、真实百炼 ASR/TTS 只出现在 live 实机/历史证据中；
  contest 业务为自造 Mock；车辆、音乐、票务/座位为模拟，不冒充真实服务。

## 3. 本轮报告更新

1. **主界面 Mock / 真实模式切换**：新增第 6 页说明——顶部模式入口、启动器 live:8773 / contest:8774、
   /api/v3/health 校验实际 mode/启动 ID/对端端口、只允许本机回环对端、切换时完成进行中请求/结束录音/停止播报/不重发旧指令。
2. **双实例隔离架构**：第 1、2、6 页统一说明两个独立进程、各自 Runtime/会话/历史/车辆状态/结果引用/语音地图能力/
   JSONL 账本（dual-<启动ID>/{live,contest}.jsonl），不共享可变状态、不跨实例复用 UI 引用。
3. **新增 ZCode 最新实机截图**：图 4/5 来自 HD 录制候选 `5fa224b` 的 live 实例（1920×1080 实际浏览器画面）：
   真实高德地图/导航路线、真实加油站/餐厅/充电站 POI、顶部 Mock/真实模式入口；车辆/音乐/票务仍显示模拟。
   明确标注截图**不是** S5 量化产品 `9521a69` 的截图，也不是 `5ba0d6e` 的重新量化评测。
4. **自动化测试更新**：全文最终交付口径由 583/22 更新为 590/27；S5 归档 CI 47606570291 的历史 583/22 分列保留。
5. **双模式启动命令**：报告第 10 页写入
   - Windows：`.\scripts\start-v3-dual.ps1`
   - Linux：`sh scripts/start-v3-dual.sh`
   并保留单实例 dev/离线入口与配置/安全说明。
6. **同步修改**：HTML、`build_html.py`、`build_charts.py`、`extract_data.py`、`data/report-data.json`、图注、README、本交接。

## 4. 图表与截图

| 文件 | 内容 | 来源/说明 |
| --- | --- | --- |
| `charts/fig1_architecture.png` | 最终交付双实例架构示意 | 自绘“非截图”；含 live/contest 隔离、独立账本、最终 CI |
| `charts/fig2_token_curve.png` | 真实 30 轮 Token 曲线 | S5 冻结 baseline/retest 9521a69；零调用=0、缺失=null |
| `charts/fig3_metrics_comparison.png` | S5 优化前后内部指标对比 | S5 量化产品 9521a69；未在新版本重测 |
| `charts/fig4_ablation_latency.png` | A4 配对 Token + A3 内部时延 | 同上；A3 明确非浏览器耗时 |
| `screenshots/s6-hd-live-route.png` | 真实地图 + 导航 + 双模式入口 | ZCode HD 候选 5fa224b 实机；SHA256 `221D8D8C…`；未修改 |
| `screenshots/s6-hd-live-poi.png` | 真实餐饮/加油/充电 POI + 双模式入口 | 同上；SHA256 `A39CCA8B…`；未修改 |

- 图 4/5 为真实浏览器实机画面，不是脚本合成；截图中的真实/模拟标签按界面原样保留。
- 所有图表/截图数字来自冻结证据，未伪造或补画指标。

## 5. PDF 质量检查

- 页数：**10 页**（HTML 固定 10 个 A4 页；页脚“第 X 页 / 共 10 页”）。
- 字体：Microsoft YaHei / Segoe UI；PDF 含 `/FontFile2` 子集嵌入，无乱码。
- 版式：逐页 QA 截图检查——封面/摘要、架构、三张数据图表页、双模式截图页、部署/证据索引均无溢出或截断；
  图片清晰度按 1920×1080 原图嵌入。
- 文件：1,399,825 bytes；SHA256 见 §1。
- 生成工具：Chromium/Playwright 打印 HTML；HTML/CSS 为可编辑源，构建脚本可复现。PDF 不提交仓库（按 S6 规则本地保存）。

## 6. 已知限制（保留原报告，未隐藏）

- a2-13：显式城市 + 地标 near 的 Mock 组合仍无结构化加油站；工具选择正确，属已接受的 Mock 数据限制。
- sem-04：旧冻结期望要求执行音量，产品按 D-014 新安全策略正确澄清（保留失败并单列策略差异）。
- sem-06：实际工具顺序正确但冻结期望编码差异导致形状失败（未修改预期）。
- A5：scripted 10/10 仅组件证据；ZCode 旧版本真实浏览器 10/10 为摘要、不是最终完整端到端；同视图重排/旧 revision 仅组件级。
- A3 内部耗时不是浏览器端到端响应；官方 T0/T/T2、题库、统计窗口未知；内部自测不是官方评分。
- 最终源码/包为 `5ba0d6e`；Windows 干净解压、MP4/ZIP 正式命名与赛事提交由负责人最终验收；本报告不代替官方提交。
- 队名/联系人未获负责人真实信息：封面保留“负责人确认后填写”，未编造。

## 7. 归档 PR / CI

- 分支：`release/v3-s6-report-final`（基于 `5ba0d6e`）
- 报告归档 PR：[#39](https://github.com/RootTuring0524/DriveMind/pull/39)，目标 `rebuild/v3`；**未合并**
- 报告归档证据提交：`977b1d6d57a41ae9589242e790aa0f2fc49b6106`
- 报告归档提交 CI：成功 run
  [47630255615](https://github.com/RootTuring0524/DriveMind/actions/runs/47630255615) /
  [47630233414](https://github.com/RootTuring0524/DriveMind/actions/runs/47630233414)
- 最终交付 CI：47628753655（590 pytest、27 E2E，已通过）
- 本交接提交后的最终分支头与 CI 以 PR #39 当前 head 为准；PR **未合并**

## 8. 复现命令

见 `release_materials/report/README.md`：`extract_data.py` → `build_charts.py` → `build_html.py` → `node render_pdf.cjs`
（`NODE_PATH=frontend/node_modules`，Edge/Chromium 已安装）。双模式运行：
Windows `.\scripts\start-v3-dual.ps1`；Linux `sh scripts/start-v3-dual.sh`。
本报告已核对 10 页、字体嵌入、逐页 QA；PDF 本地保存。
