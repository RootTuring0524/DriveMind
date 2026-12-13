# 源码/文档实际审查清单

- V4 远端分支：`integration/v4-final`
- 实际核对 commit：`b32fcb3931aca8c7895ef780a9e629a1f3172e6c`
- 唯一 V3 产品基线：`e19aeb0bd088c17b5ded6de7d6e859c25617cbb9`
- 审查方式：`git fetch origin integration/v4-final` 后创建 **detached** worktree
  `<本机目录>\Desktop\drivemind\v4-audit`；`git status` 干净；未 checkout/覆盖原 DSH 工作树。
- V4 提交相对 V3 产品源码没有业务源码重写：新增的是 `management/final_v4/`、CI/证据/交付脚本。
  因而“当前实现”以本 worktree 中的实际 V3 源码为准，不采信历史开发报告的口头完成声明。

## 1. 关键源码与文档（SHA256 取原始字节，前16位）

| 文件 | 行数 | 字节 | SHA256前16 |
| --- | ---: | ---: | --- |
| `drivemind/contracts.py` | 274 | 8014 | `bb3bbeaa2f73e2b6` |
| `drivemind/core/state.py` | 60 | 2356 | `e5a3898435f04bde` |
| `drivemind/core/executor.py` | 66 | 3224 | `9c488a0689dcb6bb` |
| `drivemind/core/registry.py` | 52 | 1854 | `3faa799228480e11` |
| `drivemind/core/runtime.py` | 318 | 18226 | `d178566624c46c4e` |
| `drivemind/core/memory.py` | 131 | 5925 | `763354f9773428a9` |
| `drivemind/core/recovery.py` | 72 | 3337 | `136d96fe2a27bec9` |
| `drivemind/services/base_tools.py` | 100 | 4145 | `2cb0f2ea857232b1` |
| `drivemind/services/weather.py` | 106 | 4653 | `2d845257429a4f3e` |
| `drivemind/services/music.py` | 99 | 3844 | `15e65338449bcbb4` |
| `drivemind/services/navigation.py` | 360 | 15220 | `8a4c4f7a85d5d739` |
| `drivemind/services/dining.py` | 338 | 14121 | `47098477980a7f24` |
| `drivemind/services/energy.py` | 539 | 22931 | `a12de057c5ce4a1c` |
| `drivemind/services/cinema.py` | 332 | 13512 | `cb663cda73fe087f` |
| `drivemind/services/parking.py` | 270 | 10645 | `65e7ffd628743f12` |
| `drivemind/services/trip.py` | 419 | 17226 | `0827705c6c21ef38` |
| `drivemind/services/manual.py` | 164 | 6209 | `ae07bdf5087b1764` |
| `drivemind/services/amap.py` | 310 | 12539 | `391dc07656da387f` |
| `drivemind/services/common.py` | 279 | 11552 | `ab5d78fbead0f85b` |
| `drivemind/services/fixtures.py` | 172 | 7137 | `a7e1689aea826c1e` |
| `drivemind/services/extension_domains.py` | 22 | 917 | `2bd9fbf7ae3574d2` |
| `drivemind/api.py` | 239 | 11575 | `fd6b8f80da2e3284` |
| `drivemind/assembly.py` | 43 | 1610 | `45ddd3fa2be534ac` |
| `drivemind/config.py` | 91 | 3952 | `6dcc96eec2bb51d5` |
| `evaluation_adapter/runner.py` | 1284 | 64112 | `5eb1d7367d704254` |
| `evaluation_adapter/ACCEPTANCE_MATRIX.md` | 106 | 13348 | `10e7006010e7dae0` |
| `evaluation_adapter/datasets/FROZEN.json` | 253 | 6186 | `b03f1f7c3f5a0efb` |
| `tests/v3/test_backend_s5_mock_business.py` | 218 | 9734 | `43c2d24c486b8da5` |
| `tests/v3/test_core_s3_routing.py` | 194 | 9677 | `5899847781dc23c2` |
| `management/final_v4/REQUIREMENTS.md` | 11 | 4182 | `8d12f84a69d28c0f` |
| `management/final_v4/BACKLOG.md` | 210 | 11621 | `d66c220b891d7c5b` |
| `management/final_v4/task_state.yaml` | 228 | 15239 | `3791d739ed65fb28` |
| `REQUIREMENTS.md` | 71 | 15023 | `7886aac52749e06d` |
| `ARCHITECTURE.md` | 34 | 5804 | `312d4ae321d4a703` |
| `HANDOVER.md` | 9 | 2451 | `229fb279ac361cfc` |

## 2. 还逐项阅读/检索的材料

- `management/final_v4/`：全部 9 个正式文件（REQUIREMENTS、BACKLOG、MASTER_PLAN、DECISIONS、
  CONTRACT、ACCEPTANCE、TEAM、task_state、tasks/DSH），以及 CODEX/ZCODE 的边界（用于接口协作）。
