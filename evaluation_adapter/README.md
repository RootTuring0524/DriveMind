# DriveMind 评测适配器

Step 2 CLI 与 A 的 HTTP 路由共用冻结的 v2 请求、结果和 Runtime。CLI 启动本机隔离装配，连接 B 的 Simulator、DriveGuard、固定地图与合成曲库。正式赛事协议及阈值待确认。

## 运行

从仓库根目录执行。stdout 为 JSONL，诊断写入 stderr。

```sh
.venv/bin/python -m evaluation_adapter.entrypoint --profile dev < queries.jsonl > results.jsonl
.venv/bin/python -m evaluation_adapter.entrypoint --profile contest --domain-profile base3 < queries.jsonl > results.jsonl
.venv/bin/python -m benchmark.base3 --profile contest --output reports/benchmark/raw/step02/base3-contest.jsonl
```

```jsonl
{"action":"reset","session":"71ba47b2-c229-4a5d-afd8-84abef8f6997"}
{"query":"将主驾驶空调调到25度","session":"71ba47b2-c229-4a5d-afd8-84abef8f6997"}
{"query":"再低两度","session":"71ba47b2-c229-4a5d-afd8-84abef8f6997"}
{"query":"将主驾驶空调调到26度","fault":{"kind":"tool_failure","tool_id":"set_driver_temperature"}}
{"query":"你好","fault":{"kind":"model_timeout"}}
{"query":"你好","fault":{"kind":"model_error"}}
```

`session` 是 UUID，可省略以使用同一进程的默认会话。reset 和首次故障注入由服务器创建独立沙盒，随后的同会话回合复用该沙盒。故障示例最后三行使用默认会话。输出为冻结 HTTP 响应，`actual_calls` 仅包含实际尝试，执行计划保留拒绝和跳过。故障在物理模型请求前注入时为零调用，供应商未报告计数时保持 `null`。退出 0 表示输入均完成且无失败/部分失败，1 表示逐行失败或无输入，2 表示配置无效。预期注入失败也会产生 1，自动化验收应检查错误码与实际调用。

`contest` 从主机环境加载 A 支持的 `V2_MODEL_PROVIDER`、`MODEL_NAME`、`MODEL_BASE_URL` 和 `MODEL_API_KEY`。只使用固定业务数据，缺配置直接退出。base3 固定 L1 任务集同时记录代码 SHA、数据集与固定业务数据的 SHA-256、模型配置和每轮实际响应。未来 3→10 域对照复用同一组任务和模型配置，当前没有启用 D06–D10。

## 本地座舱和语音

在开发环境以回环地址启动端口装配，然后访问 Vite 的 `/v2`。Windows 用 `.venv/Scripts/python.exe` 执行等效命令。

```sh
DRIVEMIND_V2_MODE=dev DRIVEMIND_V2_DOMAIN_PROFILE=step2_extension .venv/bin/python -m uvicorn evaluation_adapter.workbench:create_workbench --factory --host 127.0.0.1 --port 8765
npm --prefix frontend run dev
```

录音使用浏览器麦克风和 MediaRecorder。服务端以 `ffprobe` 校验 WebM/Ogg 音频包的时长，支持用 `SPEECH_FFPROBE` 指定可执行文件，PCM WAV 使用 Python 校验。ASR 由服务器持有 `SPEECH_OPENAI_API_KEY` 并通过固定 HTTPS 接口请求，可设 `SPEECH_OPENAI_MODEL`。音频不落盘。播报使用本机浏览器的中文语音包，需实际安装并授予设备权限。正式服务端装配通过 `V2Ports.speech` 消费 `SpeechAdapter.ingress()`。

## Step 1 回归

```sh
.venv/bin/python scripts/evaluate.py --dataset benchmark/datasets/step01.jsonl --provider mock --output reports/benchmark/raw/step01/results.json
```
