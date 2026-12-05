# DriveMind V3.0 · S3 启动交接

S2已由负责人验收，PR #21已合并，候选e1e79b45d5cad3b73e1dd433a9ce1b6391fecea7；合并源码SHA 9ad1fbc6bd678a90512c26ef4d3d4dbc28966b9e，集成CI 47525081813通过。原main仍为c16eaa6d942e1636d961fa1297e904010977d60f。S3已授权；三分支从包含本授权的同一提交创建。

## 实际验收

| 命令 | 云端结果 |
| --- | --- |
| `sh scripts/start-v3.sh`，随后请求 `/api/v3/health`、`/`、`POST /api/v3/turn` | Linux 单端口启动通过，健康接口和 Vue 静态页面返回成功。HTTP 快路径设为 24°C，模型请求和 Token 均为零。 |
| `.venv/bin/python -m pytest -q` | 221 项通过，其中 V3 32 项。Starlette TestClient 有一条弃用警告。 |
| `.venv/bin/python scripts/generate-v3-contract.py --check`、`npm --prefix frontend run build` | FastAPI OpenAPI 与生成类型一致，Vue 类型检查及 Vite 构建通过。 |
| `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium npm --prefix frontend run test:e2e` | 1 项浏览器端到端通过，实际请求 API 执行 24→26°C，保留 UI 快照时仍使用零模型尝试的快路径，上海模拟雨天更新除湿并支持序号选中结果。 |
| `.venv/bin/python -m drivemind.evaluate --mode dev --ledger <path>` | 正常批返回 0，跨域按天气→音乐真实调用两个本地处理器，相对温度从 24°C 变为 26°C，北京模拟晴天跳过除湿并执行音乐。故障批返回 1，分别记录工具故障、模型超时和模型错误。注入天气故障时，依赖除湿因条件未知跳过，独立音量设为 40。 |

DeepSeek 及高德的协议测试使用本地 HTTP 替身。Token 测试覆盖供应商 usage 原样记录、缓存命中不扣减、缺失 usage 为 null、快路径确实为零和注入故障不计外部调用。替身数值用于校验账本逻辑。复现输入见 README 及测试。

## 公共接口专项修复

- 增加结构化地点、餐饮、路线、座位和通用条目。Pydantic、OpenAPI 及生成的 TypeScript 合同保持一致。
- API 与 CLI 共享装配层，DSH 在自身目录内的扩展入口注册其余七域。测试使用本地餐饮 fixture 验证扩展、顺序、属性、引用和业务工具交接。
- CLI 支持显式 UI 快照和会话内 `view=latest` 重放。运行时对纯界面引用本地解析，将已核验业务目标传给相应工具，并拒绝失效或无法唯一确定的指代。

## 未验证和下一阶段边界

- 根据负责人选择，真实服务验收留到已安全配置的本地环境。云端无 DeepSeek、高德、百炼的相应绑定和出站授权，本轮真实探测请求 0 次，已知探测费用 0 元。后验先确认模型 ID、单次费用、可核对账单和剩余 20 元探测上限。
- Windows PowerShell 一键启动已编写，Windows 实机尚未运行。Linux 云端验证了等效的安装、构建、后台服务、健康端点和页面。
- 已实现三个基础域及十域注册范围。其余七域、真实地图与百炼音频接入、正式 3→10 域对照、M1–M6/A1–A5 的完整量化和正式题目阈值均待后续。开发 fixture 不作为赛事官方数据。
- 当前 UI 可播报并上报卡片或业务条目 ID、版本及选中项。已用替身验证属性选择、重排和基础指代。Windows 中文语音、真实业务接入后的完整指代及 A5 量化仍待验证。旧业务源码保留作为回归与溯源材料。
- 目录、共同接口和 Codex／DSH／ZCode 的测试及交接边界见 [ARCHITECTURE.md](ARCHITECTURE.md)，移植文件及人工审核状态见 [versions.md](versions.md)。现已获负责人验收及并行开发授权，具体工作范围见S3_TASKS.md。

S3工作中使用各自handover/core.md、handover/backend.md、handover/frontend.md，报告真实结果，不重复编辑此共享文件。
