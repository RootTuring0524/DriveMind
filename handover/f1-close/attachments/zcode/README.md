# DriveMind V4 F1 前端准备 — 审查包(ZCode)

- 打包时间:2026-12-13;执行人:ZCode(W08/W09/W14/W16)
- 基线:管理提交 b32fcb3(=integration/v4-final HEAD,产品树 e19aeb0);S4 语音修复 5f61e48 已核实包含
- 用途:①Codex 公共契约审查(02/02b/09);②总控独立核查(全部);③F2 授权后的实施蓝图(03/04/07)
- 完整性:每文件 SHA256 见 `manifest.sha256`;密钥/敏感信息扫描见 `logs/security-scan.log`(无命中)

## 文件清单与审查动线

| 文件 | 内容 | 建议审查人 |
|---|---|---|
| 01-frontend-audit.md | 前端源码逐文件审计:A 类缺陷 7 / B 类 10 / C 类 9,含行号与可复用资产清单 | Codex/总控 |
| 02-contract-feedback.md | 契约反馈:13 节字段级需求(快照/事件/遥测/车控/行程/任务/语音/确认/错误码/幂等/稳定ID/dev注入) | Codex |
| 02b-contract-feedback-detail.md | 六项核心需求论证:必要性→推荐方案→缺失后果(总控要求的补充格式) | Codex/总控 |
| 03-design-system.md | Quiet Tech Cockpit 设计体系(可逆草案,视觉未冻结——原图缺失待决 P-1) | 负责人 |
| 04-interaction-design.md | 地图/能源/任务中心/行驻车交互方案 + F2 实施结构 | Codex/DSH |
| 05-prototype/index.html | 完整可交互原型(自包含,零网络依赖,数据全部显式标注"模拟");双击即可打开 | 负责人 |
| 05-prototype/screenshots/*.png | 真实浏览器截图:1440×900 三栏完整形态、1280×720 任务页签 | 总控 |
| 06-acceptance-plan.md | 浏览器+Windows 验收方案:分辨率矩阵 5 例、新增 E2E 六组、Windows 10 项、语音合规红线 | 总控 |
| 07-voice-improvements.md | 语音改进:闩死缺陷定位(行号)、状态机+退避探测、打断/优先级/兜底、合规注意 | Codex |
| 08-f1-report.md | 总报告(负责人 13 项逐条对照) | 负责人 |
| 09-pending-issues.md | 待决问题 P-1..P-7(原图缺失/WS 孤儿目录/语音接口二选一/WinError 5/E2E 未执行等) | 负责人/总控 |
| logs/typecheck.log | `vue-tsc --noEmit` 完整输出,**通过**(exit 0) | 总控 |
| logs/build.log | `vite build` 完整输出,**通过**(exit 0) | 总控 |
| logs/e2e-smoke-blocked.log | E2E 冒烟,**未执行(阻塞)**:基线检出缺 .venv,webServer 启动失败——未通过,不冒充 | 总控 |
| logs/security-scan.log | 密钥/敏感信息模式扫描,无命中 | 总控 |
| manifest.sha256 | 全部 16 文件 SHA256 | 总控 |

## 验证证据速览(如实在账)

| 项目 | 状态 |
|---|---|
| vue-tsc 类型检查 | ✅ 通过 |
| vite 生产构建 | ✅ 通过(23 modules, 98.84kB JS) |
| 原型浏览器渲染(1440×900、1280×720、页签交互) | ✅ 通过(截图在档) |
| 现有 E2E(34 用例) | ⛔ **未执行**——缺 Python venv(`.venv/Scripts/python.exe` 不存在,playwright.config.ts:6 硬编码),留待 G1 候选 CI,详见 09-P5 |
| 真实付费调用(DeepSeek/高德/百炼/浏览器云语音) | 0 次 |

## 合规声明

- 本包无任何真实密钥、.env、私人配置(扫描证据:`logs/security-scan.log`);
- 原型与文档数据均为显式标注的模拟样本;截图为本地设计稿渲染,非产品功能证据;
- 未修改产品代码、未提交/推送 git、未创建远端分支、未调用收费服务;
- 排除项:工作区会话状态文件、node_modules、任何 .venv 产物。

## 打包信息

- ZIP:`../DriveMind-V4-F1-ZCode-F1-prep-20261213.zip`(与本目录同内容,SHA256 在 ZIP 同级 `.sha256` 文件)
- 后续:F1 契约冻结 + F2 授权后,按 03/04/07 实施;实施前从管理提交重建工作区并补齐 E2E 基线。
