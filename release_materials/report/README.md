# DriveMind V3.0 技术报告 — 可编辑源与图表

> 本目录是 S6 技术报告的**可编辑源、图表与截图**。实际 PDF 仅保存在本地
> `Desktop/drivemind/Materials/tech-report/DriveMind-V3-技术报告.pdf`（按 S6_TASKS B 组不提交 PDF）。
> 报告所有数字来自冻结证据并由 `extract_data.py` 断言核对；内部自测不是官方评分，T0/T/T2 未知保持 null。

## 冻结信息

- 产品冻结 SHA：`9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`
- 交付证据冻结 SHA：`02e644f2591c3bb2d199efe055fa2877a3fd3c6e`
- 最终集成 CI：47604218691（583 项 Python、22 项 Chromium E2E）
- S5 交付证据归档 CI：47606570291（PR #34 合并，交付证据冻结 `02e644`）
- baseline 产品：`ef8c904886d14da7c9b4e3e60cff84986a8bd84e`；**baseline 评测证据提交**：`56f16e02966dcb0c6db378dacac72e409f508945`（不是产品 SHA）
- 报告版本：2026-12-06；PDF 10 页；内部报告版本，不冒充官方评分

## 文件

| 文件 | 作用 |
| --- | --- |
| `DriveMind-V3-技术报告.html` | **PDF 的实际可编辑源**（A4/10 页 CSS，字体 Microsoft YaHei） |
| `build_html.py` | 生成 HTML；读取 `data/report-data.json` |
| `build_charts.py` | 用 Pillow 生成四张真实图表；读取冻结 baseline/retest metrics |
| `extract_data.py` | 从冻结证据提取数字并断言核对，生成 `data/report-data.json` |
| `render_pdf.cjs` | 用 Playwright/Edge 将 HTML 渲染为 PDF（同时可输出逐页 QA 截图） |
| `data/report-data.json` | 报告中引用的结构化数字与来源索引（由 extract_data.py 生成） |
| `charts/` | 图 1 架构示意、图 2 真实 30 轮 Token 曲线、图 3 指标对比、图 4 A4/A3 对照 |
| `screenshots/` | 图 4 **S5 优化前历史** contest 浏览器证据（非最终产品 9521a69）与图 5 S4 Windows live 历史证据；只复用、不修改原文件 |

## 重新生成（Windows 本机）

```powershell
# 依赖：项目 .venv（docx 可选，不需要）、frontend/node_modules@playwright；Edge 已安装
$py = "C:\Users\Root Turing\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
& $py release_materials/report/extract_data.py
& $py release_materials/report/build_charts.py
& $py release_materials/report/build_html.py
$env:NODE_PATH = (Resolve-Path frontend/node_modules).Path
node release_materials/report/render_pdf.cjs `
  (Resolve-Path release_materials/report/DriveMind-V3-技术报告.html).Path `
  "C:\Users\Root Turing\Desktop\drivemind\Materials\tech-report\DriveMind-V3-技术报告.pdf" `
  .drivemind/s6-report-qa
```

- PDF 由 Chromium 打印，字体以子集嵌入；HTML 固定 10 个 `.page` 分页，页脚手工编号“第 X 页 / 共 10 页”。
- `screenshots/` 来自已核实的 ZCode/S4 证据，未做内容编辑；`contest-m5-a5-session.png` 是 **S5 优化前**
  历史实测截图（对应优化前产品基线，**不是最终产品 9521a69**），不能当作最终版本同场景实测；
  `s4-windows-live-cockpit.png` 是 S4 Windows live 历史证据，与 contest Mock 分开说明。
- 队名/联系人未确认，封面保留“负责人确认后填写”占位；不得擅自填造。

## 数据核对

`extract_data.py` 会断言：M6/A1 38/40→40/40、记忆 9/10→10/10、第 29 轮 4521→1289（-71.49%）、
后 25 轮最大 4521→2219；A2 47/50→50/50、46/50→49/50；A2 故障 10/10、10/10、5/5；
A3 12/12 零 LLM、内部 0.301/0.691/0.783ms、衔接 10/10；A4 配对 10/10、增幅 0.00%、正确率 100%/100%；
最终 100 次调用、130,657/4,088 tokens、估算 0.32636 元；以及 583 pytest/22 E2E。
原始 baseline/retest 证据在 `reports/evaluation/s5/`，未改写。
