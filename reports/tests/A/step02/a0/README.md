# S2-A0 · 本地验证原始证据

`environment.log` 记录干净实现提交、Python/Node/Chromium 与集成基线。`commands.tsv` 记录实际执行命令、退出码和相应日志。表中的 `setup` 使用授权基线的相同依赖锁；其他最终检查使用 `environment.log` 的实现 SHA。

`legacy-pytest.log` 单独验证原 189 项，`pytest.log` 为含候选测试的全量结果。Playwright 使用该环境安装的真实 Chromium；`browser.log` 保留完整服务端和用例输出。 `step01-mock.json` 是原评测程序直接产生的 JSON，评测时写在仓库外，运行前后被跟踪和未跟踪工作树均为空。

`development/` 保留候选测试早期失败及之后的定向结果，并保留严格布尔探针的实际失败记录。最终验证覆盖对应修复。 `baseline-ci.log` 是从 GitHub 获取的正确基线 CI 元数据。空差异/状态日志表示对应命令无标准输出。
