# DriveMind V3 · S4 Windows 整机验收报告（ZCode 本地 Harness，脱敏）

工作区 `Desktop/drivemind/Release`，分支 `rebuild/v3`，源码 `370d625162d3bfe70a4b9c3185cd2b3e520b3152`（含 PR #27/#29/#28，最终集成 CI 47545370239）。工作树全程干净，未合并、未改 main、未进入 S5。历史证据（PR #29 探测、PR #28 SDK 证据）与本次实测分开记录。

## 归档文件

- [s4-windows.md](s4-windows.md)——本验收报告（真实结果、实际 usage、调用次数、时延、人工录音/播报验证、费用估算、遗留问题）。
- [evidence/s4-windows-live-cockpit.png](evidence/s4-windows-live-cockpit.png)——live 组合查询全景截图（真实路线+加油站回复、模型规划徽标、地图覆盖物）。
- [evidence/s4-windows-live-map-overlays.png](evidence/s4-windows-live-map-overlays.png)——地图覆盖物特写（真实 POI 标记与「高德地图·真实渲染」徽标）。

未归档项（按规范排除）：`.env`（密钥）、`.drivemind/ledger.jsonl`（本地账本，报告仅引用脱敏字段）、`.drivemind/acceptance-sweep.py`（本地复现脚本，步骤已收录于报告）、本地依赖目录。

## 环境核查

- Python 3.12.10（py -3.12）、Node v24.17.0、Windows 10.0.26300。
- `scripts/setup.ps1` 在 Release 独立完成：py -3.12 venv + 哈希锁 pip 安装 + `npm ci`（97 包），退出码 0。
- `.env` 由负责人本地配置：16 个变量全部非空（模式/目录/账本、DEEPSEEK_MODEL/KEY、AMAP×3、DASHSCOPE×4、三模式超时、DEEPSEEK_THINKING）。仅做变量名存在性检查，未读取、未打印任何值。
- 可信 CA：`SSL_CERT_FILE` 未配置 → 使用系统信任库；全程 TLS 校验开启，未绕过、未信任未知证书（DSH 最终探测在该配置下成功）。

## 第一阶段：dev/all10 离线回归（本机实测，非 Linux 结果转述）

