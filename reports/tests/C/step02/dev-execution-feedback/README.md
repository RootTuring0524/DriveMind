# Step 2 dev 座舱快捷操作反馈验证

集成基线 `fe7e4e197acff94fb08e24d55d5c99cdc0d15641`。修复验证提交 `599888e1b57db7679d332935eaa938b47ee23cce`。在独立的 Debian Linux 容器运行锁定安装，使用 Python 3.12.14、Node 24.22.3 及 Chromium 156。运行回归时容器仅有回环网络，配置为 dev Mock，未配置第三方 API Key。[依赖安装](logs/setup.txt) · [字节及范围验证](logs/scope.txt)

## 正式座舱复现与复验

两轮都通过 `.venv/bin/python -m backend.step02 --port 18876` 启动正式入口，浏览器实际登录后点击原按钮。三项快捷操作前后均返回 `status=success` 和空的工具计划。修复前面板同时显示「已完成」和「本轮无工具结果」。修复后，面板按发起操作显示对应的未执行提示。普通对话和真实车辆调温仍显示「已完成」。

| 操作 | 修复前 | 修复后 |
| --- | --- | --- |
| 天气查询 | [截图](screenshots/before-weather.png) | [截图](screenshots/after-weather.png) |
| 路线规划 | [截图](screenshots/before-route.png) | [截图](screenshots/after-route.png) |
| 音乐搜索 | [截图](screenshots/before-music.png) | [截图](screenshots/after-music.png) |
| 普通对话 | — | [截图](screenshots/after-conversation.png) |
| 真实车辆工具 | — | [截图](screenshots/after-vehicle.png) |

[修复前命令及进程日志](logs/before-driver.txt) · [修复前页面记录](before-browser.json) · [修复后命令及进程日志](logs/after-driver.txt) · [修复后页面记录](after-browser.json)

## 自动化结果

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 新增浏览器回归对未修复的基线构建 | 查询天气后找不到未执行提示，失败 1 项，退出 1 | [预期失败的原始日志](logs/baseline-regression.txt.gz) |
| 前端类型检查与构建 | 两个版本均通过，退出 0 | [修复前](logs/before-build.txt) · [修复后](logs/after-build.txt) |
| 全量 Pytest | 581 通过，退出 0 | [日志](logs/pytest.txt) · [JUnit](pytest.xml.gz) |
| 全量 Chromium | 17 通过，0 跳过，退出 0。原有合成目录与播放测试新增一条已完成断言 | [日志](logs/playwright.txt) · [JSON](playwright.json.gz) |
| 冻结公共契约 | 相对冻结提交的受保护文件字节一致，生成检查退出 0 | [范围](logs/scope.txt) · [生成检查](logs/contracts.txt) |
| Step 1 Mock | 25/25，退出 0，评测记录工作区干净 | [日志](logs/step01.txt) · [原始报告](step01-mock.json.gz) |
| Step 2 base3 dev | 7/16，维持退出 1，9 项失败及逐轮错误内容与原基线相同 | [日志](logs/base3.txt) · [逐轮原始记录](base3-dev-rerun.jsonl) · [对照](logs/comparison.txt) |

修复仅调整指定 dev 快捷入口的反馈。Runtime、0.3.0 公共契约及评测数据未改动，未接通新的离线模拟能力。
