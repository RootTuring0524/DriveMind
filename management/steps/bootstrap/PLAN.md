# Bootstrap 实际计划

代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](VALIDATION.md)。

| 任务 | 实际交付 | 对应检查 |
| --- | --- | --- |
| BOOT-01 | 项目、架构、契约、事件、安全及验收规范 | 核对文档与实际 API，赛事接口待确认 |
| BOOT-02 | 工具链基准、哈希锁、`.env.example`、忽略规则 | 全新归档执行 `sh scripts/setup.sh` |
| BOOT-03 | 14 个公共模型、五个模块协议、Schema、OpenAPI 与 TS | `python -m scripts.contracts.validate_contracts` |
| BOOT-04 | FastAPI 生命周期、五个 HTTP 路由及 WebSocket | 启动实测、API 集成测试 |
| BOOT-05 | Mock、OpenAI 兼容适配器、配置、超时和重试 | 模拟 HTTP 测试、Mock 探测 |
| BOOT-06 | 内存状态源、测试重置、版本和快照 | 并发版本与 WebSocket 测试 |
| BOOT-07 | 三种注册工具、DriveGuard、事务内验证和审计 | 类型、范围、权限、运动状态、工具异常测试 |
| BOOT-08 | 文本指令到安全执行与反馈的最小闭环 | 26°C 成功、100°C 拒绝、未知工具和失败用例 |
| BOOT-09 | Vue / TypeScript / Pinia 座舱与实时状态 | `npm --prefix frontend run build` 和双标签页测试 |
| BOOT-10 | 有界结构化追踪及可用的 token 数 | 执行链、脱敏与模型统计断言 |
| BOOT-11 | 阶段门控、成员职责、模板和审核流程 | 检查阶段为 pending_review，Step 1 未授权 |
| BOOT-12 | Pytest、Playwright 和 GitHub Actions | 本地运行实际套件，GitHub 托管运行待确认 |
| BOOT-13 | Linux / PowerShell 脚本和诊断 | Linux 安装、启停与 probe 通过，Windows 待实机验证 |

正式状态为待负责人验收。
