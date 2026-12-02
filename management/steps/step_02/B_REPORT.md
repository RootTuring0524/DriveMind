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
| A+B 临时组合 | 在 A 的 PR #14 提交 `f41fc5226b1c2c5a38094c7de9ffb2ef4a0f36b6` 上用测试端口组装真实 A Runtime 和 B 服务，验证 HTTP 绝对/相对温度 25→23°C、v1/v2 共用状态、天气和路线 fixture、除雾和有序历史。未改 A/C 文件或共享分支。 [当时的探针](https://github.com/RootTuring0524/DriveMind/blob/f7b4a2dc92b1ce920fa8c809a1f4a9c883f8f545/reports/tests/B/step02/ab-smoke.py) · [结果](../../../reports/tests/B/step02/ab-smoke.log) |
| 高德真实网络 | 未配置 `AMAP_WEB_SERVICE_KEY`。无密钥的公共区划连通性探测收到云代理 CONNECT 403，受限出站未允许 `restapi.amap.com`。真实认证业务调用未运行。模拟 HTTP 与 fixture 不计作实网。 [联网探测](../../../reports/tests/B/step02/amap-live-probe.log) |

## A/C 装配交接

- A 使用 `Step2Registry.list(profile)` 和为服务端会话绑定的 `DriveGuardV2.execute(call, profile)`。向 Guard 提供该会话已获授权的位置；沙盒创建独立 Simulator、注册与媒体服务，再绑定服务端签发的 `EvaluationSandbox`。沿用架构中的单一权威 Simulator，车况读取用 `snapshot/history/subscribe_v2`，游标过期或流切换后读当前全量快照。
- live 以批准的 `AMapTransport`、服务端 Key 和 `ServiceGrant(provider="amap", https_hosts=("restapi.amap.com",))` 构造 `TravelServices`/registry。实测需要允许固定公网地址连接并校验 TLS 的已授权出口。供方缺失或失败时保留原错误，禁止隐式转成 fixture。地理参考缓存仅保留短期的会话和配置作用域。
- A/C 将 `MusicService.bind_player`、`unbind_player`、`asset` 和 `record_receipt` 接入可信会话及实际播放器连接，连接断开释放绑定；同一连接的回执须匹配认证的 session/player。状态错误中的供应商详情由 B 屏蔽，A 的 HTTP/WS 端按已验证身份消费回执。媒体指令走 Guard，C 用回执呈现观察状态。
- 商业 QQ 音乐/网易云曲库仍待授权。正式 A+B+C、真实高德地图/天气和 Step 2 集中验收仍待完成。

## A 合并后基线同步

PR #14 合并提交 `91b63e1af68d036b50d5c83ed914f00951a4a05f` 已核对。原 B 提交 `946f3e683375fef640322df9428c99ba78aa60b7` 和集成基线一并保留在无冲突合并提交 `cf7da52f79b7ffcecd376b1a54f03c4e4b94eda3`。冻结契约 0.3.0、生成物及生成脚本字节一致，A/B 的业务代码和已有测试分别与各自父提交一致。 [A 集成 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/46878770167) · [合并核对记录](../../../reports/tests/B/step02/baseline-sync/merge-checks.txt) · [PR #15](https://github.com/RootTuring0524/DriveMind/pull/15)

| 检查 | 同步后实测 |
| --- | --- |
| 全量 Pytest | 521 项通过，1 条既有 Starlette 测试客户端弃用警告。 [日志](../../../reports/tests/B/step02/baseline-sync/pytest.log) |
| 契约和构建 | v1/v2 契约一致性、TypeScript 类型检查和生产构建通过。 [契约](../../../reports/tests/B/step02/baseline-sync/contracts.log) · [构建](../../../reports/tests/B/step02/baseline-sync/frontend.log) |
| 原有 Chromium 回归 | 6 项通过，其中 4 项实跑 v1 应用、2 项 fixture。 [日志](../../../reports/tests/B/step02/baseline-sync/browser.log) |
| Step 1 Mock 固定评测 | 25/25，受测应用提交 `cf7da52`，运行时工作区干净。 [命令日志](../../../reports/tests/B/step02/baseline-sync/step01-evaluation.log) · [逐案结果](../../../reports/tests/B/step02/baseline-sync/step01-mock.json) |
| B 独立音频回执 | 实际 Chromium 音频从加载、开始到暂停、恢复、自然结束、上下曲，B 媒体 revision 推进至 7。 [日志](../../../reports/tests/B/step02/baseline-sync/music-chromium.log) |
| 最新 A+B | 组合探针执行 6 组，正常路径与拒绝断言通过，另复现下列两个 A 接口问题。 [探针](../../../reports/tests/B/step02/ab-smoke.py) · [日志](../../../reports/tests/B/step02/baseline-sync/ab-smoke.log) |

A+B 探针在授权保持开启时，使用真实 A HTTP/WS 和 Runtime、B Guard、Simulator、Registry、TravelServices、MusicService。显式设置回环 peer 和回环 HTTP Host/WS URL。另验证非回环 peer、伪造转发地址及跨会话拒绝，并用测试授权端口检查 A 传入的 `AccessScope` 及只读主体权限。正式 A/C 产品装配留待集中验收。

- 记录并核对 15 次 v2 车辆写入的 `stream_id/version` 和真实历史 `before/after`。覆盖全部十项当前可写 D01 工具、绝对温度、相对温度及温度和除雾历史恢复。读不到权威快照则不提交。两会话竞争同一版本只有一次成功，错误流、越权和行驶中写入均拒绝；模拟提交后通知失败返回 `write_outcome_unknown`，不重试并跳过后一步。v1/v2 双向共享车辆状态。
- 以 A 实际模型调用账本校验工具目录和计划联合类型。base3 暴露 17 个业务工具，扩展配置 20 个，均另有一个计划提交函数。B 固定 Mock 目录中的 `preview_song` 保持授权待定，仅限 B 的 fixture 路径，A 不向模型暴露。天气、驾车路线、POI、补能及 ETA 排序来自固定 Mock，地点引用不跨会话。
- 通过 A HTTP 取得 pending 指令和受授权合成 WAV，真实 Chromium 的加载及开始事件经 A WS 成功写回 B 并推进 revision。另实跑沙盒故障、两个独立状态流、重置轮换流 ID 和伪造沙盒拒绝，主车辆状态不受影响。

### A 接口交接

1. **过期历史游标返回 HTTP 500。** `backend/api/v2.py:162` 直接等待 `reader.history`。复现时在真实 B Simulator 上提交 `HISTORY_CAPACITY + 1` 次写入，再用当前流的版本 0 请求 `GET /api/v2/vehicle/history`。B 在 `backend/simulator/state_store.py:92` 返回 `history_cursor_expired`，A HTTP 返回 500。请 A 在装配/接口边界映射为现有 HTTP 409 及结构化错误码，并覆盖读前检查与读历史之间发生的流切换。
2. **有效音乐错误回执可能关闭 WebSocket。** `backend/api/v2.py:125–126` 比较完整原始回执与保存后的回执。复现时绑定授权播放器，选择并播放合成歌曲，在 pending 暂停指令下发送匹配身份、命令与序列的 `error` 回执。B 在 `backend/services/music.py:210` 脱敏错误文本，正确保存 error 状态并增加 revision；A 随后因完整回执不相等关闭 WS 1008，未广播媒体状态。请 A 校验回执身份及序列，并发布服务端规范化的状态，保留 B 的脱敏规则。

正式 A/C 播放器装配、真实高德、真实商业模型和 Windows 实机仍属最终验收。QQ 音乐和网易云商业曲库继续待授权。
