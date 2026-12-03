# DriveMind Step 2 真实环境专项修复

基线 `99033b642e075810f36e3f574a9799646d6ef433`，集成 CI [47035491693](https://github.com/RootTuring0524/DriveMind/actions/runs/47035491693) 成功。修复代码与干净工作区测试 SHA 为 `1ee3b54c8748cbddb03e2bf9309ceded5ec92c97`。证据随单独的后续提交加入。阶段为 Step 2 R2，公共契约 0.3.0、评测数据、判定及 CI 配置均未变更。

## 连通性和口径

Linux 任务进程的六项密钥存在，八项非密钥参数与授权配置一致。dev、contest、live 分别以独立进程环境完成正式入口 `--check`，均通过且各为零次外部调用。dev 回归在只有回环网卡的容器内，没有传入供应商密钥。真实供应商与文档探测收到 `proxy_CONNECT=403 upstream_HTTP=000`，供应商未收到带凭据请求，真实请求为零，真实 Token 和供应商权限尚无证据。[绑定检查](logs/environment-bindings.txt) · [三种模式配置](logs/mode-checks.txt) · [公网探测](logs/provider-connectivity.txt)

| 项目 | 结果 |
|---|---|
| DeepSeek 普通答复、Function Calling、多轮、思考模式与真实用量 | **BLOCKED**。本地供应商替身覆盖非思考请求、两轮工具反馈和供应商用量解析。 |
| 高德 Web 地址、天气、路线、餐饮、加油、充电 | **BLOCKED**。已有高德传输协议替身与固定业务回归正常。 |
| 高德 JS 地图与同源安全代理 | **BLOCKED**。固定上游、密钥脱敏与拒绝外部重定向的本地回归通过。 |
| Paraformer 云 ASR 与 CosyVoice 云 TTS、真实供应商 MP3 | **BLOCKED**。本地协议音频、真实编解码和可信播放授权回归通过。真实 Windows 麦克风及扬声器 **NOT_RUN**。 |
| 正式 base3 contest 16 项 | **BLOCKED**。网络在供应商请求之前失败，未生成任何正式案例成绩。 |

## 复现与修复

| 专项 | 代码修复与证据 |
|---|---|
| RF-01 任务拆解 | 模型指令明确独立操作、显式条件、地点前置条件和顺序。已具备前提且经授权的独立操作优先执行。对原始复合语句的线上拆解质量仍需真实 DeepSeek 验证。 |
| RF-02 失败隔离 | 冻结报告明确限制失败后只能跳过。保持调度及 Guard 规则，新增回归验证先完成单次车辆写入、后天气因缺少位置失败、再跳过剩余操作，并返回部分成功。独立变更申请见 `management/requests/changes/S2-RF-INDEPENDENT-FAILURE.md`。 |
| RF-03 相对温度 | 明确模型使用 `delta_c` 和唯一座位目标，保留服务端有效历史、车辆版本与 Guard。既有连续十轮浏览器检查最终从 25°C 调至 23°C，执行面未新增绕行。含糊表达和复合句的供应商实测待验证。 |
| RF-04 定位与天气 | 基线前端每轮清空设备定位，基线规划器将手动起点与设备定位合并成单一标记。现在复用在本会话内同意取得且未过期的位置，服务端以原有 5 分钟、精度和允许时钟偏差边界校验。分别提供天气城市/地址、当前位置、手动起点查询。Playwright 核对实际请求中的三种选择和重复定位上下文。 |
| RF-05 语音 | 用阶段、异常类型和可能的 HTTP 握手状态区分本地解码、连接、任务启动和响应失败，日志排除供应商原文、密钥和音频。保留语音权限、取消、重放和回执规则。Windows 转写失败的供应商侧根因未确认。 |
| RF-06 反馈 | 工具回复用真实温度值和城市标签。天气定位失败提示授权或显式选地点。所有模式的快捷入口缺少对应工具记录时显示未执行。真实模型模式只有文本结果时显示已回复，天气卡区分最近一次观测。自由文本的语义识别仍需真实提供方验收。 |
| RF-07 集中回归 | 正式 dev 入口的两种分辨率、十轮记忆、权限及跨会话、三次 WebSocket 重连、车况同步实际执行。原始复合句和真实语音的修复前后线上记录因云代理阻塞而未生成。 |

## 自动化结果

| 验证 | 结果 | 原始证据 |
|---|---|---|
| 锁定安装 | 通过。首次容器安装缺少云根证书，改用已提供的信任根后完成，TLS 验证开启。 | [安装](logs/setup.txt) |
| Pytest | 583 通过，0 跳过，1 条现有警告。 | [日志](logs/pytest.txt) · [JUnit](pytest.xml) |
| WAV/WebM/Ogg | 三项实际编解码通过。 | [日志](logs/codec.txt) |
| 车辆、地图、语音定向集成 | 58 项通过，供应商 I/O 为测试替身。 | [日志](logs/focused.txt) |
| Chromium | 18 通过，0 跳过、0 不稳定。 | [日志](logs/playwright.txt) · [JSON](playwright.json) |
| 前端与契约 | 类型检查、构建、生成一致性、冻结字节和工作区检查通过。复跑脚本中的旧基线 SHA 使环境辅助检查先退出 1，更新目标 SHA 后单独复核通过。 | [构建](logs/build.txt) · [契约](logs/contracts.txt) · [最终完整性](logs/integrity.txt) |
| Step 1 Mock | 25/25，证据为干净工作区。 | [原始报告](step01-mock.json) |
| Step 2 base3 dev | 7/16，历史九条失败及原因逐项一致。 | [原始报告](base3-dev-rerun.jsonl) · [比较](logs/base3-baseline-comparison.txt) |
| 正式 dev 座舱 | 7 组通过。服务停机及端口释放验证通过。 | [运行记录](logs/official-driver.txt) · [浏览器结果](official-browser.json) · [1440 截图](screenshots/02-official-cockpit-1440x900.png) · [1280 截图](screenshots/03-second-tab-1280x720.png) |

真实验收需在相同代码、原始数据集和有出站许可的云会话复验。商用音乐、Step 2 冻结与 Step 3 仍待负责人决定。
