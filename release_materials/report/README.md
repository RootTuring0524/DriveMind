# DriveMind V3.0 最终交付技术报告 — 可编辑源与图表

> 本目录是最终技术报告的可编辑源、图表与截图。正式 PDF 仅保存在本地
> `Desktop/drivemind/Materials/tech-report/DriveMind-V3-技术报告.pdf`（PDF 不提交仓库）。
> 报告量化数据来自 S5 冻结评测；HD 候选与最终交付版本未重新运行付费量化评测。

## 版本角色（严格区分）

| 角色 | SHA / CI | 说明 |
| --- | --- | --- |
| S5 真实量化产品 | `9521a69d13a84f2edefe00e50ed43b4b27d6b7b7` | 本报告全部真实量化指标的产品版本 |
| S5 量化证据 | `02e644f2591c3bb2d199efe055fa2877a3fd3c6e` | 冻结证据；S5 归档 CI 47606570291（历史 583 pytest / 22 E2E） |
| baseline 产品 | `ef8c904886d14da7c9b4e3e60cff84986a8bd84e` | 优化前产品；baseline 评测证据提交为 `56f16e0`（不是产品 SHA） |
| HD 视频录制候选 | `5fa224b142e6539c0f91e9ec6cea9a34f199e850` | 本报告图 4/5 实机截图的来源版本 |
| 最终集成交付 | `5ba0d6e48572ac3b92755ea581af09f814a56647` | 最终交付源码；最终集成 CI 47628753655（590 pytest / 27 E2E） |

**未在新版本重跑付费量化评测**：5fa224b/5ba0d6e 的双模式、UI、测试与交付整合不改变 S5 9521a69 的量化结论；
报告中不会把 S5 成绩写成新版本重测结果。真实高德/云语音与模拟车辆/音乐/票务严格分列。

## 文件

| 文件 | 作用 |
| --- | --- |
| `DriveMind-V3-技术报告.html` | **PDF 的实际可编辑源**（A4 / 10 页 CSS，字体 Microsoft YaHei） |
| `build_html.py` | 生成 HTML；读取 `data/report-data.json` |
| `build_charts.py` | 用 Pillow 生成四张真实图表；读取冻结 baseline/retest metrics |
| `extract_data.py` | 从冻结证据提取数字并断言核对，生成 `data/report-data.json` |
| `render_pdf.cjs` | 用 Playwright/Edge 将 HTML 渲染为 PDF，并可输出逐页 QA 截图 |
| `data/report-data.json` | 报告中引用的结构化数字、版本角色与来源索引 |
| `charts/` | 图 1 双实例架构示意、图 2 真实 30 轮 Token 曲线、图 3 指标对比、图 4 A4/A3 对照 |
| `screenshots/` | 图 4/5：ZCode HD 录制候选 5fa224b 的 live 实机截图；同时保留旧 S5 contest 与 S4 live 证据文件（未在最终 PDF 中使用，只复用、未修改） |

## 重新生成（Windows 本机）

```powershell
# 依赖：项目 .venv、frontend/node_modules@playwright；Edge 已安装
$py = "C:\Users\Root Turing\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
& $py release_materials/report/extract_data.py
& $py release_materials/report/build_charts.py
& $py release_materials/report/build_html.py
$env:NODE_PATH = (Resolve-Path frontend/node_modules).Path
node release_materials/report/render_pdf.cjs `
  (Resolve-Path release_materials/report/DriveMind-V3-技术报告.html).Path `
  "C:\Users\Root Turing\Desktop\drivemind\Materials\tech-report\DriveMind-V3-技术报告.pdf" `
  .drivemind/s6-report-final-qa
```

- PDF 由 Chromium 打印，字体以子集嵌入；HTML 固定 10 个 A4 页，页脚“第 X 页 / 共 10 页”。
- 运行双实例（报告第 10 页同款命令）：Windows `.\scripts\start-v3-dual.ps1`；Linux `sh scripts/start-v3-dual.sh`。
  默认 live:8773 / contest:8774；启动器校验两端 health 后打开 Mock 页面。
- 报告截图来自 ZCode HD 录制候选 5fa224b 的 live 实机，展示真实高德地图/路线/POI 与顶部 Mock/真实模式入口；
  车辆、音乐、票务仍为模拟，不冒充真实服务。
- 队名/联系人未获负责人提供，封面保留“负责人确认后填写”占位；不编造。

## 数据核对

`extract_data.py` 会断言既有量化值保持不变：M6/A1 38/40→40/40、记忆 9/10→10/10、第 29 轮 4521→1289（-71.49%）、
后 25 轮最大 4521→2219；A2 47/50→50/50、46/50→49/50；A2 故障 10/10、10/10、5/5；
A3 12/12 零 LLM、内部 0.301/0.691/0.783ms、衔接 10/10；A4 配对 10/10、增幅 0.00%、正确率 100%/100%；
其他既有指标同原报告。最终交付自动化更新为 590 pytest / 27 E2E（5ba0d6e，CI 47628753655）；
S5 归档 CI 47606570291 的历史结果为 583/22，两者分开记录。
原始 baseline/retest 证据在 `reports/evaluation/s5/`，未改写。
