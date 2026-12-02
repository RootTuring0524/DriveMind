# README

> Scaffold placeholder — 尚未实现或发布。由负责人在对应阶段填充；不代表验收通过。

## Step 1 内部评测

在仓库根目录运行：

```sh
.venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output reports/benchmark/raw/step01/results.json
```

每个 case 使用隔离的本地模拟器。工具名称及安全决策只包含实际尝试的步骤，跳过步骤只计入 outcomes。state 声明预期值及允许变化的字段，其余车辆字段应保持一致。省略 error_code 表示预期无错误。read_only 场景使用测试专用权限覆盖并在报告中标记。报告记录实际前后状态、响应、追踪和失败理由。此合成数据集和 Mock 通过率用于工程回归，正式赛事协议仍待确认。
