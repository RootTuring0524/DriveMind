# Step 2 R2 成员 B 交付报告

实现提交 `f7b4a2dc92b1ce920fa8c809a1f4a9c883f8f545` 位于 `feature/step02-b-tools-security`，合并请求目标为 `integration/step-02`。远程 main 和实施基线的 R2 管理记录确认 S2-B1–B5 获一次性授权。B 与集成发布基线均为 `10ebcc76e56326a66f1bab4e179c3e7fa229730a`。A0 冻结 `527c6e5e9fd7f8211de95d00c16fc23c4897fafc` 的公共契约 0.3.0、生成物和生成脚本已核对。 [B 基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46868995414) · [集成基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46868962781) · [A0 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46867999013)

## 实现与范围

| 任务 | 交付 |
| --- | --- |
| S2-B1 | `backend/tools/registry_v2.py` 从冻结的 29 项目录加载安全元数据和可独立使用的参数、结果 schema，按真实能力和执行配置公开。完整固定 Mock 下 `base3` 仅 D01–D03 共 18 项，`step2_extension` 加 D04/D05 共 21 项，其中合成试听仅限 fixture 并需要独立权限。未授权车窗、商业音乐及 D06–D10 无执行路径。 |
| S2-B2 | `backend/simulator` 和 `backend/tools/vehicle_v2.py` 实现独立空调开关、座舱除湿和风挡除雾。v1/v2 共用权威状态和锁，v2 提供 `stream_id`、提交版本、全量事件和有界历史。原八工具、相对温度、运动限制及 v1 接口保留。 |
| S2-B3 | `backend/services/maps` 实现高德与确定性 Mock。支持地址、POI、地点歧义、会话内短期地点 ID、经验证的设备位置或明确手填起点、天气和基于供应商数据的驾驶路线。附近餐饮/商店/医院、加油/充电查询区分直线与驾车距离；每次补能为最多三个最近候选补齐实际驾车距离/ETA。无路线、越权、定位不可用、耗时过长、限流和空结果均有独立行为。来源、采集时间、坐标系明确。供应商未返回轨迹、价格、空位、路况或耗时时保留未知或稳定失败。高德实时认证调用尚未验收。 |
| S2-B4 | `backend/services/music.py` 和 `music_catalog.py` 提供 `MusicProvider`、曲目/艺人/歌单搜索、选择、播放、暂停、上下曲和实际回执。命令先 pending，可信观察更新媒体 revision，跨会话资产访问及伪造、过期回执拒绝。合成 WAV 无外部版权素材。独立 Chromium 回执贯通，正式 API/前端接线仍由 A/C 负责。 |
| S2-B5 | v2 `DriveGuardV2` 拒绝未注册操作并复检内部权限、严格参数、来源和结果。车辆在同一锁内核验目标流和版本及候选状态，外部请求与音频不占车锁。高德固定 HTTPS 主机、路径及服务授权，校验公网 DNS、固定连接目标、保留 TLS 主机检查并拒绝重定向。限时限流，仅明确瞬时、收到响应头前的只读请求允许最多一次重试。live 禁故障注入，contest/dev 使用固定业务 fixture 并保持模式和沙盒状态隔离。未知写入停止并提示确认当前状态。 |

## 实跑证据

Linux x86_64、Python 3.12.14、Node.js 24.22.3、系统 Chromium。回归命令、退出码、受测提交、工作区状态和数据集哈希已存档。旧评测运行时工作区干净。 [环境与数据版本](../../../reports/tests/B/step02/environment.txt)

| 验证 | 实际结果 |
| --- | --- |
| 全量 Pytest | 442 项通过，较冻结基线新增 93 项。FastAPI 测试客户端有一条既有弃用警告。 [原始日志](../../../reports/tests/B/step02/pytest.log) |
| B 专项 | 142 项通过，覆盖 v2 新旧车控与版本、来源隔离、故障、授权网络语义、高德模拟响应解析和音乐流程。 [原始日志](../../../reports/tests/B/step02/b-focused.log) |
| 契约与前端 | v1 与 v2 契约一致性检查、TypeScript 检查及 Vite 生产构建通过。 [契约日志](../../../reports/tests/B/step02/contracts.log) · [前端日志](../../../reports/tests/B/step02/frontend.log) |
| 原有浏览器回归 | 6 项通过，含 4 项真实 v1 流程和 2 项 fixture。 [浏览器日志](../../../reports/tests/B/step02/browser.log) |
| Step 1 固定数据集 | 原有 25 案例全部实跑并通过，退出码 0。 [命令日志](../../../reports/tests/B/step02/step01-evaluation.log) · [逐案例原始结果](../../../reports/tests/B/step02/step01-mock.json) |
| 音乐独立实测 | Chromium 原生音频事件驱动实际 B 后端从选择加载到播放、暂停、恢复、自然结束、上下曲，版本从 1 到 7。探针使用合成 WAV 和独立测试桥接。 [音乐回执日志](../../../reports/tests/B/step02/music-chromium.log) |
| A+B 临时组合 | 在 A 的 PR #14 提交 `f41fc5226b1c2c5a38094c7de9ffb2ef4a0f36b6` 上用测试端口组装真实 A Runtime 和 B 服务，验证 HTTP 绝对/相对温度 25→23°C、v1/v2 共用状态、天气和路线 fixture、除雾和有序历史。未改 A/C 文件或共享分支。 [探针](../../../reports/tests/B/step02/ab-smoke.py) · [结果](../../../reports/tests/B/step02/ab-smoke.log) |
| 高德真实网络 | 未配置 `AMAP_WEB_SERVICE_KEY`。无密钥的公共区划连通性探测收到云代理 CONNECT 403，受限出站未允许 `restapi.amap.com`。真实认证业务调用未运行。模拟 HTTP 与 fixture 不计作实网。 [联网探测](../../../reports/tests/B/step02/amap-live-probe.log) |

## A/C 装配交接

- A 使用 `Step2Registry.list(profile)` 和为服务端会话绑定的 `DriveGuardV2.execute(call, profile)`。向 Guard 提供该会话已获授权的位置；沙盒创建独立 Simulator、注册与媒体服务，再绑定服务端签发的 `EvaluationSandbox`。沿用架构中的单一权威 Simulator，车况读取用 `snapshot/history/subscribe_v2`，游标过期或流切换后读当前全量快照。
- live 以批准的 `AMapTransport`、服务端 Key 和 `ServiceGrant(provider="amap", https_hosts=("restapi.amap.com",))` 构造 `TravelServices`/registry。实测需要允许固定公网地址连接并校验 TLS 的已授权出口。供方缺失或失败时保留原错误，禁止隐式转成 fixture。地理参考缓存仅保留短期的会话和配置作用域。
- A/C 将 `MusicService.bind_player`、`unbind_player`、`asset` 和 `record_receipt` 接入可信会话及实际播放器连接，连接断开释放绑定；同一连接的回执须匹配认证的 session/player。状态错误中的供应商详情由 B 屏蔽，A 的 HTTP/WS 端按已验证身份消费回执。媒体指令走 Guard，C 用回执呈现观察状态。
- 商业 QQ 音乐/网易云曲库仍待授权。正式 A+B+C、真实高德地图/天气和 Step 2 集中验收仍待完成。
