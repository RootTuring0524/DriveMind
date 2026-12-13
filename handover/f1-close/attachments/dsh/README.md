# DriveMind V4.0 F1 业务/车辆/能源/评测准备包（DSH）

> 阶段：F1（负责人已批准 F0，授权 F1 准备；不是 F2/F3 业务开发）
> 最终候选管理基线：`b32fcb3931aca8c7895ef780a9e629a1f3172e6c`
> 决赛集成分支：`integration/v4-final`
> 唯一 V3 产品基线：`e19aeb0bd088c17b5ded6de7d6e859c25617cbb9`
> 交付性质：**内部准备、只读审查、算法草稿、零费用离线验证**；不是官方评分。

## 0. 阶段边界（已实际遵守）

- 本目录所有内容在**独立 detached worktree** `<本机目录>\Desktop\drivemind\v4-audit` 中产生；
  未改动 `contracts.py`、产品代码、共享文件、冻结数据集、main 或已有未提交工作；
  未创建远端分支、未推送、未合并 PR。
- 本轮**没有**调用 DeepSeek、高德、百炼或任何可能产生费用的运行服务；没有余额探测、充值、
  更换供应商、浏览器云语音调用。算法只用自造数据和本地 Python 标准库。
- 所有新增内容位于 `management/final_v4/progress/DSH/`，属于 F1 本地准备产物，等待总控审查；
  F1 冻结后由总控决定正式文件落地、分支与实现顺序。
- 原始 V3 失败、冻结预期、历史报告和旧账本只读保留；没有修改 `m6-29`、`sem-04`、`sem-06`
  或任何 `FROZEN.json` 哈希。

## 1. 实际核查的环境/提交

| 项 | 实际值 |
| --- | --- |
| 当前 DSH 工作树（原有任务） | `DSH`, branch `test/v3-final-correction-retest`, HEAD `bf1e84f8d40c6532c4c97e9ebc12a8027c306754` |
| V4 远端分支实际 head | `b32fcb3931aca8c7895ef780a9e629a1f3172e6c` |
| 审查 worktree | detached HEAD 等于 V4 管理提交，无本地修改 |
| V4 分支相对 V3 产品基线 | 产品源码未重写；V4 提交是管理/证据/CI 冻结提交 |
| 原有未提交工作 | 审查前工作树 clean（只有已提交的 V3 复测证据）；未覆盖 |
| 本轮零费用测试 | **602 passed, 1 warning**（V4 源码副本，writable copy，pytest 153.11s） |
| 本算法离线测试 | **30 passed**（0.49s；自造数据/模拟车辆参数） |

V4 实际产品源代码仍与 V3 无差别（本次只读审查已逐文件核对），因此本报告的“当前实现”
指管理提交下的实际源码，不是历史开发报告的口头声明。

## 2. 交付索引

| 文件 | 内容 |
| --- | --- |
| [`audit/source_inventory.md`](audit/source_inventory.md) | 实际读取的源码/文档清单、行数、SHA256 与审查范围 |
| [`audit/issue_register.md`](audit/issue_register.md) | 合并问题清单（P0/P1/P2、证据、未来 owner、非缺陷项） |
| [`audit/ten_domains.md`](audit/ten_domains.md) | 十域逐项：实现、可复用、确认缺陷、数据可靠性、限制、行业增强、联动、契约、测试 |
| [`audit/issue_backlog_mapping.md`](audit/issue_backlog_mapping.md) | 87项问题到205项BACKLOG的逐条映射/新候选/历史关联 |
| [`design/vehicle_state.md`](design/vehicle_state.md) | 单权威车辆状态扩展、单位/范围/事务/撤销/恢复、事件与测试 |
| [`design/energy_journey.md`](design/energy_journey.md) | 能源模型、补能候选、跨域综合行程、动态重规划、误差/失败语义 |
| [`design/proactive_scenarios.md`](design/proactive_scenarios.md) | 主动场景事件、触发条件、数据源、安全边界、统一执行 |
| [`contract/feedback.md`](contract/feedback.md) | 给 Codex 的公共契约完整字段反馈、兼容选项、冲突与推荐 |
| [`contract/pr44_final_feedback.md`](contract/pr44_final_feedback.md) | PR #44 实际候选 12 项契约逐项审查与建议 |
| [`contract/pr44_probe.py`](contract/pr44_probe.py) | 候选 Journey/Vehicle 边界的零费用探测脚本 |
| [`eval/historical_regression.md`](eval/historical_regression.md) | M1–M6/A1–A5、历史失败、费用/Token 不一致、回归方案 |
| [`eval/v4_evaluation_design.md`](eval/v4_evaluation_design.md) | 决赛新增专项用例矩阵、统计方法、防作弊与未知口径 |
| [`eval/a4_expanded_design.md`](eval/a4_expanded_design.md) | A4-expanded 24条公平分层设计（保留旧A4） |
| [`plan/file_dependency_map.md`](plan/file_dependency_map.md) | 后续修改文件、模块依赖、F2/F3 顺序与测试 |
| [`contract/f2_dependencies.md`](contract/f2_dependencies.md) | F2 正式业务开发需要先冻结的公共契约/验收依赖 |
| [`OPEN_ITEMS.md`](OPEN_ITEMS.md) | 尚未解决问题、待决事项、Codex/DSH 后续动作 |
| [`plan/risks_decisions.md`](plan/risks_decisions.md) | 风险、阻塞、需负责人决定的问题（按编号） |
| [`algorithm/energy_journey.py`](algorithm/energy_journey.py) | 确定性能源/补能/行程/事件原型（无产品接入） |
| [`algorithm/test_energy_journey.py`](algorithm/test_energy_journey.py) | 30 项离线测试 |
| [`evidence/offline-algorithm-summary.json`](evidence/offline-algorithm-summary.json) | 实际场景输出（含累计路径/临界浮点/补能/行程/事件） |
| [`evidence/v4-baseline-pytest.log`](evidence/v4-baseline-pytest.log) | V4 源码 602 passed 日志 |
| [`evidence/pr44-pytest.txt`](evidence/pr44-pytest.txt) | PR44 候选 Windows 默认 locale 651 passed/3 encoding failures |
| [`evidence/pr44-pytest-utf8.txt`](evidence/pr44-pytest-utf8.txt) | PR44 候选 UTF-8 环境 654 passed |
| [`evidence/pr44-contract-probe.json`](evidence/pr44-contract-probe.json) | PR44 Journey/未知充电/时间窗探测结果 |
| [`evidence/energy-boundary.png`](evidence/energy-boundary.png) | 能源线性模型边界图（模拟参数，非量产预测） |
| [`evidence/offline-algorithm-pytest.log`](evidence/offline-algorithm-pytest.log) | 30 passed 日志与失败修复记录 |

