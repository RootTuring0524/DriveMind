# 开发部署

按照 [README](../README.md) 在本机通过锁文件安装依赖，分别运行 FastAPI 与 Vite。默认 Mock 不需要网络模型密钥。Vite 开发服务代理 `/api` 和 `/ws`，构建产物在 `frontend/dist/`。

当前配置面向回环地址。开发代理承担本机联调，生产托管与共享部署另行设计。Docker Compose 骨架不参与 Bootstrap 部署。
