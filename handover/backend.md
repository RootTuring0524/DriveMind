# DriveMind V3 · S3 DSH 后端与评测交接

- 分支：`feature/v3-backend`
- 冻结公共基线：`f5c175362f43a9fd60cb1d67160f3ec97886d205`（S2 验收 + S3 授权提交）
- 核心接口对齐：已 `git fetch origin feature/v3-core`，阅读提交 `21eb11d81ccaa6b9fef21d5cb0968eb1aee020b8` 的
  `handover/core.md`、`drivemind/contracts.py`、`drivemind/api.py`、`drivemind/assembly.py`、`drivemind/core/registry.py`。
  未合并核心分支、未切换工作分支、未修改核心/契约/API/配置/模型文件。
- 本轮真实外部服务调用：**0 次**（未配置任何真实凭证）；已知真实调用费用：**0 元**。
- 人工审核状态：**待负责人 PR 审核**。本文件不把未验证项写成通过。

## 1. 交付范围

按 `S3_TASKS.md` 的 DSH 分工实现：

1. 七域业务模块（导航、餐饮、补能、电影票务、停车、行程、车辆手册）通过公共扩展入口
   `drivemind/services/extension_domains.py::register_tools` 接入，**不另建后端**；
2. 完善基础三域：车控新增 `volume_adjust`（相对音量）、音乐新增 `music_search`，天气沿用真实高德+显式降级；
3. 高德真实天气/POI/路线/充电站/停车场适配（服务端 Web Key）与 Mock 降级，失败来源明确；
4. 阿里云百炼 ASR/TTS 服务层适配器（核心 HTTP 入口由 Codex 维护），同步工厂
   `drivemind/services/speech.py::create_speech(settings)` 严格对齐核心 `SpeechAdapter` 协议；
5. 结构化业务条目、稳定 ID、GCJ-02 坐标、确定性排序/座位计算、`ToolContext.ui_target` 校验；
6. 评测入口：`drivemind/evaluate.py` JSONL CLI 增强（文件输入输出/汇总/目录覆盖），
   `evaluation_adapter/` Python 函数入口、批量套件 CLI、报告与原始证据；
7. 内部自测套件与数据集：M6/A1 30 轮曲线+记忆题、A2 50 条+故障、A3 时延/账本/衔接、
   A4 3→10 同组对照、A5 UI 顺序/属性（组件级）；
8. 独立测试 `tests/v3/test_backend_s3_*.py`。

## 2. 十域工具目录（all10 共 23 个工具）

| 域 | 工具 | 说明 |
| --- | --- | --- |
| vehicle | `temperature_set`（value/delta）、`volume_set`、`volume_adjust`、`climate_mode`、`vehicle_status` | 共享模拟车辆状态；既有快路径不变 |
| weather | `weather_lookup` | live 真实高德天气；不可用时 fixture 且 `degraded=true`+`detail` |
| music | `music_playback`、`music_search` | 自造曲库 Mock，不真实播放/抓取平台 |
| navigation | `navigation_poi`、`navigation_route` | live 高德 POI/驾车路线（GCJ-02），失败降级；路线米数/秒数/轨迹由代码计算或高德返回 |
| dining | `dining_search`、`dining_detail` | 赛事/开发 Mock 餐饮（自造数据），任何模式不出网、不预订 |
| energy | `energy_charging`、`energy_station_detail` | live 高德充电站 POI；真实未返回的可用数/电价不编造 |
| cinema | `cinema_movies`、`cinema_showtimes`、`cinema_seats`、`cinema_book` | 全 Mock；SHA-256 确定性座位图与最佳连座，模拟锁座、不真实支付/出票 |
| parking | `parking_search`、`parking_detail` | live 高德停车场 POI；未返回的空位/价格不编造 |
| trip | `trip_plan` | 全 Mock；从 09:00 起代码计算到达时间/里程/停留时长，顺序确定 |
| manual | `manual_search`、`manual_read` | 全 Mock 自造手册，不抓取厂商文档 |

base3 仅 8 个基础工具（vehicle/weather/music），A4 对照显式使用 `catalog=base3`。
所有业务条目 `attributes` 含 `"domain"` 标量；ID 稳定且符合 `Identifier`；地点/路线标注 `gcj02`。

## 3. 真实服务与降级策略

