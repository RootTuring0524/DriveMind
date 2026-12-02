# Step 2 R2 · A+B 接口专项证据

`environment.log` 记录干净实现 SHA、平台、主要依赖和密钥配置是否存在。 `commands.tsv` 记录实际命令、退出码与原始日志。文件归属和冻结字节比较成功时相应日志为空。

`baseline-ab-smoke.log` 保留在合并基线运行 B 原脚本时的 HTTP 500 和 WebSocket 1008 观察。 `before-regression.log.gz` 按字节保存新增断言首次在原 API 上运行的 3 项失败及一项通过。 `first-fixed.log`、`targeted-final.log` 和 `api-regression.log` 保存修复后的定向结果。

`ab-smoke.log` 保留真实 A/B 代码和合成业务源的 6 组完整原 smoke，并使用实际 Chromium 加载和播放合成 WAV。新增严格断言在 `tests/integration/test_api_v2_ab.py`，复用原 Harness。 `step01-mock.json` 为未修改的评测程序在仓库外直接输出，运行前后工作树均为空。
