# DriveMind V3.0 · 最终整改 A 组交接

| 项目 | 版本 |
| --- | --- |
| A 组任务基线 | `541b953ac979456e1874885c8878d7e3ac42a51e` |
| 分支和 PR 目标 | `fix/v3-final-core` → `integration/v3-final-correction` |
| 历史归档及证据 | 旧交付 `9a48f43f3090b26e7ad17933810c6939e8496013`；历史真实量化产品 `9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`。 |

## 启动和接口

Windows PowerShell 用 `.\scripts\start-v3.ps1`，Linux 用 `sh scripts/start-v3.sh`。两者调用同一个 Python 启动器。一次安装一份哈希锁依赖，构建一次，监听 `127.0.0.1:8773` 并验证实际健康状态。旧 shell 或本地配置文件中的模式和目录不覆盖本次选项，供应商凭证的进程环境和 `.env` 加载规则沿用。赛事或无密钥启动分别加 `-Mode contest`、`-Mode dev`（Linux 用 `--mode`）。模式更改通过重启，端口冲突不会停止现有进程。产品 UI 没有切换入口，`/api/v3/health` 仍返回实际模式与配置布尔值，同源规则继续保护地图和语音。

正式评测入口保持 `python -m drivemind.evaluate --mode contest --catalog all10`。根 README 写明连续 JSONL、说话人、reset、退出码、实际工具顺序、真实 Token 和调用次数、账本及三类故障。实际用 UTF-8 BOM 输入通过，`contest` 连续调温/相对操作/撤销得 24→26→24°C，命令退出 0。另在 `dev` 运行三类故障，退出 1；天气工具被注入拦截，条件操作跳过，独立音量成功；两次模型故障有不同错误及完整注入账本，外部调用为零。DSH 使用同一公开接口更新评测适配 README；A 组候选未修改 DSH 文件。

## 对照评分子项的零付费核验

