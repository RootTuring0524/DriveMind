# DriveMind V3 · S4 DSH 后端真实服务专项交接

- 分支：`fix/v3-s4-backend`（从统一基线 `15adae30d97fd218113155952baed2ccc8da7167` 创建）
- 公共基线源码：`4fe4ad8f300da4387e40a6a18f0f089a128d43f0`（S3 三方集成 + 回归修复，CI 47537146454）
- 负责人决策：D-005（Paraformer/CosyVoice 真实协议）、D-006（浏览器优先 WAV，FFmpeg 可选）、
  D-007（探测 20 元 + 批量评测 20 元，两阶段记账）、D-008（S4 专项授权）、
  D-009（live 执行上限可配置、默认 60 秒；dev 8 秒；contest 独立配置）、
  D-010（IPv4/可信 CA/代理兼容性检查，不关闭 TLS、不改代理路由）、
  D-011（缺失供应商用量保持 null/unknown，不得等同于零费用；独立记录请求/时长/估算/免费额度/账单待核对）
- 未修改 `main`、未合并任何分支、未进入 S5；未修改核心公共文件（`core/`、`contracts.py`、
  `assembly.py`、`api.py`、`config.py`、`model.py`、`api`/契约生成类型）或前端。

## 1. 交付内容

### 1.1 百炼语音：官方真实 WebSocket 协议（`drivemind/services/speech.py`）

公共协议保持 `create_speech(settings) -> Speech | None`、
`async transcribe(audio, media_type) -> str`、`async synthesize(text) -> tuple[bytes, str]` 不变。

- **ASR（Paraformer `paraformer-realtime-v2`）**：`wss://dashscope.aliyuncs.com/api-ws/v1/inference`
  （官方文档的北京地域 legacy 域名；新 `{WorkspaceId}.cn-beijing.maas.aliyuncs.com` 需要业务空间
  ID，当前共享配置没有该变量）。握手 `Authorization: Bearer`；`run-task`（task_group=audio、
  task=asr、function=recognition、model、parameters.format=pcm/sample_rate/标点参数）→
  `task-started` → 二进制 PCM 分片（3200 字节/100ms）→ `finish-task` → 解析
  `result-generated.sentence`（按 `begin_time` 覆盖中间结果、跳过 heartbeat、按时间拼接最终句）
  → `task-finished`；`task-failed` 记录安全错误码；超时/连接关闭/协议异常不伪造转写。
- **严格 WAV 解析**：使用标准库 `wave` 校验 RIFF/WAVE、PCM、16bit、单声道、8000–48000Hz；
  只把 PCM payload 送入 Paraformer（`format=pcm`），**绝不把 WAV 容器头当作 PCM**；非 PCM16/
  单声道 WAV 或 webm/ogg/mp4/mp3 仅在存在可选本机 `ffmpeg` 时转 16k 单声道 PCM，否则
  `ToolFailure("speech_unsupported_format")`（核心 API 映射 415，前端退文字输入）。
- **TTS（CosyVoice `cosyvoice-v3-flash`）**：同一 WebSocket 端点；`run-task`（task_group=audio、
  task=tts、function=SpeechSynthesizer、model、parameters.text_type=PlainText、voice（
  `DASHSCOPE_TTS_VOICE`，默认 `longanyang`）、format=wav、sample_rate=16000、volume/rate/pitch、
  enable_ssml=false）→ `task-started` → `continue-task`（文本）→ `finish-task` → 二进制音频帧
  累积、`result-generated` 元数据、`task-finished.usage.characters`；返回 `(bytes, "audio/wav")`；
  `task-failed`/空音频/超时如实报错。
- **流式 WAV 容器修正**：CosyVoice 返回的 WAV 是流式头（RIFF/data 长度为 0x7FFFFFxx 占位值），
  适配器只改写 RIFF 与 data 两个长度字段为真实字节数（不改音频 payload），使浏览器与严格
  解析器可用；真实探测验证修正后 WAV 合法（16kHz/单声道/PCM16）。
- 证据：`tests/v3/test_backend_s4_speech.py`，37 用例，使用**本地回环 WebSocket 替身**完整
  模拟 task-started/result-generated/binary/task-finished/task-failed、鉴权头、PCM 分片、
  超时、协议错误、ffmpeg 有/无两种路径。无外部网络。

### 1.2 真实餐饮 POI 与加油站业务（D-008）

