# 真实服务与授权
> V2.0 规划审核稿（2026-12-02）。原则批准不等于开发授权。Step 1 completed/frozen，Step 2 未授权；以下均为拟实现要求，不是现有功能。

高德：[开放平台](https://lbs.amap.com/)、[和风天气](https://dev.qweather.com/docs/)。S2实测定位授权/手动起点、地理编码、天气、餐饮/加油/充电POI、驾车路线；S4扩展多策略、路况、途经点、停车、沿途搜索、步行公交、收藏、位置更新后算路。PC定位可能粗略，不承诺完整车载导航SDK。统一GCJ-02与单位，区分直线和驾车距离、限制候选请求；实际接口未返回的实时占位/价格/营业信息不得生成。Web服务Key仅后端；JS Key按官方域名及安全代理限制，禁止泄露安全密钥。天气优先高德，和风扩展小时/预警等需权限。来源/观测时间/错误明确。

音乐：[腾讯音乐](https://www.tencentmusic.com/)、[QQ音乐](https://y.qq.com/)、[网易云](https://music.163.com/)。未确认学生开发者可获完整合法搜索与流媒体授权，不能承诺已接入。MusicProvider统一搜索/曲目ID/播放权限/回执；contest自造曲库及自有/授权音频。负责人另选正式授权、官方跳转（不等于内置播放）、合法本地或其他授权服务；未批准不得替换，禁止逆向/盗链/抓取/Cookie/绕过会员。见[待决记录](../management/requests/blockers/V2-MUSIC-AUTH.md)。

模型：[百炼](https://help.aliyun.com/zh/model-studio/)、[DeepSeek](https://api-docs.deepseek.com/)、[Kimi](https://platform.moonshot.cn/)。千问首候选、DeepSeek第二，其他按能力实测；统一ModelProvider，MODEL_ADAPTER/BASE_URL/NAME/API_KEY，建议15s/4调用预算由A0定稿。真实tool calls/反馈/普通回复/错误及usage；实际尝试与成功分别统计，unknown不等于0。无隐式切换。

语音：[SpeechRecognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition)、[SpeechSynthesis](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis)、百炼语音候选。浏览器采集+授权ASR后端代理、浏览器或云TTS，Windows实际验证；兼容性不能只靠浏览器声明。

所有live服务需真实Key及许可/配额实测，当前仅文档可行性。固定HTTPS供应商、限制重定向/内网/任意URL、超时/限流、结果schema与来源校验；不默认长期存录音或定位。Key仅本地.env/受保护配置，禁止提交/传模型/打印。contest/dev业务不出网，故障仅测试隔离实例。失败诚实返回；缓存须许可并标明年龄。赛事真实模型网络可用性与现场live演示规则待确认。
