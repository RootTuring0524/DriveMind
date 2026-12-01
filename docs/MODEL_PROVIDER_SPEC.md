# Model Gateway

Runtime 通过 `ModelProvider` 调用网关。默认 `MODEL_ADAPTER=mock`。Mock 为 R1 八项明确指令生成确定性提案，按逗号、顿号及“并”“并且”解析有序组合。只有全部子句均匹配且不超过六项时才提交计划。未知 token 数为 `null`。

兼容模式配置使用 `MODEL_ADAPTER=openai_compatible`、`MODEL_BASE_URL`、`MODEL_NAME` 和 `MODEL_API_KEY`。基础 URL 应包含 API 前缀（通常为 `/v1`），适配器追加 `/chat/completions`。外部地址要求 HTTPS，本地协议测试支持 HTTP。适配器解析最多六个有序函数调用与可用 token 数。参数须为 JSON 对象，重复键、非有限数值和重复或畸形外部 ID 会让计划失败。缺少外部 ID 的兼容响应仍可由服务端生成 ID。应用只提取工具名称和参数，所有执行 ID 和期望版本均由服务端管理。模型消息的用户内容部分携带最小上下文，探测请求不发送工具。

连接异常、超时、HTTP 429 和 5xx 可有限重试，默认超时 5 秒、额外重试 1 次。请求不跟随跳转。模式间无自动回退。网关只重试模型调用，工具执行由安全调度层尝试一次。运行 `python -m scripts.doctor --check-model` 向所选服务发送合成探测请求。兼容协议使用本地模拟 HTTP 服务验证，真实商业服务需负责人验证。