- `drivemind/services/dining.py`：live 模式用高德 `/v3/place/text` 搜索真实餐厅 POI；只暴露
  供应商实际返回的字段（人均消费→`price_cny`、评分、距离、typecode），未返回字段保持未知并
  在文本注明；价格/评分筛选仅在数值已知时生效并提示“部分结果未过滤”；空结果返回
  `source="real"` 空结果；网络/协议失败显式降级为 `source="mock"` + `degraded=true` +
  `detail`（如 `amap_unavailable`/`amap_timeout`/`amap_not_configured`）；`dev/contest`
  只使用自造 `dining.json`，不联网；`dining_detail` 在 live 下要求已核验 UI target，
  不从裸 ID 重建“真实”数据。
- `drivemind/services/energy.py`：新增充电站之外的真实**加油站**业务
  `energy_fuel_search` / `energy_fuel_detail`（Domain.ENERGY，扩展域，base3 不注册，A4 对照组
  工具集不变）。live 用高德真实 POI，只暴露实际返回的距离/评分/typecode；**不把高德
  `cost` 当成油价**，实时油价与枪位状态明确标未知；`dev/contest` 使用自造 `data/fuel.json`
  （12 条、6 城市）；详情需 UI target 且校验 `category="fuel"`。充电站实现保持不变（S4 保留）。
- 业务 fixture：`drivemind/services/data/fuel.json`（自造，不含真实品牌/交易）。
- 测试：`tests/v3/test_backend_s4_domains.py` 22 用例（注册、live 真实响应替身、降级、
  不虚构字段、确定性、UI 目标校验、dev/contest 零网络、fixture 完整性）。
- 评测回归：A2 数据 a2-13“附近按距离排序的加油站”允许 `energy_fuel_search`/`navigation_poi`
  任一相关工具；`tests/v3/test_backend_s3_integration.py` 工具集合同步为 base3 9 + 扩展 17；
  A4 base3 对照仍为原 9 个基础工具（不含新增域）。

### 1.3 高德真实调用稳定性修复（DSH 代码范围）

- Windows 双栈网络对 `restapi.amap.com` 通告不可达 IPv6，默认 httpx 客户端每次请求耗数秒于
  IPv6 尝试。`drivemind/services/amap.py`、`weather.py` 增加 `async_client()`：仅当
  `httpx.AsyncClient` 未被测试替身替换时，使用
  `httpx.AsyncHTTPTransport(local_address="0.0.0.0")` 强制 IPv4。实测单次 AMap 请求由 8–10s
  降至约 0.4–3s（仍受本机代理链路波动影响）。协议替身测试不受影响。
- `amap.budget()` 保持“执行器超时为硬上限、占 70% 留给显式 Mock 降级”的设计；上限放宽到 30s，
  使获授权的扩展超时探测可验证高延迟链路下的真实业务端点。**产品默认 8s 超时未改**（核心
  config.py 属 Codex），见待决事项。

### 1.4 真实服务最小探测（共享 20 元预算）

脚本：`evaluation_adapter/live_probe.py`（默认不发请求；`--allow-paid-calls` 才执行；先做
最坏情况预算估算，超 `--budget-cny` 立即拒绝；不重试、不充值、不自动改模型）。价格来源
（2026-12-05 官方页面）：

- DeepSeek `deepseek-flash`：输入缓存未命中 $0.15–0.30/M、输出 $0.6–1.2/M（峰谷价，按 7.4 汇率保守折算）；
  来源 <https://api-docs.deepseek.com/quick_start/pricing>
- Paraformer realtime：0.00024 元/秒，北京地域每月免费额度 36,000 秒；
- CosyVoice v3-flash：1 元/万输入字符（北京地域无免费额度）；
  来源 <https://help.aliyun.com/zh/model-studio/model-pricing>
- 高德 Web 服务：按现有免费配额使用，本次全部为免费额度内请求（控制台可核对）。
  协议/参数来源见第 4 节官方文档链接。

最终真实探测结果（`reports/evaluation/s4-backend/live-probe.json`，已脱敏，无密钥/Authorization）：