| 命令 | 结果 |
| --- | --- |
| `DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 .venv/Scripts/python.exe -m pytest -q` | **524 passed**，1 条既有 Starlette TestClient 弃用警告，73.82s |
| `DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10 .venv/Scripts/python.exe scripts/generate-v3-contract.py --check` | 通过（OpenAPI 与生成 TypeScript 一致） |
| `npm --prefix frontend run build`（含 vue-tsc 类型检查） | 通过（js 94.75kB / gzip 37.59kB） |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<本地chromium> npm --prefix frontend run test:e2e` | **22/22 通过**（17.6s），含 Windows 路径/编码相关的替身与降级用例 |

服务以 `scripts/start-v3.ps1 -NoBrowser -Port 8773`（显式 dev/all10）启动：health 返回 dev/all10、**10 域 26 工具**；页面 200。

**功能验收扫测**（`.drivemind/acceptance-sweep.py`，HTTP 驱动同一会话，11/11 通过）：

- 快路径零 LLM：「把主驾空调调到24度」→ `path=fast`、llm_calls=0、temp 24
- 相对温度：「再高两度」→ 26；撤销「撤销刚才的温度调整」→ 24；重做「重做」→ 26
- 音量/音乐状态联动；跨域条件「查上海天气，如果下雨就开启除湿，无论如何把音量调到30」→ 除湿+音量执行、音乐分支未执行（条件隔离）
- 界面指代：按实际显示顺序上报 visible_ids 后「第二个」→ `path=ui`、定位 s2 空调模式
- 多轮记忆：12+ 轮混合操作后「之前调到的音量是多少」→「主驾那次操作后，音量是60%」（状态与召回一致，含说话人归属）
- 澄清不虚构：「帮我查」→ status=clarify
- 账本零真实调用：20 条条目全部 mode=dev、max llm_calls=0、无 outbound 供应商尝试
- Windows 编码：全程 UTF-8 JSON 体、账本 UTF-8 读取正常，无 GBK 乱码（早期 curl 中文乱码问题通过文件体规避，产品链路无此问题）

## 第二阶段：live/all10 真实端到端（最小必要调用）

服务以 `scripts/start-v3.ps1 -NoBrowser -Port 8773` 读取负责人 `.env` 启动：health 返回 **live/all10**；`/api/v3/map/config` 返回 `available`（js_key 在场、serviceHost=`/_AMapService`）。

**① 真实 DeepSeek 规划 + 高德天气**（浏览器实际操作，「查一下上海的天气」）：
回复「上海天气：晴，21°C」；卡片来源**实时服务**；元数据：模型规划 · 模型调用 1 次 · 输入 521 / 输出 23 tokens · 2342ms。

**② 组合跨域真实业务**（「帮我查从北京南站到天安门的驾车路线，再找几个附近的餐厅和加油站」）：
一次 DeepSeek 规划（输入 2008 / 输出 91 tokens，缓存命中 256）驱动三个真实业务：
- **导航路线**（实时服务）：北京南站→天安门 8.4 km / 29 分钟；
- **餐厅** 5 家真实 POI：名称/地址/人均/评分/距离/typecode 齐全，「未由高德返回的字段按未知处理」；
- **加油站** 5 个真实 POI：「高德未返回实时油价与枪位状态，均按未知处理」。
地图真实覆盖物：POI 标记与路线在画布可见（截图归档于 [handover/evidence/s4-windows-live-cockpit.png](evidence/s4-windows-live-cockpit.png) 与 [handover/evidence/s4-windows-live-map-overlays.png](evidence/s4-windows-live-map-overlays.png)），无 WGS84 排除提示、无错误态。

**③ 账本证据**（`.drivemind/ledger.jsonl`）：3 条 live 轮次、3 次 outbound DeepSeek 尝试全部
`thinking={"type":"disabled"}`（D-010）、`status=succeeded`、provider=deepseek model=deepseek-flash；
usage 逐字段真实记录（521/23、2008/91 缓存命中 256、1531/67 缓存命中 256，缓存命中未从实际输入扣除）。

**④ 真实麦克风录音 → Paraformer → 转写 → 标准 turn**（负责人亲自操作，其本人浏览器）：
账本记录 `input_source=transcript`、query=「空调调到24。」（自然口语转写含标点）→ `path=fast`、
status=success、llm=0、temp=24。全链路：浏览器 16kHz PCM16 WAV → 云 Paraformer realtime v2 → 转写 → 快路径执行。

**⑤ CosyVoice 播报与停止**：自动化触发播报（内嵌面板）后「停止播报」按钮出现并可交互停止，未降级浏览器合成（云端音频返回）；负责人**在自己的浏览器中亲耳听到云端语音**，确认可听、可停。🔊 观察项：**「声音很机械」**——功能正常，音质待优化（见待决）。

**⑥ 代理白名单**（D-012）：`api.py` MAP_ROUTES 保持且仅两条（`/v4/map/styles`、`/v3/vectormap`）；SDK 遥测 `/_AMapService/v3/log/init` 404 为非阻塞（历史证据 PR #28 + 本次地图渲染/覆盖物均正常）。

## 真实调用计数与费用估算（本次验收，20 元共享池内）

| 服务 | 次数 | 用量 | 估算费用 |
| --- | ---: | --- | ---: |
| DeepSeek deepseek-flash | 3 次 outbound | 输入 4060 / 输出 181 tokens（含缓存命中 512） | ≈0.011 元（保守峰谷价+7.4 汇率） |
| CosyVoice cosyvoice-v3-flash | 2 次任务（内嵌面板播报 + 负责人浏览器播报） | 合计约 100 计费字符 | ≈0.010 元 |
| Paraformer realtime v2 | 1 次任务（负责人录音，时长供应商未回传=unknown） | 按音频约 5s 估 | ≈0.001 元 |
| 高德 Web 服务 | 随上述轮次（天气 1 + 路线/POI 约 4 HTTP） | 免费额度内 | 0 |

本次合计 **≈0.022 元**；共享池累计（含 DSH 历史探测 0.0147 元）**≈0.037 元**，远低于 20 元。未充值、未批量评测（另 20 元保留）。账单以供应商控制台核对为准；Paraformer 计费时长保持 unknown。

## 失败项与待决事项

1. **音质观察项（非失败）**：CosyVoice 播报「声音很机械」。根因分析：(a) 适配器 `sample_rate=16000`（电话音质，闷/机械感主要来源）；(b) 默认音色 `DASHSCOPE_TTS_VOICE`（longanyang）偏播报腔。最小修复建议：(i) 零代码——负责人改 `.env` 音色为更自然的 CosyVoice 音色（如 longxiaochun/longxiaoxia 类）后点播报即可验证；(ii) 代码修复（采样率提升至 24k/48k）归 DSH `services/speech.py` 一处参数改动，前端无需变更。归属：DSH/负责人，建议纳入 S5 前小修。
2. **内嵌面板音频**：自动化触发的播报在内嵌浏览器面板中负责人未听到（面板可能不输出音频）；负责人在自己的浏览器中确认正常。验收结论以负责人本人浏览器为准，不影响产品。
3. 十域工具在 dev 模式的 HTTP 自然语言执行不可达（dev 规划器仅覆盖基础三域语法），十域真实执行由 live DeepSeek 承担（本次已验证路线/餐饮/加油站；导航 POI/充电站/停车/电影/行程/手册的 live 规划未逐一触发，属预期设计而非缺陷——工具可用性已在 health 26 工具/10 域确认，评分量化留待 S5 批量评测）。
4. S4 最终验收待负责人批准后方可进入 S5。

## 复现

```powershell
cd Desktop\drivemind\Release
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\generate-v3-contract.py --check
npm --prefix frontend run build
$env:PLAYWRIGHT_CHROMIUM_EXECUTABLE='<chromium.exe 路径>'; npm --prefix frontend run test:e2e
powershell -ExecutionPolicy Bypass -File scripts\start-v3.ps1 -NoBrowser -Port 8773   # 读取 .env 进入 live/all10
python .drivemind\acceptance-sweep.py   # 仅 dev 阶段适用
```
