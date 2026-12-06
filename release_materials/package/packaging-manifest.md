# DriveMind V3 源码包清单(ZCode 打包辅助,Codex 最终清单批准后以其为准)

打包方式:**`git archive` 冻结交付 SHA**(只含 git 已跟踪文件,天然排除未跟踪/被忽略内容);
辅助脚本 `release_materials/package/build-zip.ps1`(参数化 SHA/输出,内置密钥扫描、禁止路径、必备文件三重检查)。

## 保留(冻结树内已含)

- V3 产品源码:`drivemind/`(core/services/language/contracts/assembly/api/config/evaluate)
- 前端:`frontend/src/`(v3 页面/组件/服务)、`frontend/package.json`、`frontend/package-lock.json`、
  `frontend/vite.config.ts`、`frontend/tsconfig.json`、`frontend/playwright.config.ts`、`frontend/tests/`
- 依赖与锁:根 `requirements.txt`、`requirements.lock.txt`(哈希锁);前端锁文件
- Mock 业务数据:`drivemind/services/data/*.json`(dining/energy/fuel/cinema/music/parking/trip/manual/cities)
- `.env.example`(空值示例,无密钥)
- 启动脚本:`scripts/start-v3.ps1`、`scripts/start-v3.sh`、`scripts/setup.ps1`、`scripts/setup.sh`、
  `scripts/generate-v3-contract.py`、`scripts/doctor.py`
- README 部署说明、`ARCHITECTURE.md`、`versions.md`(含真实人工参与记录)
- 评测适配器与冻结用例:`evaluation_adapter/`、`drivemind/evaluate.py`、数据集与散列
- 必要脱敏真实评测证据:`reports/evaluation/s5/`(baseline/retest 摘要与账本,约 2.6MB)
- 开源许可:`third_party/cockpit-agent/LICENSE`(Apache-2.0)及版权头

## 排除(政策性排除,`git archive` 自动满足)

- `.git/`、真实 `.env`、任何密钥文件/PEM
- `.drivemind/`(本地账本与运行产物)
- `.venv/`、`node_modules/`、`__pycache__/`、`.pytest_cache/`、`frontend/dist/`、`test-results/`、`playwright-report/`
- 大型无关文件与本地个人数据;演示 MP4/技术报告 PDF 不入源码包(避免循环打包)

## 旧版本目录处理

根目录 `backend/`、`frontend/`(V1/V2 旧代码)、`management/`、`benchmark/`、`drivemind/`(旧名重复目录)等
为历史溯源资产,**按 Codex 依赖闭包核实结论处理,本轮不盲删**;候选包按冻结树原样打包,最终包以
Codex 批准清单为准。

## 已核验数字(候选包,02e644f2591c3bb2d199efe055fa2877a3fd3c6e)

- ZIP 2,347,820 字节(2.24 MB),SHA256 `3876211d2457bda2132f0b4bb652e112f74233c2f2a8abf46015bf3e37e8845a`
- 密钥扫描 PASS;禁止路径 PASS;必备文件 PASS;路径穿越 PASS
- 解包独立目录真实启动 PASS(新 venv+npm ci → start-v3.ps1 → health/页面/快路径 turn)
- 最终包待 Codex 文档合并后由总控指定交付 SHA 重新生成,重复同一脚本与检查
