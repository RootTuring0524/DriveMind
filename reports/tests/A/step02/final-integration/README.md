# Step 2 R2 · A4 集中装配原始证据

集成起点 `4614f440dfb41bbfaaf526dc67be2023bbb9dd4f`。CI 47022992193 为 success。正式代码使用干净工作区的 `6eb3006196b8fdc0a65c3e34280cbe87655feece` 验证。结果归档在另一个提交。命令、SHA、Git 状态和退出码包含在最终日志中。[集成基线 CI](https://github.com/RootTuring0524/DriveMind/actions/runs/47022992193) · [运行环境](environment.txt)

| 检查 | 实测 | 原始证据 |
| --- | --- | --- |
| 全量 Pytest | 581 通过，含 12 项新增正式装配断言 | [标准输出](pytest.txt) |
| A4 及原 A+B 接口 | 35 通过，覆盖身份与会话、语音、地图、车辆、音乐和评测 | [专项](special.txt) |
| 编解码 | FFmpeg/FFprobe 实际 WAV、WebM、Ogg 3 项全部通过，无跳过 | [逐项输出](codecs.txt) |
| 前端 Chromium | 16 通过，含 15 项旧回归及正式 host 双标签页、真实服务端换流和两种分辨率 | [标准输出](playwright.txt) |
| 依赖、前端构建、契约 | 锁定安装、类型检查、生产构建、冻结公共契约一致性、保护文件比较通过 | [安装](setup-final.txt) · [构建](build.txt) · [契约](contracts.txt) · [保护路径和凭据模式扫描](scope.txt) |
| Linux 统一入口 | 三种模式用测试配置进行无外部请求预检。缺 live Key 时退出 2；正式 CLI 实际启动，匿名 403、登录后 200、可访问生产构建，SIGTERM 后完成关闭 | [命令及进程输出](host-config.txt) |
| Step 1 | 内部 Mock 25/25，原始报告的 `working_tree_dirty=false` | [命令](step01.txt) · [原始 JSON](step01-mock.json) |
| Step 2 | dev 复跑 7/16，退出 1，原 9 项失败不变。contest 缺真实配置，结果为 NOT_RUN，退出 2 | [dev 命令](base3-dev.txt) · [dev 原始 JSONL](base3-dev-rerun.jsonl) · [contest 探测](base3-contest-no-key.txt) · [contest 原始 JSONL](base3-contest-not-run.jsonl) |

迭代阶段首先执行 `.venv/bin/python -m pytest -q tests/e2e/test_step02_final.py`。首轮测试请求漏带冻结必填字段 `input_source`，该批 5 项失败；第二轮 1 项地点反例仍错误使用 `pin` 而非冻结的 `map_pin`。修正客户端测试数据后，实际 Runtime/Guard/Simulator 和供应商响应替身的断言通过。原测试集与冻结模型未修改。[首轮](iterations/formal-first.txt.gz) · [第二轮](iterations/formal-second.txt.gz) · [第三轮](iterations/formal-third.txt.gz) · [增加路线后的定向结果](iterations/formal-fourth.txt.gz)

真实 LLM 和实际用量、真实高德底图和业务、Windows 麦克风以及云 ASR/TTS 标记 **NOT_RUN**。本轮只用本机或供应商响应替身校验请求、权限和失败边界。[负责人集中验收手册](../../../../../management/steps/step_02/C_ACCEPTANCE_RUNBOOK.md)
