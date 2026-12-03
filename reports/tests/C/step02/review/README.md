# PR #17 · C 专项复测原始证据

代码验证提交 `fc2cd814e2c188bf7c9c14c0913d0b48aa4009f6`。复测时 Git 工作区干净。命令、SHA、Git 状态以及退出码保存在每个最终日志开头或末尾。GitHub CI 检查归档提交，分支与目标分支可从 PR 查看。

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 环境及冻结归属 | Python 3.12、Node 24、Chromium、真实 FFmpeg/FFprobe。冻结契约与保护文件零差异。凭据检查仅输出是否配有值。 | [环境](environment.txt) · [范围](scope.txt) · [锁定安装](setup-final.txt) |
| 全量 Pytest | 569 通过，含原 555 及新增 14。 | [原始日志](pytest.txt) |
| C 专项及 A+B 接口 | C 专项 25 通过，含 WAV、WebM、Ogg 实际格式/转码、协议替身、取消与回执攻击反例。A+B 受影响接口回归 23 通过。 | [C](speech.txt) · [A+B](ab-boundary.txt) |
| 无编解码器的常规 CI 模拟 | 11 通过，只有 3 项真实系统编解码检查会在工具不齐时条件跳过。实机环境 3 项通过。 | [模拟日志](no-codec.txt) |
| 契约与构建 | JSON Schema、OpenAPI、生成 TS 一致。前端类型检查及生产构建通过。 | [契约](contracts.txt) · [构建](build.txt) |
| Chromium | 15 通过，含原 10 及新增 5。音频用合成 MP3 实际解码/播放，地图使用 SDK 替身，音乐走真实 A HTTP/WS 和 B 服务。 | [原始日志](playwright.txt) |
| Step 1 Mock | 25/25，通过。原始 JSON 写入时 `working_tree_dirty=false`。 | [命令和退出码](step01.txt) · [原始 JSON](step01-mock.json) |
| Step 2 L1 dev | 7/16，退出 1。重新验证结果的失败场景和原 9 项相同。 | [命令和退出码](dev-base3.txt) · [逐轮原始数据](base3-dev-rerun.jsonl) |

## 首轮执行和修正

保留未提交工作区迭代时的终端原始输出，未用这些日志代替干净提交的最终复测。

- 初始原 10 项浏览器测试通过。Vite 曾在旧页面退出期间报告 `ECONNRESET`；这次未影响断言，本轮未据此判断后端故障。[原始日志](iterations/initial-playwright.log.gz)
- 新增 WS API 反例首轮以相对 URL 连到了 TestClient 默认主机，被回环限制在握手前拒绝。改用实际回环主机后，第二轮读到了 Simulator 与 API 的双初始帧。用带游标的订阅等待服务端 `reconnect` 快照后，验证合法收录、重放和跨会话 `1008`。[首轮](iterations/speech-first.log.gz) · [第二轮](iterations/speech-second.log.gz) · [修正首测](iterations/speech-third.log.gz)
- 地图反例最初把冻结类型所拒绝的 CRS 直接放入 TypeScript 字面量，类型检查退出 2。改为送入类型合法、坐标越界的反例，运行时拒绝整条轨迹。[原始日志](iterations/types-first.log.gz)
- Playwright WebSocket 路由关闭替身未能释放真实上游绑定，完整首轮 14/15、定向第二轮 0/1。改用浏览器原生 WebSocket Close 握手复测，通过真实 B 上游重新绑定、重选曲、播放/暂停，同时注入旧回执并验证 UI 拒绝。[完整首轮](iterations/review-playwright-first.log.gz) · [定向第二轮](iterations/music-reconnect-second.log.gz) · [原生关闭复测](iterations/music-reconnect-native.log.gz)
- WAV、WebM、Ogg 与供应商协议独立验证，常规 CI 保留无需第三方音频工具的协议测试。[实际编解码初测](iterations/codecs-first.log.gz)

原 L1 评测集和 9 个失败的原始记录未改。失败样例仍表现为确定性 Mock 缺少对应工具计划。真实模型、真实高德、云语音、Windows 和正式三方联调仍未执行。[原始 dev 证据](../../../../benchmark/raw/step02/base3-dev.jsonl) · [负责人手册](../../../../../management/steps/step_02/C_ACCEPTANCE_RUNBOOK.md)
