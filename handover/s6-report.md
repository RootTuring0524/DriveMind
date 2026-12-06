# DriveMind V3 · S6 技术报告交接（DSH）

- 任务分支：`release/v3-s6-report`（共同基线 `219edee473aef36dd72ab7d72698baaad8636c09`）
- 产品冻结 SHA：`9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`
- 交付证据冻结 SHA：`02e644f2591c3bb2d199efe055fa2877a3fd3c6e`
- 最终集成 CI：47604218691（583 项 Python、22 项 Chromium E2E、契约与构建通过）
- S5 交付证据归档 CI：47606570291（PR #34 合并，交付证据冻结 `02e644`）
- baseline 产品：`ef8c904886d14da7c9b4e3e60cff84986a8bd84e`；baseline 评测证据提交：`56f16e02966dcb0c6db378dacac72e409f508945`（证据提交，不是产品 SHA）
- 角色：最终技术报告、可编辑源、图表、指标引用核对、handover；**未改产品、未新增付费评测、未改 main、未合并、未提交比赛**

## 1. 交付物

- 本地 PDF：`C:\Users\Root Turing\Desktop\drivemind\Materials\tech-report\DriveMind-V3-技术报告.pdf`
  - 10 页，1,536,825 bytes
  - SHA256：`2B2B8A3BCFE0AAEBCEAA9FAB5B34C85F701EBAFBF8DE506B51B66BB6F9FF2FAB`
- 本地可编辑源：`Desktop/drivemind/Materials/tech-report/source/`（HTML/CSS、构建脚本、data、charts、screenshots）
- GitHub 归档（本 PR）：`release_materials/report/`（HTML 源、`build_html.py`、`build_charts.py`、
  `extract_data.py`、`render_pdf.cjs`、`data/report-data.json`、4 张图表、2 张已核实截图、README）
- 报告内容：10 页结构为封面/摘要、总体架构、M1/M2、M3/M6、A1/A3、A2/A4、M4/M5/A5、
  实验方法与前后对比、创新/开源/AI 与真实人工贡献、部署/限制/总结。

## 2. 数据核对与来源

- `extract_data.py` 从冻结 baseline/retest 原始 metrics/ledger 提取数字并断言核对，生成
  `data/report-data.json`；报告与图表只引用该数据与原始证据。
- 关键数据：M6/A1 38/40→40/40；记忆 9/10→10/10；第 29 轮 4521→1289（-71.49%）；后 25 轮最大
  4521→2219；第 10/15/29/30 轮 1647/1962/1289/0；窗口 +25.55%→-47.49%；A2 47/50→50/50、
  46/50→49/50；故障注入确认 10/10、如实告知 10/10、独立完成 5/5；A3 12/12 零真实 LLM、
  内部 0.301/0.691/0.783ms、衔接 10/10；A4 配对 10/10、增幅 0.00%、正确率 100%/100%；
  semantic 4/6（保留 sem-04/06 差异）；最终复测 100 次调用，130,657 输入 / 4,088 输出 tokens，
  估算 0.32636 元；583 pytest / 22 E2E。
- baseline 与 retest 使用同一 `evaluation_adapter/datasets/FROZEN.json`；baseline 原始证据和冻结数据未被改写。
- 版本区分：**优化前产品基线 SHA = `ef8c904886d14da7c9b4e3e60cff84986a8bd84e`**；**`56f16e0` 是 baseline 评测证据提交**，不是产品 SHA；最终产品为 `9521a69`，交付证据为 `02e644`。报告与图表已按此区分。
- 真实/模拟边界：真实 DeepSeek Flash 规划与真实 usage 在 contest 中；contest 业务为自造 Mock；
  音乐/车辆/票务座位为模拟；真实高德与云语音只在 S4 live 历史证据中出现。真实模型与 Mock 不混写。
- 官方 T0/T/T2、题库、统计窗口未知，报告中全部保持 null；内部自测不是官方评分；A3 内部耗时
  明确标注不是浏览器端到端响应耗时。

## 3. 图表与截图

