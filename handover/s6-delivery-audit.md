# DriveMind V3.0 · S6 源码交付与部署审查

> 本页归档此前 S6 双模式版本。最终整改使用单实例启动与新的[源码允许清单](final-source-allowlist.txt)，参赛 ZIP 的本地配置规则见[最终交接](final-core.md)。

| 对象 | 已核实版本 |
| --- | --- |
| S6 共同任务基线 | `219edee473aef36dd72ab7d72698baaad8636c09` |
| 冻结产品 | `9521a69d13a84f2edefe00e50ed43b4b27d6b7b7` |
| 冻结交付证据 | `02e644f2591c3bb2d199efe055fa2877a3fd3c6e` |
| 冻结交付 CI | [47606570291](https://github.com/RootTuring0524/DriveMind/actions/runs/47606570291)，相同证据 SHA 成功。 |

产品冻结到证据冻结期间，`drivemind/`、`frontend/`、启动脚本、锁、配置模板、测试和评测用例均无差异；`evaluation_adapter/` 只更新评测 README 与事后聚合器 `s5_report.py`。本 PR 只修改交付文档。最终版由负责人批准交付树，ZCode 用已批准 SHA 重新生成 ZIP 并完成 Windows 干净解压验收。

## 1. 精确打包清单（ZCode）

从 Git 的已批准提交执行以下 Git Bash/Linux 命令，先给 `approved_sha` 赋负责人确认的完整 SHA。产物应写在工作树之外。路径列表是**允许清单**，无需再从工作区补拷文件。

```sh
git archive --format=zip --prefix=DriveMind-V3/ --output=../DriveMind-V3-source-candidate.zip "$approved_sha" -- \
  .env.example .gitignore .editorconfig .node-version .python-version \
  README.md REQUIREMENTS.md ARCHITECTURE.md HANDOVER.md versions.md \
  pyproject.toml requirements.txt requirements.lock.txt \
  drivemind evaluation_adapter frontend tests third_party \
  backend benchmark configs contracts mock_data \
  scripts/setup.sh scripts/setup.ps1 scripts/start-v3.sh scripts/start-v3.ps1 \
  scripts/start-v3-dual.sh scripts/start-v3-dual.ps1 scripts/start-v3-dual.py \
  scripts/generate-v3-contract.py scripts/contracts scripts/evaluate.py \
  handover reports/evaluation/s5 reports/evaluation/s4-backend
```

| 保留 | 理由 |
| --- | --- |
| `drivemind/`、`frontend/`、V3 单实例和双实例启动脚本、安装及契约生成脚本 | V3 运行入口、Vue 生产构建及契约核验。前端现有类型检查覆盖 `src/**/*.ts`、`src/**/*.vue` 和浏览器测试，因此保留整个已跟踪前端。双模式新增的三个启动文件均须保留。 |
| `requirements.txt`、哈希锁、`pyproject.toml`、Node/Python 版本、前端 npm manifest/lock、空密钥模板 | 支持干净安装及跨平台版本选择。模块源码包含自造 Mock 业务数据。 |
| `evaluation_adapter/`、`tests/` | 评测 Python/CLI、数据散列及冻结用例、完整 Python 回归。 |
| `backend/`、`benchmark/`、`configs/`、`contracts/`、`mock_data/`、`scripts/contracts/`、`scripts/evaluate.py` | V3 HTTP 通过 `drivemind.api:create_app` 启动，旧模块不在该运行入口。保留这些目录供包内完整测试复现。例如 `tests/contracts/test_compatibility.py` 导入旧契约生成器，`tests/e2e/test_step01_benchmark.py` 导入旧评测脚本及基准数据。 |
| `third_party/`、学术交付文档、`handover/`、`reports/evaluation/s5/`、`reports/evaluation/s4-backend/` | 上游许可、来源、Windows 证据、S4 脱敏探测和 S5 冻结案例、账本、失败、指标。 |

**排除**　整个 `.git/`、`.github/`、旧 `management/`、旧 `docs/`、管理脚本及清单之外的旧启动和 Docker 文件；其他历史 `reports/`；`.env` 与其本地变体（仅保留 `.env.example`）、凭据/私钥/个人证书、`.drivemind/` 与私人账本、未归档的截图或日志。排除 `.venv/`、`node_modules/`、`dist/`、`__pycache__/`、测试结果及缓存、大型依赖、模型权重、FFmpeg/Chromium 二进制、ZIP/PDF/MP4 及其他打包材料。允许清单基于提交对象，避免将本地生成物拷入。

打包后执行 ZIP 完整性检查。核对顶层 `DriveMind-V3/`、绝对路径/路径穿越、Windows 大小写冲突、链接条目、大小及 SHA256，复查凭据和私人日志。最终文件须不超过 200 MB。用一个全新的 Windows 目录解压，先显式运行 `dev/all10`，再用双模式命令验收两端健康、切换和会话隔离。正式文件名及提交由负责人确认。

## 2. 部署与闭包审查

- Linux 使用 `sh scripts/start-v3.sh`，Windows 使用 `.\scripts\start-v3.ps1`。两者复用同一应用工厂，绑定 `127.0.0.1:8773`；最终 README 给出两平台的 `dev/all10`、换端口和 `contest` 切换方式。S4 Windows 实机已验证，S6 最终包需 ZCode 重新解压验收。
- Python 3.12.14、Node 24.22.3 的 Linux 隔离目录实际按锁安装。Python `pip check` 无缺失，uvicorn 的标准依赖提供 WebSocket；npm 锁写入 Vue、Pinia、Vite 和开发工具。安装时看到 esbuild 安装脚本配置提示，构建与启动成功，未变更包策略。依赖首装走包仓库，dev 演示过程可仅用回环及本地数据。
- 模板中五个凭据值全部为空。真实配置在使用者本地，进程环境优先。可信 CA 文件只本地配置，TLS 校验不绕过。产品默认 live/all10，评测说明明确写出 dev 与 contest，避免无意触发真实服务。
- [来源记录](../versions.md) 的六个语言模块与固定上游提交逐文件比较，差异仅为版权/SPDX/上游标头与包内相对导入。上游根 LICENSE 与随包文本字节一致，根目录有 LICENSE、无 NOTICE 条目。Apache-2.0 适用范围为该移植来源。安装物保留各依赖发行件的自身许可证。抽核 Python FastAPI、Starlette、Pydantic、HTTPX、Uvicorn、websockets、multipart/dotenv、PyYAML、pytest 有许可文件；npm 元数据 Vue/Pinia/Vite/openapi-typescript 为 MIT，TypeScript 和 Playwright 为 Apache-2.0。无 vendored 第三方发行件。没有证据支持将整个仓库重新授权或声称逐文件人工审阅。 [固定上游树](https://github.com/SuperdeMan/cockpit-agent/tree/25836a4f3a19526b8dc913dedf4866cbd505079b)
- 按清单的基线 ZIP 有 626 个文件、解压文件合计 7,796,671 字节、压缩 1,875,465 字节。Git blob 归档中的路径、CRC、大小写去重和文件类型检查通过，无链接条目。文本筛查命中仅为测试替身、配置读取或 URL 格式片段。检查覆盖私钥头、典型 API/PAT/Bearer、凭据赋值、证据中的邮箱/用户目录模式。已归档的账本保留为脱敏证据，工作区私人账本与密钥从未进入候选包。三张归档 PNG 经 OCR 筛查，未命中可见 ASCII 凭据、邮箱或个人目录模式。此筛查不能替代最终交付前的人工复核。

## 3. 实际零付费验证

以下操作在按清单从共同基线导出并解压的新 Linux 目录完成，无 `.git`、无本地 `.env`，安装完成后显式 dev。

| 验证 | 结果 |
| --- | --- |
| 哈希锁 pip、npm ci、`pip check` | 安装完成，依赖一致。 |
| `scripts/start-v3.sh` 与回环 HTTP | 页面、健康状态 dev/all10、24→26→24°C（撤销）、雨天除湿、实际可见项指代通过。 |
| `python -m pytest -q` | 583 通过，1 条既有 Starlette TestClient 弃用警告。 |
| `scripts/generate-v3-contract.py --check`、前端构建、Chromium E2E | 检查与构建通过，22 项 E2E 通过。 |
| `drivemind.evaluate` 正常与故障批 | 正常退出 0，两条快路径确实零模型调用与零 input token；故障退出 1。工具故障已标记注入，天气条件未知而独立音量为 35，模型两种故障已标记注入且零外部请求、input token 为 null。 |
| `evaluation_adapter --suite list`、`--suite a2 --mode contest --dry-run` | 数据清单可读，dry-run 明确为零网络调用。未执行付费路径。 |

`usage.llm_calls` 为真实外部尝试数。评测支持有序调用、原始脱敏 messages/usage、缓存与未知值保留，以及隔离故障。批量受控入口才具备评测预算守卫，普通网页/JSONL/Python contest 慢路径可能收费。S6 真实模型/地图/云语音调用为 0 次、费用 0 元。已接受的 a2-13、sem-04/06 保留原始证据；官方题库、阈值、联网许可和准确截止时间待确认。 [冻结复测证据](s5-final-retest.md)

本次输出为文档候选和本地 Linux 审查证据。最终 ZIP 的正式哈希、Windows 干净解压、录屏及赛事提交由原授权分工完成。
