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

## S6 增补:双模式 HD 演示与打包脚本升级(负责人修改意见落实)

负责人对 v1 视频的三项意见(Mock为主/无声音/720p)经 Codex 双模式专项(release/v3-s6-dual-mode @ 5fa224b:双实例 8773 live + 8774 contest、顶层导航真实切换、590 pytest + 27 E2E 通过)落实:

### HD 演示视频 v2(重制)
- **原生 1920×1080 连续录屏**(Playwright,非放大),真实模式为主展示对象;开场字幕声明「本视频主要展示真实服务联调效果;正式量化评测采用真实大模型+Mock业务」。
- 分段:双模式选择→切换真实模式(徽标「真实模式·live」)→真实天气(晴25°C,条件未满足如实执行)→真实路线绘制→真实餐饮/加油站/充电站→**百炼云语音播报(实际可听音频入轨)**→S4 负责人录音识别的历史归档画面(标注)→跨域+快路径 0LLM→撤销恢复→切回 Mock 模式→30轮曲线回放(71.49%)→界面指代→总结卡。
- 音轨:中文旁白(Windows SAPI Huihui 本地合成,普通旁白)+ **云 TTS 实际播放音频字节**(从 live 实例 synthesize 响应原样获取,与录屏点击时刻对齐混入);旁白与系统播报错开;AAC 192k/48kHz/stereo。
- 规格:实测 **178.0s(≤180)**、**1920×1080@30fps**、H.264 High、**62,150,504 字节(62.15MB,≤300MB)**、SHA256 a5187a27b493124712eb6bd92826d8d33986e836026ebaec093d01c367de899c。
- 抽帧核验:40s 帧(双模式横幅+真实天气+地图)、140s 帧(快路径撤销)内容与标注正确。

### 双实例实机验证
- worktree s6-dual @ 5fa224b:scripts/start-v3-dual.ps1 启动 **8773 live + 8774 contest**,两端 health 核实(live/contest 各 26 工具);独立账本 dual-<id>/live.jsonl 与 contest.jsonl。
- 切换交互实测:Mock 页「真实模式」按钮 → 顶层导航 → live 徽标确认;「Mock模式」按钮切回。会话/状态独立(Codex 27 E2E 覆盖,本机双实例运行佐证)。

### build-zip.ps1 v4(安全与兼容修复)
- 按 **Codex 精确允许清单**(含 scripts/start-v3-dual.ps1/.sh/.py)从冻结 SHA 归档(带 DriveMind-V3/ 前缀);不整树归档。
- PS5.1 兼容修复(实测定位):无 BOM UTF-8 清单被按 ANSI 误读吞行→清单改 ASCII+脚本加 BOM;中文路径参数致 Get-Content/Expand-Archive 返回空→脚本强制 ASCII 路径参数;PS5.1 Expand-Archive 对 git 式大型 zip 静默错包→改用 .NET ZipFile;目录规则/前缀斜杠双重计入→路径规范化;空目录清理竞态→物化+容错。
- 5fa224b 候选包:**635 文件/1.79MB**,全部检查 PASS(密钥扫描细化:sk- 材料全文件,KEY=value 仅非 .py 配置文件,.env.example 空占位允许)。
- **正式 ZIP 待总控给定最终交付 SHA 后以同一脚本重生成**;候选包与本轮记录为兜底保留。

## S6 终稿:正式 ZIP 与 Windows 最终验收(负责人指令执行完毕)

### 正式源码 ZIP(已发布)
- 来源:**冻结交付 SHA 5ba0d6e48572ac3b92755ea581af09f814a56647**(PR #38 合并,双模式集成)
- 方式:严格按该 SHA 的 handover/s6-delivery-audit.md §1 精确允许清单,**直接 git archive pathspec 归档**(带 DriveMind-V3/ 前缀;整树归档后删除方式已弃用)
- 路径:`C:\Users\Root Turing\Desktop\drivemind\Materials\package\DriveMind-V3-源码.zip`
- **1,906,080 字节(1.82MB)**;**SHA256 29C0FE7276D3FBD72A83F1A0E1AF9F7F6075159116C529CC26FDCF6DD9162FC3**
- 检查全部通过(Python zipfile 严格校验,`release_materials/package/check-zip.py`):
  - CRC zipfile.testzip() 全过;**文件集合与允许清单完全一致**(635/635,双向零差异)
  - 无路径穿越/绝对路径/大小写冲突/符号链接;全层级禁止段扫描 PASS
  - 密钥扫描 PASS(sk- 材料 + 非代码 KEY=value);必备文件 PASS(双模式启动文件/评测入口/依赖锁/许可)
  - 1.82MB ≤ 200MB

### Windows 最终验收(正式 ZIP 解包 → 全新独立目录 `release-final-check/DriveMind-V3`)
1. **锁安装**:新 venv 哈希锁 pip + npm ci(首次安装需网络,如实注明)
2. **dev 无密钥离线**:显式 `DRIVEMIND_MODE=dev` 启动(该目录无 .env;产品默认 live 已实测并如实记录——显式模式验证符合任务要求)→ health dev/all10/26 工具、快路径 24°C 零 LLM
3. **start-v3-dual.ps1 双实例**:8773 live + 8774 contest 双 health(live 无凭证时降级提示如实展示);独立账本 dual-<id>/live.jsonl 与 contest.jsonl
4. **主界面双向切换**:Mock→live→Mock 顶层导航,徽标逐次核验(截图 s6-final-dual-isolation.png)
5. **会话/车辆状态/账本隔离**:live 的 26°C 未泄漏至 contest(切换后新会话为设计语义,Codex 交接明确);两实例账本文件分离
6. **快路径状态联动**:contest 24°C、live 26°C 各自正确
7. **进程退出及清理**:停止启动器后 8773/8774/8775 端口全部关闭,启动的进程被清理

### 演示视频(保留 v2,未重录)
- `Materials\demo-video\DriveMind-V3-演示.mp4`:178.00s、1920×1080@30fps、H.264 High + AAC 192k/48kHz stereo、62,150,504 字节、SHA256 a5187a27b493124712eb6bd92826d8d33986e836026ebaec093d01c367de899c
- 录制版本 5fa224b(双模式实现,与正式 ZIP 产品代码一致;5ba0d6e4 仅合入证据/文档)

### 费用
- S6 全程真实调用:打包/验收 **0 元**(零付费);HD 录制 9 次 DeepSeek + 2 次百炼 TTS ≈ 0.054 元(0.4 元上限内);余额 ≥2 元约束满足;账单以供应商控制台为准。

### 交接 DSH
`Materials/dsh-handoff/`:双模式切换横幅、真实路线地图、真实 POI 卡片、contest 指代会话共 4 张脱敏高清截图,README 注明录制版本 5fa224b。

### 任务结束声明
ZCode 全部任务(S0–S6)至此完成:不修改产品、不充值、不新增付费调用、不修改 main、不自行合并 PR #37、不提交比赛。PR #37(release/v3-s6-package)含最终验收与打包证据,CI 以 GitHub 实际运行为准。

## 交付物与位置

- 候选 ZIP:`Desktop/drivemind/Materials/package/DriveMind-V3-源码.zip`(本地保存,不提交 GitHub)
- 演示 MP4:`Desktop/drivemind/Materials/demo-video/DriveMind-V3-演示.mp4`(本地保存)
- 归档提交:本文件、`release_materials/package/packaging-manifest.md`、`release_materials/package/build-zip.ps1`、`handover/evidence/s6-*.png`
