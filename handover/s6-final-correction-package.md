# DriveMind V3 · S6 最终整改版独立解包验收(ZCode / release/v3-final-correction-package)

候选 SHA `b2235cd77df5396e3c71c4e41e2244eda6ee1ebb`(integration/v3-final-correction;CI 47648616642/47648688529 由负责人确认通过,ZCode 无 gh 凭证未能直接核验,以平台为准)。分支自该 SHA 建立;Release 工作区 `.env` 保留。

## 一、源码候选包(本地评委包,含负责人授权 .env)

- 允许清单:`handover/final-source-allowlist.txt`(35 条规则,含新增 `scripts/start-v3.py`、`reports/evaluation/final-correction/offline`;双模式文件已随单实例方案移除)。
- 构建:`release_materials/package/build-candidate-final.py`——**直接 git archive pathspec**(带 DriveMind-V3/ 前缀,未整树归档),注入负责人 `.env`(评委免配置;仅本地,不提交 GitHub)。
- 检查全过:CRC(zipfile.testzip)、集合完全一致(657 清单文件 + .env = 658,extra=0 missing=0)、路径安全/大小写冲突/全层级禁止段/符号链接、密钥扫描(.env/.env.example 按授权豁免;其余文件 0 命中——修正过一次误报:playwright.config.ts 空字符串占位被宽松模式误拼,收紧为 ≥12 连续密钥材质)、必备文件(含 start-v3.py)。
- **路径**:`Materials\package\DriveMind-V3-源码-最终候选-b2235cd7.zip`;**2,068,018 字节(1.97MB)**;**SHA256 f8221a2da3c33f488cafefdf8a1337710d8964c78d7e1806add0d7f4f416045d**。
- 兜底保留:`DriveMind-V3-源码.zip`(5ba0d6e4 官方包,29c0fe72…)、`DriveMind-V3-源码-全树兜底-02e644f.zip`(3876211d…)。

## 二、模拟评委实机测试(testdrive 独立目录,零付费)

- 全新目录解包候选 ZIP;**未使用原项目运行环境**;按 README 直接 `.\scripts\start-v3.ps1`(首次自动哈希锁安装+构建,需网络,如实注明)。
- **默认单实例 live/all10**:health `mode=live, catalog=all10, 26 工具`,`configured={"model":true,"map":true,"location":true,"speech":true}`(注入 .env 全部凭证被识别,评委免配置 ✓);页面 200。
- **主界面无双模式选择入口**(switch-live/switch-contest 均不存在);徽标「联网服务 · live」。
- 零付费验证 **5/5**:live 徽标、无双入口、语音可用(TTS+麦克风)、快路径 24°C、快路径 0 LLM(1.217ms)。
- 负责人指示的 M1–M6/A1–A5 真实模型逐项测试 **暂缓**:已备 10 条代表性用例(`Release/.drivemind/judge-eval-turns.json`:隐式冷/闷/嗓子干、三步跨域、条件+无论如何、相对温度、历史召回、音量+暂停、撤销/重做),**待 DSH 付费复测结束后、确认无并发且余额约束满足时执行**。

## 三、演示视频准备(录制待最终验收通过)

- 逐镜头规划:`Materials/demo-video/演示视频逐镜头规划.md`——12 镜头 172s(开场/真实天气/条件/路线地图/真实 POI/隐式/记忆+快路径/撤销/云语音/界面指代/contest 模式/总结),含录制脚本动作、旁白要点、字幕、三类画面标注规则与合成流水线(CRF19/8-10Mbps/AAC192k)。
- 待定项:负责人是否实录麦克风段;赛事 Mock 强制要求确认后出 contest 备选剪辑;DSH 复测数字回填;最终源码 SHA 核对启动命令。

## 发现的问题

无阻塞缺陷。记录两点:①扫描误报(playwright.config.ts 空占位)已收紧检测模式,非产品问题;②解包目录无 .env 时产品默认 live——README 已如实说明默认行为,验收按任务要求显式核实。

## 待办

1. DSH 复测窗口开启 → 执行 10 条真实模型用例(预算 ≤0.4 元切片、余额 ≥2 元、无并发核验)。
2. 总控确认真实量化复测归档版本与最终交付 SHA → 统一制作正式视频与 ZIP(候选包脚本可参数化复用)。
3. 负责人确认麦克风段与赛事 Mock 演示规则。
