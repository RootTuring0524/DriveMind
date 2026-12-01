# 技术栈

后端使用 Python 3.12、FastAPI、Pydantic、asyncio 和 HTTPX。前端使用 Vue 3、TypeScript、Vite 和 Pinia。Pytest 验证后端，Playwright 验证浏览器闭环，GitHub Actions 默认使用 Mock。

版本基准为 Python 3.12.14 和 Node.js 24.22.3。锁文件为 `requirements.lock.txt` 和 `frontend/package-lock.json`。SQLite 留待后续实现。应用读取根目录 `.env` 和环境变量。`configs/` 占位文件、Docker Compose 和尚未实现的组件均未接入当前运行流程。