下表的本轮结论是内部回归。历史真实数据来自独立冻结版本，报告口径和旧失败保留。评分项来自 [需求基准](../REQUIREMENTS.md#2-l160分第57页)，历史数值详见 [S5 真实复测](s5-final-retest.md)。

| 评分项及子项 | 本轮可核验证据与结果 | 待核验 |
| --- | --- | --- |
| M1 · 自然语义、车控/天气/音乐三域、隐式需求 | Python 核心和 Chromium 覆盖相对温度、音量、天气与音乐组合；舒适度变体按当时温度作 ±1°C、16–30°C 上下限、闷则通风，疑问先澄清。实际 `contest` 口干走附近餐饮并标上海模拟位置，`live` 缺可信位置询问城市/地标。 | 任意表达的真实模型泛化及正式题库。 |
| M2 · 连续至少两工具、综合回复、跨域顺序及条件 | `test_core_s3_routing.py` 和 `cockpit.spec.ts` 验证天气、车控、模拟音乐有序执行，条件假或未知不会触发操作；本轮 CLI 故障实测独立动作仍完成；账本逐步保留顺序与事件。 | 当前合成树真实模型全量重放。 |
| M3 · 省略指代和十轮记忆 | 真浏览器连续十轮、不同说话人、最早历史温度、相对升温及撤销通过；现有 30 轮 Python 检索保留归属与已验证地点；A5 覆盖“就这个”。 | “换一个歌手”等依赖真实规划的当前反应，以及 30+10 真实模型复测。 |
| M4 · 同页、结果联动及结构化 | 对话、卡片、车辆状态同页；执行后可见温度和除湿联动；业务条目使用结构化渲染，来源标明实时/模拟/缓存和对应降级。浏览器结果实际重排。 | Windows 实机验收。 |
| M5 · 播放和简短口语 | `voice.spec.ts` 验证模拟音源播放、停止、不可用时浏览器降级；`test_long_list_speech_summarizes_without_changing_display` 检查口语摘要保留完整文本和卡片。播报意在听觉简明，展示提供完整条目。 | 百炼实际音色、合成请求和真机扬声器。 |
| M6 · 完整 messages/实际 Token、十轮及第十轮、来源 | 本轮 30+10 离线执行，主 30 轮中 21 轮有 messages、9 轮已知零调用用量，外部调用 0。账本测试验证原始 usage、聚合和未知值。历史真实第 10 轮 1647 input。逐模块来源、理由、方案取舍和人工审核状态见 `versions.md`。 | 当前真实 Token 和 T0 达标、负责人本轮人工审核。 |
| A1 · 5 轮预热、第 6 轮后上限、15/30 差异、10 道记忆探针 | 本轮离线套件完整遍历分组与探针，验证记录链。历史真实 10/10 记忆跨轮探针，第 6–30 轮最大 2219；内部 14–16 和 28–30 均值 1803.00、946.67，相对差为 −47.49%，绝对相对差为 47.49%。 | T、官方窗口及当前真实曲线。本轮离线记忆不作为真实模型比例。 |
| A2 · 50 条选工具、参数与确定性计算、故障后任务完成 | 本轮离线遍历 50 条和 10 条故障，受模型语法限制，用途是回归。Python 验证有序工具、目录扩展不重复执行、地理/列表排序、连续座位及参数校验；CLI 区分注入、反馈、跳过及独立完成。历史真实有序选择 50/50、整任务 49/50；10/10 故障注入并如实告知，5/5 有独立步骤的用例完成。 | 合成后对 `a2-13`、正式 50 条和故障计分口径的复核。 |
| A3 · 时延、零 LLM 账本、10 条衔接 | 当前离线 12/12 快路径零外部调用，运行时均值 0.477 ms（p95 1.6325 ms）；本地衔接 10 条无失败，另用 Chromium 验证相对动作和撤销。数值是运行时内计时。 | 组委会端到端计时；当前真实模型衔接指标由 runner 标为未知。 |
| A4 · 同组 3→10 域的 Token 与选择正确率 | 离线同组 10 对均运行，验证相同初态、动态 schema 和可扩展性；当前真实 Token 与正式选择率为未知。历史真实配对均值增幅 0.00%、两目录工具正确率均为 100%。 | T2 和当前真实供应商数据。 |
| A5 · 排序、属性、选择及安全拒绝 | 浏览器 + 真实 FastAPI + `contest` 自造数据，10/10 本地用例通过。覆盖 8 项定位（序号、可见重排、点击选中、最低价格、最近距离、最高评分）及 2 项安全拒绝（越界、过期快照）。附带组件套件 10/10，组件证据单列。 | 官方用例与 Windows 实机。 |

离线复现命令如下。输出目录使用新位置。报告的 `blocked` 是真实模型量化未执行，`component` 表示组件级测量。

```sh
DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 .venv/bin/python -m pytest -q
.venv/bin/python scripts/generate-v3-contract.py --check
npm --prefix frontend run build
npm --prefix frontend run test:e2e
.venv/bin/python -m evaluation_adapter --suite all --mode dev --catalog all10 --out-dir /tmp/drivemind-final-offline
```

本轮 589 项 Python 和 34 项 Chromium 测试通过，含 10 项真实浏览器与后端交互的 A5 用例。生成契约核对与前端构建通过。真实供应商调用 0 次。Linux 实际启动器验证了残留 `dev/base3` 不覆盖默认、三种显式健康状态、缺密钥提示、占用端口和退出清理。PowerShell 脚本待 Windows 新目录实机。旧冻结 `sem-04`、`sem-06` 差异及 `a2-13` 保留；DSH 真实业务整改、付费复测与后续报告由负责人在合成验收后另行安排。

## 源码允许清单和 ZCode 交付

使用负责人批准的合成源码 SHA，按 [允许清单](final-source-allowlist.txt) 从提交对象归档。清单包含共享入口 `scripts/start-v3.py`，同时保留 Windows/Linux 包装、安装、闭包、全部受控测试及脱敏评测证据。历史 `backend`、`benchmark`、`configs`、`contracts`、`mock_data` 和特定脚本用于包内完整回归。清单也保留移植许可证。

```bash
mapfile -t paths < handover/final-source-allowlist.txt
git archive --format=zip --prefix=DriveMind-V3/ --output=../DriveMind-V3-source.zip "$approved_sha" -- "${paths[@]}"
```

Git 源码包只包含空 `.env.example`。本地受控包装只由 ZCode 从负责人可信配置补一个 `DriveMind-V3/.env`，评委无需录入密钥。正式参赛包是否可带预配置文件、是否可将 live 用作正式业务流程，需负责人核对组委会口径；独立 `contest` 流程可供合规业务评测。记录最终提交 SHA、CRC、路径检查、文件数/大小、SHA256 及 Windows 干净解包实测，源码包限制 200 MB。排除 `.git`、虚拟环境、node_modules、模型权重、构建产物、私人日志、额外凭据和视频。GitHub/CI、报告和视频中只使用空模板、配置状态或脱敏数据。
