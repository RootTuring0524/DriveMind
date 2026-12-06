# DriveMind V3 · S6 Windows 最终验收与打包交接(ZCode / release/v3-s6-package)

任务分支基线 `219edee473aef36dd72ab7d72698baaad8636c09`;**冻结产品 SHA `9521a69d13a84f2edefe00e50ed43b4b27d6b7b7`**(经核验:9521a69→219edee 的 drivemind/frontend/scripts diff 为空,产品代码冻结一致);冻结交付证据 SHA `02e644f2591c3bb2d199efe055fa2877a3fd3c6e`(PR #34)。工作区 `Desktop/drivemind/Release`,`.env` 原样保留,未执行清理。

## 任务一:Windows 最终验收

- 环境:Python 3.12.10、Node v24.17.0;冻结版全量 pytest **583 passed**(70.60s,1 条既有 Starlette 弃用警告,显式 dev/all10)。
- 实机启动:`.\scripts\start-v3.ps1 -Port 8773`(显式 `DRIVEMIND_MODE=dev DRIVEMIND_CATALOG=all10`,环境变量优先于 .env 并经 health 核实)。
- dev 实机扫测(Playwright,零付费)**9/9**:健康/页面(本地模拟徽标)、语音可用性(speechSynthesis+麦克风按钮)、快路径 24°C(0 LLM,3.6ms)、相对温度 26°C、条件跨域(上海雨→音乐)、结构化卡片(来源标签、无原始 JSON)、历史召回补验(「之前调到的音量是多少」→「主驾那次操作后,音量是42%。」)、异常反馈(澄清不虚构)。截图 `Materials/screenshots/s6-dev-acceptance.png`。
- **ZIP 解包独立目录真实启动**:候选包解包至 `Desktop/drivemind/package-check/`(全新 venv 哈希锁安装 + npm ci,首次安装需网络)→ `start-v3.ps1 -Port 8776` → health 200(dev/all10/26 工具)、页面 200、真实 turn 快路径 24°C 零 LLM。**不是仅测原工作目录**。

## 任务二:演示视频

- 脚本 v3(最终复测数据):`Materials/demo-video/演示视频脚本.md`;节奏按负责人指定:跨域规划→隐式语义→30轮记忆(71.49% 回放)→零LLM快路径→十域→界面指代→总结。
- 录制:Playwright Chromium 1280×720 连续单镜头录屏,字幕条页面内嵌(实机/回放/历史分段角标);30 轮曲线为**离线回放页**(真实归档 retest-20261206 数据);S4 live 证据以历史截图标注,不伪装实时。
- contest 真实模型演示轮次:**10 次 DeepSeek 调用**(余额预检 6.86 元 → 预估消耗 ≤0.25 元,0.5 元上限内;保留余额 ≥2 元约束满足)。结束后账本核验实际数值。
- 输出:`Materials/demo-video/DriveMind-V3-演示.mp4`——**时长 179.40s(≤180)**、**1,755,848 字节(1.67MB,≤300MB)**、H.264 High/yuv420p/1280x720/25fps、SHA256 `079eb6f5c916cacb4e785ad3108814185b17bb31599e30f210e5ef623539c1e8`。抽查帧(20s 跨域实机/95s 快路径撤销)确认内容与字幕正确。

## 任务三:源码 ZIP

- 候选包自冻结证据树 `02e644f` 经 `git archive` 生成(**仅 git 跟踪文件,非工作目录压缩**):`Materials/package/DriveMind-V3-源码.zip`。
- 检查全部通过:2,347,820 字节;SHA256 `3876211d2457bda2132f0b4bb652e112f74233c2f2a8abf46015bf3e37e8845a`;密钥扫描 PASS(.env.example 空值占位允许);禁止路径 PASS(无 .env/.drivemind/node_modules/.venv);必备文件 PASS(requirements+锁、.env.example、versions.md、启动脚本、评测适配器、许可);路径穿越 PASS。
- 解包独立目录启动验收 PASS(见任务一)。
- 最终正式包待 Codex 文档(PR #?)经总控批准合入后,以指定交付 SHA 重跑 `release_materials/package/build-zip.ps1` 再生成;脚本已参数化。

## 费用与未验证项

- 本轮新增真实调用(账本核验):演示录屏 contest **16 轮**,其中 **9 次 DeepSeek**(input 16340/output 391 tokens,**估算 0.0397 元**,峰时单价保守折算),5 轮快路径与 2 轮界面指代 **0 模型调用**;余额保持 6.86−0.04 ≈ 6.8 元(≥2 元约束满足);无充值、无换模型。
- 未验证项(如实):视频音轨(纯视频无声音,语音以字幕+画面+负责人历史试听记录呈现);正式联网演示许可未确认,视频不伪装实时;最终交付 ZIP 以总控指定 SHA 重打包后需重跑解包验收;赛事命名("青年星引力-队名-联系人")与截止时刻由负责人确认。

## 交付物与位置

- 候选 ZIP:`Desktop/drivemind/Materials/package/DriveMind-V3-源码.zip`(本地保存,不提交 GitHub)
- 演示 MP4:`Desktop/drivemind/Materials/demo-video/DriveMind-V3-演示.mp4`(本地保存)
- 归档提交:本文件、`release_materials/package/packaging-manifest.md`、`release_materials/package/build-zip.ps1`、`handover/evidence/s6-*.png`
