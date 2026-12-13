# DriveMind V4.0 交付说明

- 正式候选分支：`candidate/v4-f4-final`
- 候选 SHA：`7e8d02fa184b742eb742293195c90ceafcf1fe61`
- 综合 CI：GitHub Actions run `49118331419`（pytest、契约检查、前端构建、Chromium E2E、归档检查均 success）
- 交付日期：2026-12-13

## 包内容

- 完整 FastAPI 后端源码与统一 Runtime/Executor/Registry/ScenarioHub。
- Vue 3 前端源码与预构建 `frontend/dist`。
- 公共契约、生成类型、冻结评测数据、评测适配层。
- Windows 一键启动/停止脚本、评委快速指南、评测启动示例。
- 本包根目录 `.env` 仅存在于评委专用预配置 ZIP；安全源码 ZIP 不含任何真实密钥。

## 已实测的真实服务（产品 live）

| 服务 | 实测结果 |
| --- | --- |
| DeepSeek `deepseek-flash` | HTTP 200，真实 usage 返回（prompt/completion/total tokens），产品慢路径实际调用 |
| 高德 Web API | 天气、地理编码、POI、driving 路线均返回 `status=1`；产品天气/餐饮结果 `source=real` |
| 百炼 TTS/ASR | live probe 真实请求成功（CosyVoice/ Paraformer 模型由 .env 配置） |

真实 API 证据、逐轮 usage、评测明细见包内 `reports/evaluation/final-delivery/`（脱敏，不含密钥）。

## 验证与限制

- 产品真实天气、真实餐饮 POI、真实模型对话已实际调用；无可靠位置时路线诚实拒绝，不伪造路线。
- 车辆、音乐、影片/票务、车辆手册为模拟/Mock，界面明确标注。
- 天气仅当前观测，不冒充未来预报；赛事官方阈值/题库未知时如实标注。
- 首次安装依赖需要联网；已包含预构建前端，通常不需要 Node.js。
- 正式评委预配置 ZIP 含本地真实 API 配置，仅限授权评委使用，不要公开上传或转发；比赛结束后请轮换/撤销相关密钥。
- 安全源码 ZIP（无密钥）可用于归档与普通共享。

## 启动

双击 `一键启动.bat`；停止双击 `停止.bat`；离线零外网演示双击 `离线演示.bat`。
详见 `delivery/JUDGE-GUIDE.md`。
