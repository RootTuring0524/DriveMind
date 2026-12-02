# S2-A0 首轮审查收尾 · 原始证据

`environment.log` 记录构建和测试环境、审查基线及干净实现提交。`commands.tsv` 保留实际命令、退出码及日志名。运行顺序为锁定安装、重生成与一致性、冻结范围差异、原有 Pytest、全量 Pytest、前端检查、浏览器、Mock 评测。

`first-contract.log.gz` 保留候选模型先更新而旧候选 fixture 及少量测试调用尚未迁移时的失败。 `expanded-contract.log` 保留完成迁移与加回归后的定向通过证据。原有 v1 测试、断言和数据集保持冻结。

`step01-mock.json` 是原评测程序在仓库外输出的原始 JSON。评测前后空的状态日志及 JSON 的 `working_tree_dirty=false` 记录干净工作树。实际地图、定位传感器及音频播放留待后续接入，候选样例只验证契约。
