# Step 2 R2 · PR #14 第一轮审查修复证据

`commands.tsv` 记录命令与实际退出码。`environment.log` 记录 SHA、分支和环境。空差异与状态日志分别表示受保护范围无差异及工作树为空。

`vehicle-reader-probe.log` 在同一合成车辆端口中执行审查提交和修复版本的源码，分别观察了缺读取端口时实际调用次数与车辆版本。可在根目录用 `git show f41fc52:backend/agent/scheduling_v2.py > /tmp/schedule_before.py` 取得旧实现，再运行 `PYTHONPATH=. .venv/bin/python reports/tests/A/step02/runtime-review/vehicle_reader_probe.py /tmp/schedule_before.py` 重现。

`tenth-turn.synthetic.json` 记录连续十轮协议测试的第十轮消息、工具 schema、合成响应所报计数和 trace。第十轮历史摘要包括经验证的前后温度和版本。该文件属于合成 HTTP 验证。 `step01-mock.json` 是评测程序直接输出的干净工作树报告。

`live-probe.log` 留存缺配置的实际退出 2。无外部 API 请求。Windows、真实地图和语音、B/C 三方实际适配等尚待验收。
