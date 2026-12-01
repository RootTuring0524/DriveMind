# 测试策略

Pytest 覆盖契约同步和校验、Mock、本地 HTTP 模拟兼容协议、API 生命周期、权限、参数和状态拒绝、事务并发、失败回滚及脱敏。Vue TypeScript 与 Vite 验证构建。Playwright 启动本机服务，在两个浏览器标签页验证合法请求到达后端、真实状态通过 WebSocket 同步，以及非法请求保持原状态。

运行命令和原始记录见 [验证报告](../management/steps/bootstrap/VALIDATION.md)。CI 默认 Mock，真实模型探测独立记录。空测试、占位和跳过项目不计为通过。
