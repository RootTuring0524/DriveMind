# Step 2 R2 · A1–A4 独立验证

`commands.tsv` 记录测试、生成、构建、Mock 评测和探测的实际命令、退出码与对应日志。`environment.log` 记录验证提交、基线、平台和依赖版本。冻结与归属检查的空输出表示无受保护文件差异。

`tenth-turn.synthetic.json` 收录十轮连续会话测试中，第 10 轮完整发送的 JSON、工具 schema、账本与 trace。模型响应及计数由本地合成 HTTP transport 提供，测试实际检查解析与聚合；数据不代表真实商业调用。`step01-mock.json` 为原有评测程序的原始输出，评测期间仓库干净。

`development/` 含本轮定向测试的原始失败和后续通过，压缩包按字节保留原输出。WS 测试先修正客户端 Host，再对关闭码取结构化字段。真实 Linux Uvicorn 检查与商业探测状态见相应日志。Windows、真实地图与语音、商业模型/音乐及三方接入均仍需后续证据。
