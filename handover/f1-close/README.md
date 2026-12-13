# PR #44 F1 CLOSE 提交审查

基于 044b48baa8692b7f2c9f15b202b8c70d0418124d。保留已审查候选、历史提交和原测试档案。

- CLOSE-01 补齐逐站时间窗、实例顺序、分段能量、补能及来源的可验证契约。见 [契约](contract.md) 和 [回归](../../tests/v3/test_f1_close.py)。
- CLOSE-02 账本、契约工件与用例按显式 UTF-8 读取，启动器预检账本目录及已有文件。账本脱敏不误改包含手机号形状的 UUID。Linux 非 UTF-8 中文 locale 已复验，Windows 实机由 ZCode 复验。
- CLOSE-03 对照 DSH 与 ZCode 实物交付和本地源码，见 [三方吸收矩阵](matrix.md) 与 [DSH 87 项逐条映射](dsh-87-matrix.md)。旧手写评测和冻结证据未覆盖。
- CLOSE-04 [正式决定及后续建议](decisions.md) 供总控冻结审查。原管理状态文件维持原样。

## 附件校验

两包解压及 CRC 通过，逐条校验清单和文件计数。原 ZIP 保留在上传区。归档选取审计、反馈、设计算法、原型及截图等必要资料，文本统一 UTF-8，替换了本机路径。附件 Python 以文本保存，未执行附件脚本。原始含本机路径的运行日志保留在上传 ZIP，归档有可追踪的来源哈希及报告摘录。

| 原 ZIP | SHA256 | 文件校验 |
|---|---|---|
| DSH | a769db3e666895bb992981385fe4c7d60069f36faed3b64bb3fed38e74f45d8e | 32 文件。30 文件的原哈希和长度完全匹配，另两件是校验及清点文件 |
| ZCode | e5b68700062cd510732aac4c67efc6f7529d4b04a50a0fb85c5a755ec638d32f | 18 文件，17 文件哈希匹配，唯一不匹配的是清单自引用。规范清单排除自身 |

[原检查统计](attachments/inspection.json) · [DSH 归档校验](attachments/dsh/SHA256SUMS.txt) · [ZCode 归档校验](attachments/zcode/SHA256SUMS.txt) · [修改清单及测试](checks.md)