| 服务 | 结果 | 请求数 | 实际 usage / 数据 | 估算费用 |
| --- | --- | ---: | --- | ---: |
| DeepSeek 规划（产品 runtime，query=查一下上海天气） | 成功：`path=slow`、调用 `weather_lookup`、messages 证据可查 | 1 次 outbound | prompt 546 / completion 46 tokens | ≈0.0016 元 |
| 高德天气（live，真实） | `source=real`，未降级 | 2 HTTP | 返回真实天气 | 0（免费额度） |
| 高德餐饮 POI（live，真实） | `source=real`，3 条，仅返回 domain/price_cny/rating/typecode | 1 HTTP | 真实 POI | 0（免费额度） |
| 高德加油站 POI（live，真实） | `source=real`，3 条，未虚构油价/枪位 | 1 HTTP | 真实 POI | 0（免费额度） |
| 高德驾车路线（adapter 级，真实） | `source=real`，GCJ-02，283 点 | 2 HTTP | 10055 米 / 2756 秒 | 0（免费额度） |
| CosyVoice v3-flash（真实） | 成功，`audio/wav`，容器修正后严格解析合法 | 1 次任务 | 20 计费字符，81324 字节，16kHz/单声道/PCM16 | ≈0.002 元 |
| Paraformer realtime v2（真实） | 成功，转写与 TTS 输入文本完全一致 | 1 次任务 | 音频 2.54 秒；供应商未返回 `billable_duration_s`（保持 unknown） | 估算 ≈0.0006 元（按音频 2.54s×0.00024 元/秒；实际账单待控制台核对） |

- 本轮所有探测（含失败尝试与诊断）记录证据合计估算 **0.0147 元**；保守上限 ≤0.05 元，远低于
  共享 20 元探测池与 DSH 1 元切片。**未发生充值，未自动增加费用**。
- 首次尝试失败证据保留：`live-probe-attempt1-tls-error.json`（TLS 证书拦截）、
  `live-probe-attempt2-default-timeout.json`（原 8s 执行上限下超时）、
  `live-probe-attempt3/4-*.json`（AMap 链路波动）。最终成功证据为 `live-probe.json`；
  **历史证据本轮未被改写**，派生统计见 `probe-accounting.json`（见 §1.5）。
- 账单核对：DeepSeek/CosyVoice/Paraformer 最终以供应商控制台账单为准（本层只记录实际返回
  usage 与请求数）；Paraformer 计费时长缺失，只按独立音频时长估算并标注；高德为免费额度内
  请求（假设，待控制台核对）。脚本不读取、不输出、不提交任何密钥。

### 1.5 S4 最小补充修复（D-009 ~ D-011，本轮无真实 API 调用）

1. **高德业务子请求时限（D-009）**：`drivemind/services/common.py` 新增 `tool_budget()`：
   内部预算 = `Settings.timeout_s × 0.8`（下限 0.5s），**删除原 AMap 固定 30 秒内部上限**；
   `amap.budget()` 与 `weather.py` 统一改用该函数。协调后 live 默认 60 秒可配置、dev 8 秒、
   contest 独立配置，因此内部预算随之缩放（60s→48s、8s→6.4s、120s→96s），既不在仍有充足
   执行余量时提前降级，也保留 20% 时间用于明确失败反馈和显式 Mock 降级。
2. **IPv4 / 可信 CA / 代理兼容性（D-010）**：`amap.async_client()` 改为条件式 IPv4 钉扎——
   仅当“真实 httpx 客户端（未被测试替身替换）+ 无环境代理 + 主机可绑定 IPv4”时使用
   `AsyncHTTPTransport(local_address="0.0.0.0")`；存在 `HTTPS_PROXY/HTTP_PROXY/ALL_PROXY`
   等环境代理时保留 httpx 默认客户端，不绕过代理路由。**从不关闭 TLS 验证**（源码扫描断言
   无 `verify=False`/`CERT_NONE`），可信拦截 CA 继续通过标准 `SSL_CERT_FILE` 环境提供；
   未改变本机代理路由策略（无需向负责人申请路由变更）。
3. **缺失用量与计费证据（D-011）**：`live_probe._probe_speech()` 对 Paraformer 改为
   - `billable_duration_s` 缺失时保持 `null` 且 `usage_missing=true`；
   - 费用估算优先用供应商计费时长，否则用独立记录的 `audio_seconds_sent`×官方单价，并在
     `estimate_basis` 明确标注；无任何时长时估算为 `null`（绝不等于 0）；
   - 记录 `request_count`、`audio_seconds_sent`、`free_quota_assumption`
     （北京地域每月 36,000 秒，假设未验证）、`actual_bill_status="pending_console_verification"`；
     DeepSeek usage 缺失同样返回 unknown 而非 0；TTS 字符数缺失时按请求文本回退并标注。
   - 新增 `--summarise-dir`：只读取历史探测证据并生成派生 `probe-accounting.json`，
     标注每个文件的请求数、音频时长、用量是否未知、历史估算与“账单待核对”状态；
     历史实际调用结果文件保持字节不变（回归测试断言）。
   此前交接中“Paraformer ≈0.0006 元”应理解为**按时长估算**，不是账单为零的证据；实际费用以
   供应商控制台核对为准，共享预算仍需按保守上限计入。