- 选择矩阵：`dev/contest` → 自造 Mock 业务数据（不出网）；`live` 且配置 `AMAP_WEB_KEY` → 真实高德；
  `live` 无 Key → Mock 且 `degraded=true, detail="amap_not_configured"`；真实调用失败 → Mock 且
  `detail` 为安全错误码（如 `amap_unavailable`、`amap_timeout`），不编造实时价格/空位/可用桩数。
- 真实接口“成功但无结果”返回 `source="real"` 的空结果，不用 Mock 冒充。
- 服务端 Web Key 只在 `drivemind/services/amap.py` 请求内使用；错误码不含 Key/URL；账本脱敏测试通过。
- 地图前端配置与 `_AMapService` 代理、语音 HTTP 入口由核心 `api.py` 统一维护（见 Codex handover），
  DSH 未重复实现、未新增平行 HTTP 契约。

## 4. 百炼 ASR/TTS 适配器（真实调用未验证）

- 入口：`create_speech(settings)`，返回 `None`（未配置）或实现
  `async transcribe(audio: bytes, media_type: str) -> str`、`async synthesize(text: str) -> tuple[bytes, str]`。
- 协议假设：ASR 走 DashScope OpenAI 兼容 `input_audio`（wav/mp3 直传；webm/ogg/mp4 需本机 ffmpeg 转
  16k 单声道 wav，否则 `ToolFailure("speech_unsupported_format")` 由核心映射 415，前端可退文字输入）；
  TTS 走 DashScope 异步任务（提交 → 轮询 → 下载音频），返回 `audio/wav|audio/mpeg`。
- 已用 `httpx.MockTransport` 替身验证 64 个用例（含密钥不出现在 repr/异常/请求体、超时/错误传播、
  失败不编造转写或音频）；本机真实 ffmpeg 转码链路本地验证（PCM 16000Hz 单声道）。
- **真实百炼调用 0 次，协议细节未真实验证**；需负责人配置 `DASHSCOPE_API_KEY`、
  `DASHSCOPE_ASR_MODEL`、`DASHSCOPE_TTS_MODEL`（可选 `DASHSCOPE_TTS_VOICE`）后做受控最小探测。

## 5. 评测入口与内部自测

| 入口 | 位置 | 用途 |
| --- | --- | --- |
| JSONL CLI | `drivemind.evaluate`（`--input/--output/--summary/--ledger/--catalog`） | 逐轮 `TurnResult`、故障注入、批处理 |
| Python 函数 | `evaluation_adapter.adapter.evaluate_turn/evaluate_rows` | 回复、有序实际工具调用、input token、LLM 调用次数 |
| 内部套件 CLI | `python -m evaluation_adapter` | M6/A1、A2、A2 故障、A3、A4、A5 自测与报告 |
| 数据集 | `evaluation_adapter/datasets/` | 自造内部题（非官方题库），口径见 `datasets/README.md` |

套件状态语义：`measured`=真实配置下测量；`blocked`=缺真实模型/凭证/授权，不产出官方口径；
`component`=组件级测量；`partial`=部分指标可测。未知 T0/T/T2 保持 `null`。付费调用必须显式
`--allow-paid-calls` + live/contest + 已配置凭证，否则只在本地 Mock 配置下执行并标记 blocked。
真实调用费用以供应商账单为准，本层只记录尝试次数。

## 6. 量化自测结果（dev / 内部自测，非官方）

命令：`.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode dev --out-dir reports/evaluation/s3-backend`
（证据：`reports/evaluation/s3-backend/report.md|report.json`、`cases-*.jsonl`、`metrics-*.json`、`ledger-*`）

| 套件 | 状态 | 用例 | 已评估/通过 | 说明 |
| --- | --- | --- | --- | --- |
| a2 | blocked | 50 | 50/13 | 无真实模型，不产出选择正确率；mock 通过率不构成指标 |
| a2_fault | blocked | 10 | 10/6 | 故障注入被标记；完成率口径内部、无真实模型不测量 |
| a3 | partial | 20 | 16/15 | 快路径（实评 10 条，2 条恢复类因核心未合入被跳过）：零 LLM 率 100%，latency p50≈0.23ms/p95≈0.57ms（本机 `TurnResult.latency_ms`，非官方 T）；衔接探针需真实模型 |
| a4 | blocked | 10 | 10/10 | 仅给 messages payload 字符数及 chars/4 估算（本分支全量 catalog 下增幅 2.81，**不是**真实 token；合并核心动态路由后需重测） |
| a5 | component | 10 | 10/10 | 组件级 UI 指代解析（重排/序号/属性/选中项/失效拒绝）命中率 100% |
| m6_a1 | blocked | 40 | 40/15 | 30 轮 + 10 记忆探针；messages 证据 29 轮；官方 T0/T/T2 未知，无真实模型不产出曲线结论 |

