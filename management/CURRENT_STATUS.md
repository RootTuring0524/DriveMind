# 项目当前状态

Bootstrap 待负责人验收，Step 1 未授权。代码提交 `f4d6531f0dcd75650162ea612e84aa9c22b3e48b`。验证环境为 Debian 13 x86_64、Python 3.12.14、Node.js 24.22.3、npm 11.19.1。共 27 项 Pytest 和 1 项 Chromium Playwright 测试通过。详细命令、实际结果和证据见 [验证报告](steps/bootstrap/VALIDATION.md)。

`sh scripts/setup.sh`、`python -m pytest -ra`、`python -m scripts.contracts.validate_contracts` 和 `npm --prefix frontend run build` 在云机通过。真实模型连通性、Windows 实机与 GitHub 托管 CI 待确认。正式状态见 [任务记录](task_state.yaml)。