4. 本轮**未调用任何真实 API**、未运行批量付费评测、未修改核心公共配置/前端；此前真实探测证据
   全部保留不变。

## 2. 测试与回归（实际执行）

```powershell
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='base3'
.venv\Scripts\python.exe -m pytest -q tests/v3            # 329 项：327 通过 + 2 项 Windows 本地编码失败（见下）
.venv\Scripts\python.exe -m pytest -q                     # 全量 518 项：516 通过 + 同一 2 项失败
.venv\Scripts\python.exe -m evaluation_adapter --suite all --mode dev --out-dir reports/evaluation/s4-backend/regression-supplement
npm --prefix frontend run build                           # 通过（本分支未改前端）
```

- 本分支测试：`test_backend_s4_speech.py` 37（替代 S3 旧 HTTP 协议替身测试）、
  `test_backend_s4_domains.py` 22、`test_backend_s4_probe.py` 16、`test_backend_s4_runtime_compat.py` 12；
  旧 `test_backend_s3_speech.py` 已删除（其验证的是已被 D-005 否定的旧 HTTP 协议，不保留误导性证据）。
- 所有本地失败仅 2 项，均为 **core 归属测试在 Windows 本地编码下的既有问题**：
  `test_core_s3_memory.py` 与 `test_core_s3_routing.py` 使用 `Path.read_text()` 未指定
  encoding，在 GBK 默认编码下读取 UTF-8 账本失败；Linux/CI（UTF-8）不受影响，故未修改
  Codex 归属测试。本分支新增测试均显式 `encoding="utf-8"`。
- 评测回归：`python -m evaluation_adapter --suite all --mode dev` 正常执行（真实模型套件仍按
  未授权付费标记 `blocked` / `partial` / `component`，不冒充官方口径），新增证据在
  `reports/evaluation/s4-backend/regression-supplement/`。
- 契约检查：本分支未改 API/契约/生成类型；Windows 工作区 CRLF 使
  `scripts/generate-v3-contract.py --check` 的字节比较报 not-up-to-date，规范化换行后生成内容
  与已提交 `frontend/src/v3/contracts.ts` 完全一致（`evidence-contract-normalised-compare.txt`），
  Linux/CI 预期通过。前端构建通过（`evidence-frontend-build.log`）。
- 全量测试日志：`reports/evaluation/s4-backend/evidence-pytest-v3.log`、
  `evidence-pytest-full.log`；补充修复后的日志为 `evidence-pytest-v3-supplement.log`、
  `evidence-pytest-supplement.log`。

## 3. 待决事项 / 需要负责人或核心协调（本轮未擅自修改核心）

1. **【已协调 D-009，待核心合并】执行上限与模型时延**：负责人已确认 live 执行上限可配置、
   默认 60 秒，dev 保持 8 秒，contest 独立配置。DSH 已按该协调完成：AMap/天气内部预算随配置值
   0.8 倍缩放且无固定内部上限，为明确失败/Mock 降级保留 20% 余量（60s→48s、8s→6.4s）。
   历史真实探测是在旧 8 秒上限下记录的（DeepSeek 10–28 秒、高德 6–36 秒），因此 product core
   的 60 秒配置需随核心分支合并后才在产品路径生效；本分支未改 `config.py/model.py`。
   仍建议核心评估对 `deepseek-flash` 关闭默认 thinking 以进一步降低时延（可选，不影响本分支）。
2. **【已按 D-010 检查，需负责人环境处理】TLS 拦截环境**：本机对外端点（api.deepseek.com）使用
   TLS 拦截代理，真实 DeepSeek 请求需要可信 CA 配置。本轮补充修复确认：TLS 验证**从未关闭**，
   `SSL_CERT_FILE` 等标准 CA 机制不会被适配器覆盖/剥离；当配置了环境代理时保留 httpx 默认客户端，
   不会绕过代理路由——**未改变代理路由策略**（无需申请路由变更）。产物在本机 live 运行仍需负责人
   在启动环境提供系统 CA（`SSL_CERT_FILE`）或调整代理规则（共享启动配置由核心/总控协调）。
   证据见 attempt1。