其他证据（`reports/evaluation/s3-backend/evidence/`，另有 `reports/evaluation/s3-backend/README.md` 说明）：
- `python -m drivemind.evaluate` 正常批退出 0（4 轮：fast×2 + slow×2），故障批退出 1
  （工具故障 partial、模型超时/错误 failed，`injected_turns=3`）；mock 轮 token 保持 `null`。
- 回环 HTTP 冒烟（dev/all10，127.0.0.1:8875）：`/api/v3/health` 返回 10 域 23 工具；
  快路径 24→26°C 零模型调用；跨域“查上海天气→下雨除湿否则音乐”按天气分支执行；账本 3 行。
- 全量 `pytest -q`：**475 passed, 1 warning**（V3 286 项 = 基线 32 + 新增 254；warning 为既有
  Starlette TestClient 弃用提醒）。S3 新增测试：导航/补能/停车 89、餐饮/电影/行程/手册/音乐 46、
  语音 64、评测 18、属性 13、公共层 14、集成 10。
- `npm --prefix frontend ci` 与 `npm --prefix frontend run build` 通过（Vue 类型检查 + Vite 构建，
  `evidence/frontend-build.log`）。
- 契约生成检查 `scripts/generate-v3-contract.py --check` 在本 Windows 工作区因 git checkout CRLF 与
  `openapi-typescript --check` 的字节比较而报告 not-up-to-date；把生成结果规范化为 LF 后与已提交
  `frontend/src/v3/contracts.ts` **逐字节一致**（`evidence/contract-normalised-compare.txt`），本分支未
  修改契约/生成类型，Linux/LF CI 预期通过。

## 7. 测试与复现

```powershell
.venv\Scripts\python.exe -m pytest -q                        # 475 passed
.venv\Scripts\python.exe -m pytest -q tests/v3               # 285 passed
.venv\Scripts\python.exe -m pytest -q tests/v3/test_backend_s3_nav_energy_parking.py      # 89
.venv\Scripts\python.exe -m pytest -q tests/v3/test_backend_s3_dining_cinema_trip_manual.py  # 46
.venv\Scripts\python.exe -m pytest -q tests/v3/test_backend_s3_speech.py                  # 64
.venv\Scripts\python.exe -m pytest -q tests/v3/test_backend_s3_evaluate.py                # 18
.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode dev --out-dir reports/evaluation/s3-backend
.venv\Scripts\python.exe -m drivemind.evaluate --mode dev --input <turns.jsonl> --output <answers.jsonl> --summary <summary.json>
```

数据/证据目录：`evaluation_adapter/datasets/`（自造数据集）、`reports/evaluation/s3-backend/`（本轮证据）、
`drivemind/services/data/`（自造业务 fixture）。测试环境：Windows 11 + Python 3.12.10 + Node 24；
依赖按 `requirements.lock.txt` 哈希锁安装（本机 pip 缓存异常时使用 `--no-cache-dir`）。

## 8. 与核心接口对齐及待决事项（提交负责人）

已确认可合并项：
- 扩展注册签名 `register_tools(registry, settings)`、`Tool(name, domain, description, parameters, run)` 与
  `ToolContext.ui_target` 沿用核心基线；未改 `contracts.py/api.py/assembly.py/config.py/model.py`；
- 语音服务层按核心 `assembly.create_speech_adapter → services.speech.create_speech` 合同实现；
- 评测/产品同运行时，使用同一 `Runtime.turn`、账本与故障语义。

需要负责人/总控协调或决策的事项：
1. **真实服务凭证验证未授权**：缺 `DEEPSEEK_API_KEY`/`DEEPSEEK_MODEL`、`AMAP_WEB_KEY`、`AMAP_JS_KEY`/
   `AMAP_JS_SECURITY_CODE`、`DASHSCOPE_API_KEY`/`DASHSCOPE_ASR_MODEL`/`DASHSCOPE_TTS_MODEL`。请负责人安全配置后
   授权最少次数探测；本轮真实调用 0 次、费用 0。
