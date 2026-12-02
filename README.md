# DriveMind

基于动态上下文感知与可信执行的智能座舱 Agent。Bootstrap 提供本机车辆仿真，支持查询状态、调节主驾驶温度和播放或暂停媒体。默认使用确定性 Mock 模型。

## 快速启动

需要 Python 3.12 和 Node.js 24。先在仓库根目录安装，再打开两个终端启动前后端。

| 操作 | Linux | Windows PowerShell |
| --- | --- | --- |
| 安装 | `sh scripts/setup.sh` | `.\scripts\setup.ps1` |
| 启动后端 | `sh scripts/start.sh backend` | `.\scripts\start.ps1 backend` |
| 启动前端 | `sh scripts/start.sh frontend` | `.\scripts\start.ps1 frontend` |
| 环境和模型诊断 | `.venv/bin/python -m scripts.doctor --check-model` | `.\.venv\Scripts\python.exe -m scripts.doctor --check-model` |
| 后端测试 | `.venv/bin/python -m pytest -q` | `.\.venv\Scripts\python.exe -m pytest -q` |

在本机打开 **http://127.0.0.1:5173** 并发送“将主驾驶空调调到26度”。后端监听 **http://127.0.0.1:8765**。浏览器测试需在 `frontend` 运行 `npx playwright install chromium`，随后在仓库根目录运行 `npm --prefix frontend run test:e2e`。已安装 Chromium 时可通过 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定路径。运行 `npm --prefix frontend run build` 验证类型并生成构建产物。

当前 A 分支可用同一聊天入口执行“将主驾驶空调调到26度，并播放媒体”。它按顺序提交各工具，首个失败后跳过后续步骤，已成功的模拟状态保留。A+B 装配下八项 R1 工具经 DriveGuard 执行。在同一会话设置主驾驶空调 25°C 后，可输入“再低两度”。服务端按当前状态计算并绑定版本，B3 在事务锁内复检。新版座舱和评测等待 C 联调。

默认 Mock 模式无需密钥。配置真实模型时，复制 `.env.example` 为本地 `.env`，参照 [模型配置](docs/MODEL_PROVIDER_SPEC.md)。

[工程规范](docs/MASTER_SPEC.md) · [阶段入口](management/CURRENT_STEP.yaml) · [验证报告](management/steps/bootstrap/VALIDATION.md)