## 3. 关键结论（先看这里）

1. **车辆状态目前只有 4 个业务字段 + revision**（`temperature_c/volume/climate/playing` + `revision`），
   无法支撑主副驾独立温控、AC/风量/循环/座椅/车窗/氛围灯/电池/SOC/续航/行驶状态，
   也没有启动时读取后端车辆状态的 API。V4 必须扩展**同一个** `Vehicle` 权威状态，不是第二套状态。
2. **十域中真正实时联动的只有少数**：天气/POI/路线/餐饮/补能/停车/导航有 live 适配，
   但都只用了高德 text/geocode/driving 的有限字段；充电站可用性、功率、价格、空闲桩、
   停车空位、餐厅营业状态等**高德没有返回的字段必须保持未知**。音乐、电影、手册为自造 Mock。
3. **trip.py 仍有固定 `START_MINUTE=9*60`**；live 行程还忽略 `days`、没有出发/到期时间、
   没有能源/补能、没有顺序/可选停靠点；stops 全部作为固定中间点。TRIP-01/02/03/04/05 未实现。
4. **没有能源模型或补能可行性**；`energy.py` 是站点搜索/详情，不是 DriveJourney。
   NEW-10/11/12/13、TRIP-04/05/07 需要在 F2/F3 才能实施，本轮只准备算法与契约。
5. **公共契约缺口**：`ToolResult` 没有 observed_at/valid_until/confidence/unknown 列表；
   `Condition` 只有天气；`BusinessItem` 只有标量 attributes；没有 Journey/充电候选/事件/任务的类型化结构。
   建议 F1 至少冻结来源有效期、错误语义、能源输入输出、车辆扩展和事件/任务的最小接口。
6. **历史失败是真实且应保留的**：`m6-29` 额外 `music_search`、`sem-04` 安全澄清与旧冻结期望冲突、
   `sem-06` 冻结结构编码与实际顺序不一致（实际顺序正确，失败来自期望形状）。新版本必须用
   “冻结分数 + 语义质量说明”双轨报告，不能改冻结预期伪造通过。
7. **历史费用/Token 不能完全闭合**：DSH 复测账本 0.31224078 CNY 与余额变化 0.34 是估算/两位小数；
   S6 F1–F10 摘录与报告 9 次/11482/258 不一致（摘录 5 次/7076/263）；0.56 CNY 余额差仅约 0.18 有记录，
   其余未归因。不要用新的付费调用“补齐”旧账。
8. **A5 不是 Windows 全量**：Linux Chromium 10/10 真实浏览器 + 组件 10/10，最终 Windows 十条仍未完成；
   A1 T0/T/T2 官方未知，不能把内部 -47.49% 说成达标。
9. **算法原型已实际验证**：正常/精确余量/低于余量/未知容量/未知路线/候选硬约束/未知站点/
   时间冲突/补能插入/无候选/可选停靠点/事件去重等 30 项通过；输出值见 evidence。
   该原型是线性距离模型，**不是量产级续航预测**，误差带 ±18% 是待校准的设计假设。
10. **下一步**：等待 F1 公共契约冻结和正式业务开发授权；不要提前修改产品/契约。
