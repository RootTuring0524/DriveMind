# 座舱产品与双向语音
> V2.0 规划审核稿（2026-12-02）。原则批准不等于开发授权。Step 1 completed/frozen，Step 2 未授权；以下均为拟实现要求，不是现有功能。

主页面同时展示对话、工具结果、权威车状态、地图与底部快捷控制。Navigation、Entertainment、Vehicle、Settings；Agent Console/Security Center用于技术展示。统一视觉token、深浅主题、字号/间距/图标/对比度、键盘焦点、减少动效；1440×900及1280×720无明显溢出。S2基础闭环、S4产品完善、S5体验回归。结果卡片来自实际接口，显示live/mock/cache、loading/empty/error/deny/stale/partial，禁止假成功。地图按许可加载，contest合成图。UI语义使用服务端结果集ID、实体ID、顺序/revision，测试重排、双标签、过期及伪造引用。

ASR产品必做：真实麦克风、明确授权、录制状态、可取消/编辑转写、低置信度澄清、权限拒绝文字备选、限长、不默认保存音频。TTS赛事M5：spoken_text简短口语，不读JSON/Markdown，实际播放/停止/打断/错误，避免回声。C负责语音实现，A装配API。Windows真实闭环验证，fixture不能代替实际录音及播报。