3. **【已按 D-011 处理】Paraformer 计费时长缺失**：供应商未返回 `billable_duration_s` 时适配器与
   探测脚本均保持 `null/unknown`，**不再把缺失用量折算为 0 元**；费用改用独立记录的
   `audio_seconds_sent`×官方单价估算并标注 `estimate_basis`，同时记录请求次数、免费额度假设
   （北京每月 36,000 秒，未验证）与 `actual_bill_status="pending_console_verification"`。
   历史证据未改写，派生统计见 `probe-accounting.json`；实际账单仍需负责人到供应商控制台核对。
4. **【需要核心】** 语音新协议仍需核心分支合并后由 `create_speech_adapter` 实际装配联调；本分支
   仅改 `drivemind/services/speech.py` 服务层，未改 API/契约；ZCode 端真实端到端需合并后验证。
5. **FFmpeg**：保持 D-006 结论——浏览器优先合法 WAV；webm/ogg/mp4/mp3 只有在可选 ffmpeg 存在时
   兼容转换，否则 415 文字降级；未打包 ffmpeg 二进制。
6. **Amap IPv4 钉扎（已按 D-010 收窄）**：仅在“真实客户端 + 无环境代理 + 主机有 IPv4”时生效；
   有代理环境保留 httpx 默认客户端不绕过代理；IPv6-only 主机自动跳过。TLS 验证从未关闭，
   协议替身测试不受影响（新增 12 项兼容性回归测试覆盖）。
7. **S4 真实探测剩余预算**：本轮使用 ≤0.05 元（保守上限）估算，共享 20 元池剩余充足；ZCode 的
   浏览器地图探测与后续合并后的 20 元批量评测仍按 D-007 两阶段记账，需负责人控制合计。

## 4. 来源、许可证与人工审核

- 协议来源（官方文档，2026-12-05 获取）：
  <https://help.aliyun.com/zh/model-studio/websocket-for-paraformer-real-time-service>、
  <https://help.aliyun.com/zh/model-studio/paraformer-client-events>、
  <https://help.aliyun.com/zh/model-studio/paraformer-server-events>、
  <https://help.aliyun.com/zh/model-studio/cosyvoice-websocket-api>、
  <https://help.aliyun.com/zh/model-studio/cosyvoice-client-events>、
  <https://help.aliyun.com/zh/model-studio/cosyvoice-server-events>、
  <https://api-docs.deepseek.com/quick_start/pricing>、
  <https://help.aliyun.com/zh/model-studio/model-pricing>。
- 依赖：未新增依赖；WebSocket 使用已锁定 `websockets==17.4`，HTTP 使用既有 `httpx`，
  WAV 解析使用标准库 `wave`。无第三方源码复制、无新增许可证负担。
- 新增代码为 DSH 团队 AI 辅助编写 + Lead 审查/测试修正；**人工审核状态：待负责人 PR 审核**，
  不把未验证项写成通过。真实调用证据仅来自本轮授权探测，脱敏后提交。

## 5. 文件清单（S4 变更）

新增：`drivemind/services/data/fuel.json`、`evaluation_adapter/live_probe.py`、
`tests/v3/test_backend_s4_speech.py`、`tests/v3/test_backend_s4_domains.py`、
`tests/v3/test_backend_s4_probe.py`、`tests/v3/test_backend_s4_runtime_compat.py`、
`reports/evaluation/s4-backend/*`（含派生统计 `probe-accounting.json` 与补充修复证据）。
修改：`drivemind/services/speech.py`（官方 WS 协议重写）、`dining.py`（live POI）、
`energy.py`（live 加油站）、`common.py`（`tool_budget()` 缩放预算）、`amap.py`（条件 IPv4 客户端、
无固定上限预算）、`weather.py`（复用缩放预算与条件客户端）、`evaluation_adapter/README.md`、
`evaluation_adapter/datasets/README.md`、`a2_50.jsonl`（a2-13）、
`tests/v3/test_backend_s3_integration.py`（工具集合 17）、
`tests/v3/test_backend_s3_dining_cinema_trip_manual.py`（详情文案断言）。
删除：`tests/v3/test_backend_s3_speech.py`（旧 HTTP 协议替身测试，已由 S4 WS 测试替代）。

## 6. 边界

不自行合并、不修改 `main`、不进入 S5；S4 最小补充修复本轮**未调用任何真实 API**、未运行
批量付费评测（第二笔 20 元保留至专项合并后）；未修改核心公共契约、API、配置、启动脚本或前端；
未改变代理路由策略、未关闭 TLS 验证；真实密钥未出现在任何文件、日志、证据或提交中。
