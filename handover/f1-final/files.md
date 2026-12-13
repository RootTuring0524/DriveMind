# 专项整改文件清单

| 文件 | 原因 |
|---|---|
| `drivemind/api.py`、`drivemind/scenario_api.py` | 产品会话、快照、显式授权决策入口；分离模拟注入；现有语音路由发布健康状态。 |
| `drivemind/contracts.py`、`drivemind/contracts_v4.py` | 权威车辆控制、来源、能源、行程、任务检查点和游标契约。 |
| `drivemind/core/confirmations.py` | 保存待确认动作、确定目标及最终值、筛选有效确认。 |
| `drivemind/core/executor.py` | 等待并保留原依赖条件，确认后续跑、保留独立查询结果。 |
| `drivemind/core/language.py` | 核验本轮行动意图、否定、转述、目标座位、天气条件和前置成功。 |
| `drivemind/core/runtime.py` | 确定性直接授权、决策事务、操作回执、幂等、对话记忆及语音状态。 |
| `drivemind/core/scenarios.py` | 权威快照和游标、内部 live 观测、任务状态迁移、JSONL 审计及行程发布。 |
| `drivemind/core/state.py` | 会话级共享快照元数据与锁，逐控制字段提交约束。 |
| `drivemind/core/policy.py`、`drivemind/core/recovery.py`、`drivemind/core/memory.py` | 新座舱状态接入原权限、撤销和提交后记忆机制。 |
| `drivemind/core/ledger.py` | 持久化记录保留残缺尾行并分隔后续记录。 |
| `drivemind/services/common.py`、`drivemind/services/energy.py`、`drivemind/services/parking.py` | 在源适配边界记录未知字段，不将通用 POI cost 当作能源或停车费率。 |
| `evaluation_adapter/adapter.py` | Python 评测适配保留可选确认字段，原使用量口径沿用。 |
| `frontend/src/v3/Cockpit.vue`、`frontend/src/v3/services/api.ts` | 启动读取权威状态、标签页刷新恢复、去除迟到结果、明确的用户确认操作。 |
| `frontend/src/v3/contracts.ts`、`scripts/generate-v3-contract.py` | Pydantic 生成 TypeScript，同时导出检查点定义。 |
| `tests/v3/test_f1_final.py`、`frontend/tests/v3/f1-cockpit.spec.ts` | 新确认、状态、来源、恢复和兼容行为的离线及浏览器回归。 |
| `handover/f1-final/{README.md,api.md,files.md,checks.md,logs/,receipts/}` | 专项审查依据、契约交接与脱敏原始验证证据。 |

文件所有权延续 F1 基线。核心负责共享契约、调度、访问控制和安全执行。DSH 接续领域适配和能源路线算法。ZCode 使用生成类型接续界面和语音交互。上述三个服务文件及两个前端文件只改动接入本轮公共契约所需的路径。既有冻结数据、旧评测报告与首次审查证据保留。
