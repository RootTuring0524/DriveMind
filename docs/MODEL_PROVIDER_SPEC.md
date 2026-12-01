# Model Gateway

Runtime 通过 `ModelProvider` 调用网关。默认 `MODEL_ADAPTER=mock`。Mock 为少量明确指令生成确定性提案，未知 token 数为 `null`。

兼容模式配置使用 `MODEL_ADAPTER=openai_compatible`、`MODEL_BASE_URL`、`MODEL_NAME` 和 `MODEL_API_KEY`。基础 URL 应包含 API 前缀（通常为 `/v1`），适配器追加 `/chat/completions`。外部地址要求 HTTPS，本地协议测试支持 HTTP。适配器解析最多一个结构化函数调用及可用 token 数，忽略自由文本与隐藏推理。

连接异常、超时、HTTP 429 和 5xx 可有限重试，默认超时 5 秒、额外重试 1 次。请求不跟随跳转。模式间无自动回退。运行 `python -m scripts.doctor --check-model` 向所选服务发送合成探测请求。兼容协议使用本地模拟 HTTP 服务验证，真实商业服务需负责人验证。