- 源码：`drivemind/` 下 contracts、config、api、assembly、core（runtime/state/executor/registry/
  memory/recovery/language 相关行为）、全部 `services/*.py`（含 `extension_domains.py`、`fixtures.py`、
  `amap.py`、`common.py`、speech.py 的只读边界）、`services/data/*.json` 的数量/字段。
- 测试：`tests/v3/` 22 个测试文件；重点阅读 `test_core_s3_routing.py`、
  `test_backend_s5_mock_business.py`、`test_backend_s3_nav_energy_parking.py`、
  `test_backend_s3_dining_cinema_trip_manual.py`、`test_core_s3_memory.py`、`test_core_s5_*`。
- 评测：`evaluation_adapter/runner.py` 的 suite/metrics/check_expect、`ACCEPTANCE_MATRIX.md`、
  `datasets/FROZEN.json`、`README.md`、`reports/evaluation/final-correction/retest-20261206/` 的实际 metric/case 证据。
- 历史：`handover/v3-final-evidence-review.md`、`s6-final-correction-package.md`、
  `handover/final-core.md`、`handover/evidence/s6-final-*`、`reports/evaluation/final-correction/.../final-report.md`、
  `reports/evaluation/s5/` 的矩阵/报告路径。
- 根：`REQUIREMENTS.md`、`ARCHITECTURE.md`、`HANDOVER.md`、`versions.md`、`FINAL_CORRECTION_TASKS.md`（历史只追溯）。

## 3. 审查方法与可复现命令

```powershell
# 只读同步/核对（不创建远端分支）
git fetch origin integration/v4-final
git ls-remote --heads origin integration/v4-final
git worktree add --detach <本机目录>\Desktop\drivemind\v4-audit b32fcb3931aca8c7895ef780a9e629a1f3172e6c

# 零费用源码测试（在 DSH 可写副本中运行；未调用任何 API）
$env:DRIVEMIND_MODE='dev'; $env:DRIVEMIND_CATALOG='all10'
<本机目录>\Desktop\drivemind\DSH\.venv\Scripts\python.exe -m pytest -q
# 结果：602 passed, 1 warning；证据 evidence/v4-baseline-pytest.log

# 独立算法测试
<本机目录>\Desktop\drivemind\DSH\.venv\Scripts\python.exe -m pytest -q `
  management\final_v4\progress\DSH\algorithm\test_energy_journey.py
# 结果：30 passed；证据 evidence/offline-algorithm-pytest.log
```

## 4. 未修改清单

- 未改：`drivemind/contracts.py`、`drivemind/core/*`、`drivemind/services/*`、`frontend/*`、
  `evaluation_adapter/datasets/*`、`reports/evaluation/*`、`main`、历史交接。
- 未生成：正式 ZIP/PDF/视频/可提交比赛版本（仅生成本内部 F1 审查包）。
- 本目录均为 untracked 本地准备文件，等待总控审查后再决定正式分支/提交。

## 5. PR #44 Codex 候选实际审查文件（独立 worktree）

候选：`candidate/f1-core` @ `7cfe7ac2357792190dda9071c5baa73d1cb434a3`；
父提交/F0 `b32fcb3931aca8c7895ef780a9e629a1f3172e6c`。
审查 worktree：`<本机目录>\Desktop\drivemind\v4-candidate-audit`（detached，未修改）。
以下哈希为本次实际文件字节 SHA256 前16。

| 文件 | 行数 | 字节 | SHA256前16 |
| --- | ---: | ---: | --- |
| `drivemind/contracts.py` | 275 | 8126 | `79009774b8c70f82` |
| `drivemind/contracts_v4.py` | 282 | 9991 | `8a3e7be9ce52d4e6` |
| `drivemind/core/state.py` | 83 | 3816 | `1d2c7a70da16980b` |
| `drivemind/core/scenarios.py` | 309 | 16159 | `0b01a9958a5f0b2c` |
| `drivemind/core/policy.py` | 37 | 1490 | `290a10be255d1b35` |
| `drivemind/scenario_api.py` | 43 | 1670 | `0a02f3f423757305` |
| `drivemind/core/executor.py` | 80 | 4067 | `78e864989e4bde96` |
| `drivemind/api.py` | 265 | 13132 | `da0122f041136738` |
| `handover/f1-core.md` | 98 | 19062 | `a390fe1a8e5faebc` |
| `tests/v3/test_f1_scenarios.py` | 276 | 12390 | `7b62ff31fe811c3f` |
| `tests/v3/test_f1_policy_gateway.py` | 152 | 7506 | `020726650e0a57e4` |
| `frontend/src/v3/contracts.ts` | 1507 | 44474 | `6e8ae16a666d58bc` |

PR44 实际验证：默认 Windows locale 651 passed / 3 encoding failures；`PYTHONUTF8=1` 后 654 passed。
证据 `evidence/pr44-pytest.txt`、`evidence/pr44-pytest-utf8.txt`、`evidence/pr44-contract-probe.json`；
契约反馈 `contract/pr44_final_feedback.md`。