2. **真实模型批量评测预算**：A2/M6/A3 衔接/A4 真实口径约需 148 次规划调用（50+40+8+20）另加重试；需统一预算与
   授权后再跑 `--allow-paid-calls`，不擅自增加费用。
3. **语音协议真实核验**：ASR OpenAI 兼容端点、TTS 异步任务字段均为协议假设，替身已验证、真实未验证；
   mp3 data URI 字面为 `data:audio/mp3`，若供应商要求 `audio/mpeg` 需按真实响应调整。
4. **ffmpeg 决策**：无 ffmpeg 时浏览器 webm/ogg/mp4 明确 415 降级文字输入；是否随工程附带 ffmpeg
   （新增资产）需负责人确认。
5. **产品默认 catalog**：共享启动脚本/`.env.example` 仍默认 `base3`；十域产品演示需 `DRIVEMIND_CATALOG=all10`。
   修改启动脚本属共享配置，建议由总控/ZCode 协调（A4 对照仍显式 base3）。
6. **A5 口径**：当前为组件级（脚本化 seed 视图 + 本地指代解析）；官方端到端指代需真实模型，待预算授权后补测。
7. **S2 基线测试 fixture 改名**：真实 manual 域经公共入口注册 `manual_search` 后，S2 基线用例自造同名工具会重复注册，
   已将测试内自造工具改名为 `fixture_manual_search`（仅测试夹具，语义不变），请负责人确认。
8. **Windows pip 缓存问题（环境观察）**：本机旧 pip HTTP 缓存导致 `pip install` 挂起，`--no-cache-dir` 可恢复；
   `setup.ps1` 属共享配置，是否加入该参数由总控决定。
9. 语音/地图核心 HTTP 入口需核心分支合并后联调；本分支未重复实现。`python-multipart` 由核心 PR 已授权加入锁文件。

## 9. 来源、变更与弃用方案（人工审核状态：待审核）

- 代码来源：S3 DSH 团队在本任务中新写（AI 生成 + Lead 审查与测试修正），未复制第三方代码；未新增第三方依赖。
- 未采用的方案：另建平行后端、自建语音 HTTP 契约、抓取第三方平台、真实交易/订票/支付、把 Mock 当真实数据、
  将替身 token 当真实 usage；地图代理与语音入口留在核心统一维护。
- Mock 数据：`drivemind/services/data/*.json` 与 `evaluation_adapter/datasets/*.jsonl` 均为本项目自造，
  **不是组委会官方 Mock 数据**，不含真实品牌/艺人/影片版权内容或真实用户隐私。
- 上游复用：S3 未新增上游移植；S2 语言模块等沿用 Codex/S2 基线与许可证记录（见 `versions.md`，由总控汇总）。
- 人工审核：代码与证据人工审核**未完成**，最终由负责人 PR 审核；本交接不声称已审核。

## 10. 文件清单（本分支）

新增：`drivemind/services/{common,fixtures,amap,navigation,energy,parking,dining,cinema,trip,manual,music,speech}.py`、
`drivemind/services/data/{cities,navigation,energy,parking,dining,cinema,trip,manual,music}.json` 与 `data/__init__.py`、
`evaluation_adapter/{adapter,runner,report,entrypoint,__main__}.py`、`evaluation_adapter/datasets/*`、
`tests/v3/test_backend_s3_*.py`（7 个文件）、`reports/evaluation/s3-backend/*`。
修改：`drivemind/services/base_tools.py`（新增 volume_adjust、注册 music_search）、
`drivemind/services/extension_domains.py`（注册七个扩展域）、`drivemind/evaluate.py`（输入输出/汇总/目录覆盖）、
`evaluation_adapter/{README.md,__init__.py}`、`tests/v3/test_baseline.py`（仅测试夹具改名，见待决 7）。

## 11. 边界

不自行合并 main/rebuild/v3、不进入 S4、不改 Codex/ZCode 授权模块；真实联网/真实模型/Windows 前端联调以
负责人授权与后续集成为准。正式评测使用赛事规定 Mock 业务数据与真实 LLM，未知 T0/T/T2 不猜测。