| 文件 | 内容 | 来源/说明 |
| --- | --- | --- |
| `charts/fig1_architecture.png` | 总体架构示意 | 自绘，标注“非截图”；依据 ARCHITECTURE.md |
| `charts/fig2_token_curve.png` | 真实 30 轮逐轮 input token 曲线 | 冻结 baseline/retest m6 metrics；零调用=0、缺失=null |
| `charts/fig3_metrics_comparison.png` | 优化前后内部指标对比 | baseline-summary + retest summary metrics |
| `charts/fig4_ablation_latency.png` | A4 配对输入 Token + A3 内部时延 | 冻结 a4/a3 metrics；A3 明确非浏览器耗时 |
| `screenshots/contest-m5-a5-session.png` | **S5 优化前历史** contest 浏览器会话（非最终产品 9521a69） | 复用 ZCode 已核实截图（SHA256 `68435BEA…`），未修改；不是最终版本同场景实测 |
| `screenshots/s4-windows-live-cockpit.png` | S4 Windows live 真实高德/云语音证据 | 复用 S4 归档截图（SHA256 `D649B08C…`），标注为历史 live，不是 contest |

## 4. PDF 质量检查

- 页数：**10 页**（Chromium 打印 HTML 固定 10 个 A4 页；页脚“第 X 页 / 共 10 页”）。
- 字体：Microsoft YaHei/Segoe UI，PDF 含 `/FontFile2` 子集嵌入，无乱码。
- 版式：逐页 QA 截图检查无溢出/截断；图表/截图清晰，表格与正文分区。
- 文件大小：1,536,825 bytes（约 1.47 MiB）；SHA256 见 §1。
- 本轮修正：图 4/正文明确标注为 **S5 优化前历史实测**（非最终产品 9521a69）；区分 baseline 产品
  `ef8c904` 与评测证据提交 `56f16e0`；补充 S5 交付证据归档 CI 47606570291。
- 未使用的 Word 路径：本机 Word COM 导出环境异常，最终 PDF 改用 Chromium/Playwright 渲染；
  HTML/CSS 是可编辑源，构建脚本可复现。PDF 不提交仓库（按 S6 规则本地保存）。

## 5. 已知限制与内容口径

- a2-13（显式城市 + 地标 near 的 Mock 组合无结构化加油站）、sem-04（旧冻结期望 vs 新 D-014
  安全策略、产品正确澄清）、sem-06（冻结期望工具形状编码差异）均作为已知限制保留，未修改预期。
- A5：scripted 10/10 仅组件证据；ZCode 旧版本真实浏览器 10/10（含重跑）只作摘要，不是最终完整
  端到端；同视图重排与旧 revision 仅组件级验证。图 4 截图为 **S5 优化前历史实测**，不是最终产品
  9521a69 的同场景实测。
- 截图与数字均来自冻结证据/已归档报告；未伪造截图或数据；未声称全部代码原创，Cockpit Agent
  仅移植 6 个 Apache-2.0 Python 语言判据文件，旧 DriveMind 复用 state_store/scheduling/context
  与 Vue 结果卡结构。
- 队名/联系人未确认：封面使用“负责人确认后填写”，未编造。
- 最终 PDF 仍待负责人按赛事命名/提交要求最终检查；本报告不代替官方提交。

## 6. 归档 PR / CI

- 报告基础证据提交：`741eb5c977ede7d42a5ec8fde35dac5e37d81f4f`
- 本轮修正提交：`12d001f4df0163bcda72d11879ebb003f75dd829`
- GitHub PR：[#36](https://github.com/RootTuring0524/DriveMind/pull/36)，目标 `rebuild/v3`；**未合并**
- 修正提交 CI：成功 run
  [47619742005](https://github.com/RootTuring0524/DriveMind/actions/runs/47619742005) /
  [47619738723](https://github.com/RootTuring0524/DriveMind/actions/runs/47619738723)
- 本地 PDF：`C:\Users\Root Turing\Desktop\drivemind\Materials\tech-report\DriveMind-V3-技术报告.pdf`
  （10 页，1,536,825 bytes，SHA256 `2B2B8A3BCFE0AAEBCEAA9FAB5B34C85F701EBAFBF8DE506B51B66BB6F9FF2FAB`）
- 本地可编辑源：`C:\Users\Root Turing\Desktop\drivemind\Materials\tech-report\source\`
  （HTML/CSS、构建脚本、data、charts、screenshots；与仓库 `release_materials/report/` 一致）
- 本文件提交后的最终分支头与 CI 以 PR #36 当前 head 为准；未合并。

## 7. 复现命令

见 `release_materials/report/README.md`：`extract_data.py` → `build_charts.py` → `build_html.py` →
`node render_pdf.cjs`（NODE_PATH=frontend/node_modules，Edge/Chromium 已安装）。PDF 生成本地路径后
可用 Python/Word/PDF 工具核对页数与字体；本报告已核对 10 页与 FontFile 嵌入。
