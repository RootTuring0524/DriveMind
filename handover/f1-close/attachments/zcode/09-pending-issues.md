# F1 待决问题清单(ZCode 侧,供总控独立核查)

原则:**未测项目一律标注"未执行/未通过",不冒充通过**。每项给现状证据、影响、建议决定人与选项。

## P-1 原始目标图片缺失(UI-01 被阻塞)

- **现状**:task_state.yaml `original_ui_image: missing` 属实。2026-12-13 实际核查:`Desktop/drivemind/Reference/` 目录存在但为空;全盘(Materials/Release/testdrive/judge-final 等)仅有本产品自身验收截图,无任何外部目标图。
- **影响**:UI-01"核对原始目标图冻结视觉规范"无法完成;03 号设计体系以"可逆草案"状态存在,视觉细节未冻结(F-D010)。
- **选项**:①负责人补发原图→按图校准后冻结;②负责人豁免→以 03 草案为基准冻结;③继续三栏原则开发,视觉细节后置。
- **决定人**:负责人。

## P-2 旧版 WS 测试目录(tests/integration 孤儿)

- **现状**(实测):`frontend/playwright.config.ts:25` `testDir: 'tests/v3'`;`frontend/tests/integration/` 下两份 spec(含 v1 `/ws/events` 双 tab 更新用例)**存在但不在 CI 执行范围**。`npm run test:e2e` 不会运行它们。
- **影响**:①v1 WS 自动重连逻辑无 CI 覆盖;②若 F1 采用"复用 v1 WS 模式"做事件通道(02 号 §2 推荐),该测试资产有迁移价值;③目录长期存在会误导"测试已覆盖"的判断。
- **选项**:①归档(移入 handover 或删除,保留历史提交可溯);②纳入 testDir 恢复执行;③保留现状并明确标注。
- **决定人**:Codex(文件所有权)+ 总控确认。

## P-3 语音状态接口选择(契约 §7 二选一)

- **现状**:02b 第 4 项给了两个方案:A=`GET /api/v3/speech/status` 探测端点;B=快照 speech 字段+service.health 事件推送(ZCode 推荐 B,A 作手动探测保留)。
- **影响**:VOICE-03 恢复机制的数据来源;不冻结此项,前端状态机只能继续闩死。
- **选项**:A / B / B+A(快照+事件为主,保留轻量探测端点)。
- **决定人**:Codex(契约所有权),ZCode 两种都能接。

## P-4 Windows `.drivemind` 目录权限风险(WinError 5)

- **现状**(第三方证据):`management/final_v4/progress/DSH/evidence/v4-baseline-pytest.log`(UTF-16)记录 `tests/v3/test_backend_s5_mock_business.py::test_mock_fuel_landmark_reaches_runtime_end_to_end` 失败,根因 `PermissionError: [WinError 5] ... '<本机目录>\Desktop\drivemind\v4-audit\.drivemind'`(目录创建被拒);汇总 **1 failed, 601 passed**。
- **影响**:DEP-04(干净目录一键启动)/DEP-10(启动失败诊断)在受限权限环境(受控目录、杀软拦截、OneDrive 同步目录)可能复现;比赛现场部署是硬风险。
- **建议**:doctor.py 增加启动前预检——对 `.drivemind`(及 venv/npm 目录)做实际写权限探测,失败时给中文诊断文案;DEP-10 验收时用受限权限目录复现一次。
- **决定人**:Codex(doctor.py 所有权),DSH 复测确认。

## P-5 E2E 未执行(Python venv 缺失)——如实记录:未通过

- **现状**(实测证据):`logs/e2e-smoke-blocked.log`。根因链:基线检出 v4-audit **无 `.venv` 目录**;`frontend/playwright.config.ts:6` 硬编码 `.venv/Scripts/python.exe`;webServer 启动即退出(输出"系统找不到指定的路径",GBK 编码乱码),Playwright 报 `Process from config.webServer was not able to start. Exit code: 1`。
- **已执行并归档的检查**:`logs/typecheck.log`(vue-tsc 通过,exit 0)、`logs/build.log`(vite build 通过,exit 0)。**这两项是通过的证据;E2E 不是**。
- **为什么不在本轮补建 venv**:创建 venv 需 `pip install -r requirements.lock.txt` 全量下载(数百 MB、G1 是 Codex 候选职责边界),且 F1 授权以"静态分析/无外部服务 dev/Mock 检查"为限;不冒充、不越权。
- **影响**:现有 34 个测试在本机基线检出上**本轮未验证**;不构成对 G1 的阻塞(G1 由 Codex 候选 CI 承担),但总控核查时请以 CI 结果为准。
- **建议**:Codex F1 候选自带 venv 时跑全量 pytest+playwright;ZCode 在 F2 授权后从管理提交重建工作区再补 E2E。
- **决定人**:总控(CI 门槛归属)。

## P-6 任务/场景卡片纳入 A5 指代的 ID 方案

- **现状**:现行 A5 指代基于 `步骤ID.业务ID`(view.cards);任务/场景/通知卡片不在 view 内,没有指代 ID 前缀方案。
- **影响**:A5 新增任务卡片指代(EVAL-15、负责人要求"新增任务及场景卡片指代")需要稳定 ID 语义;前端上报的 `visible_ids` 必须与服务端解析一致,否则越界/歧义判定漂移。
- **建议**:契约明确第二命名空间,如 `task:{task_id}`、`rule:{rule_id}`、`notif:{notification_id}` 进入同一 `visible_ids` 通道(或独立 `ui.targets` 字段);由 Codex 定夺具体格式。
- **决定人**:Codex;ZCode 按冻结方案实现上报。

## P-7 其余低风险备忘

- v4-audit 检出的 `node_modules` 为本轮 `npm ci` 重建(gitignored,不影响树;仅用于 typecheck/build 取证)。
- `scripts/doctor.py --check-model` 是 scripts 中唯一真实付费调用路径(手动 opt-in)——本阶段从未执行,后续授权也仅限负责人。
- Chrome SpeechRecognition 并非本地引擎(实为浏览器云服务),离线主兜底必须是文字输入——产品文案已按"浏览器引擎"设计(07 号 §2.7),不宣称"本地识别"。
