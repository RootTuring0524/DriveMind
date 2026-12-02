# Step 2 R1 · S2-A0 专项验收报告

2026-12-02，成员 A 提交 0.3.0 公共契约候选，等待负责人专项验收。远端 `main`、`integration/step-02` 和开发分支起点均核对为 `4304ac502fe10e33d2e8863847ce85043333de88`。该集成提交的 Bootstrap CI 已成功。正式状态仍为 `step_02`、revision 1、active、contract_gate pending，其他 Step 2 工作等待专项授权。[基线 CI 运行 46846149759](https://github.com/RootTuring0524/DriveMind/actions/runs/46846149759)

## 交付与消费

| 交付 | 文件 |
| --- | --- |
| Pydantic 权威模型与 Protocol | [contracts/v2](../../../contracts/v2) |
| 开放十域目录、计划边界和结果 | [工具目录](../../../contracts/generated/v2/tool_catalog.json)、[tools.py](../../../contracts/v2/tools.py)、[results.py](../../../contracts/v2/results.py) |
| 上下文、用量、事件、三种模式与评测 | [context.py](../../../contracts/v2/context.py)、[usage.py](../../../contracts/v2/usage.py)、[events.py](../../../contracts/v2/events.py)、[core.py](../../../contracts/v2/core.py)、[schemas.py](../../../contracts/v2/schemas.py) |
| 同步生成物 | [JSON Schema](../../../contracts/generated/v2/contracts.schema.json)、[候选 OpenAPI](../../../contracts/generated/v2/openapi.json)、[TypeScript](../../../frontend/src/types/generated/contracts-v2.ts) |
| 兼容矩阵及 B/C 交接 | [CONTRACT_DRAFT.md](CONTRACT_DRAFT.md)，含权限/联网规则、结果和 UI/语音/评测的消费方式 |
| 合成样例及正反例测试 | [候选 fixtures](../../../contracts/fixtures/v2/README.md)、[test_candidate_v2.py](../../../tests/contracts/test_candidate_v2.py) |

现行 v1 的 Pydantic、生成文件、业务源码、依赖锁、评测数据和回归断言均通过基线差异检查。测试验证实际健康接口仍为 0.2.0，实际注册工具为八项，候选 HTTP 路径未装配。Step 1 冻结 Tag 目标仍为 `4c982566c169f88a4a7a6e0442345649dcd84532`。

## 复验和原始证据

实测实现提交 `6c02024e0b6e123977bcfc275e97ec4077571298`，Linux x86_64，Python 3.12.14，Node.js 24.22.3，系统 Chromium 156.0.8078.79。后续交付提交仅归档文档和证据。[环境与基线](../../../reports/tests/A/step02/a0/environment.log)

| 检查 | 结果 |
| --- | --- |
| `sh scripts/setup.sh` | 锁定安装完成，退出 0 |
| 候选契约专项 | 103 项通过 |
| Step 1 原有 Pytest 单独运行 | 189 项通过 |
| 全量 Pytest | 292 项通过 |
| 契约生成一致性 | v1/v2 JSON Schema、OpenAPI、TypeScript 校验通过 |
| 前端类型检查、生产构建 | 两项退出 0 |
| 原有 Playwright 与真实 Chromium | 6 项通过 |
| Step 1 固定数据集内部 Mock 评测 | 25/25 通过，`working_tree_dirty=false` |
| `git diff --check`、冻结路径差异、评测前后工作区 | 均退出 0；评测前后工作树为空 |

[真实命令、退出码和原始输出](../../../reports/tests/A/step02/a0/README.md) · [评测原始 JSON](../../../reports/tests/A/step02/a0/step01-mock.json) · [开发分支的 GitHub CI 检查](https://github.com/RootTuring0524/DriveMind/actions?query=branch%3Afeature%2Fstep02-a-contracts)

保留了开发中两轮候选测试的原始失败。第一轮发现引用测试把合法的空 schema 当成缺失，以及测试客户端未走现有本机 Host 入口。第二轮因测试引用了错误的配置模块而无法收集。修复这两项测试后专项通过。另一次手动探针发现 Pydantic 的布尔字面量可能接受数字，现已补充严格布尔校验和回归。原有 Starlette/TestClient 弃用提示仍可见。

## 待负责人核对

- 0.3.0 为候选。跨字段、时间、依赖及服务端信任由 Pydantic 和后续运行装配统一验证，生成的客户端类型主要验证结构。
- Step 2 的 Runtime、真实模型采集、车辆与业务服务装配、语音及赛事评测入口仍待后续授权和实测。音乐授权待决，T/T0/T2 尚无确认值。候选 fixtures 与 25 条既有 Mock 回归证明各自的契约或旧行为。
- Bootstrap 的真实商业模型和 Windows 实机遗留仍待后续证据。

## 负责人首轮审查收尾 · 2026-12-02

本轮在原 PR #13 完成。审查前提交为 `9b6997460286c8b40c5fa5a1bbe6f16244996e40`，本轮验证的实现提交为 `21d3469558e58ed3f575ec99feaa3f1d7a411761`。后续提交归档本轮日志与报告。

| 契约缺口 | 收尾与交接 |
| --- | --- |
| 高德出行 | 以地址/POI 文本或稳定地点 ID 表达目的地，使用同一会话的授权定位或手动起点。消歧保留候选并跳过依赖步骤，模型工具不接受坐标。路线支持轨迹、分段、总距离/预计耗时、可选交通观测及多路线。缺失轨迹显式为空，样例只用固定合成来源 |
| 权威车况 | 空调、座舱除湿和风挡除雾进入同一完整快照。工具、历史和 WS 共享状态，按 stream ID + version 同步。隔离初态只接受状态值，服务端分配版本与时钟。相对温度仍须由 DriveGuard 在同锁复检 |
| 音乐 | 选择、播放、暂停、上一首、下一首、当前曲目、合成/有授权本地资产句柄与实际播放器回执。待执行命令和播放器确认状态分开；校验 session、player、曲目、命令及递增序列。商业曲库仍待授权 |
| 用量 | 供应商报告 0 原样保留，未报告为 null，真实尝试数按物理调用计。评测核对输入、输出、尝试数和完整性。Fast Path 零调用通过空账本和无模型 trace 证明 |

同步了 29 项候选工具目录、JSON Schema、OpenAPI、TypeScript、合成正反例、v1/v2 兼容矩阵和 A/B/C 交接。旧 v1 契约及产物、后端与业务、正式任务状态、Step 1 数据集和原有集成测试通过基线差异检查。[交接细则](CONTRACT_DRAFT.md)

本地复验中，全量 Pytest 349 项，含原有 Step 1 189 项及候选 160 项。契约专项共 207 项，其中 47 项来自冻结 v1。锁定安装、生成一致性、前端类型检查和生产构建均通过。原有 Chromium 6/6、Step 1 Mock 评测 25/25，后者在干净实现提交运行并记录 `working_tree_dirty=false`。保存了初次迁移运行的失败原始日志（23 项依赖旧候选 fixture 的测试失败），同步 v2 输入及输出样例后通过，新增反例守住原有安全断言。Starlette 的既有 TestClient 弃用提示仍可见。[本轮原始证据](../../../reports/tests/A/step02/a0/review/README.md) · [评测原始 JSON](../../../reports/tests/A/step02/a0/review/step01-mock.json) · [PR #13 检查](https://github.com/RootTuring0524/DriveMind/pull/13/checks)

0.3.0 继续等待负责人专项验收。候选 API/WS、地图与实际音频、真实模型、Windows 和商业曲库均留待授权后的实现或实测。
