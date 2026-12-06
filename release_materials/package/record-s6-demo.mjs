// S6 demo video recording: one continuous take, subtitle overlay injected in-page.
// contest real-model turns are paid (declared cap 0.5 CNY; balance pre-checked 6.86).
import { chromium } from '@playwright/test'
import fs from 'node:fs'

const ORIGIN = 'http://127.0.0.1:8773'
const VIDEO_DIR = 'C:/Users/Root Turing/Desktop/drivemind/Materials/demo-video/raw'
const REPLAY_URL = 'file:///C:/Users/Root%20Turing/Desktop/drivemind/Release/.drivemind/video-assets/m6-curve.html'
const END_URL = 'file:///C:/Users/Root%20Turing/Desktop/drivemind/Release/.drivemind/video-assets/end-card.html'
fs.mkdirSync(VIDEO_DIR, { recursive: true })

let browser, context, page
const t0 = Date.now()
const mark = m => console.log('[t+' + Math.round((Date.now() - t0) / 1000) + 's] ' + m)

async function injectSub() {
  await page.evaluate(() => {
    if (document.getElementById('dm-sub')) return
    const el = document.createElement('div')
    el.id = 'dm-sub'
    el.style.cssText = 'position:fixed;left:0;right:0;bottom:18px;text-align:center;z-index:99999;pointer-events:none'
    el.innerHTML = '<div id="dm-sub-t" style="display:inline-block;background:rgba(8,14,20,.88);border:1px solid #293947;border-radius:10px;padding:8px 22px;font:19px/1.5 \'Microsoft YaHei UI\',system-ui,sans-serif;color:#edf5fb"></div>'
    const chip = document.createElement('div')
    chip.id = 'dm-chip'
    chip.style.cssText = 'position:fixed;left:14px;top:12px;z-index:99999;pointer-events:none;background:rgba(8,14,20,.85);border:1px solid #293947;border-radius:16px;padding:3px 14px;font:14px/1.6 \'Microsoft YaHei UI\',sans-serif;color:#f5ce94'
    document.body.appendChild(el)
    document.body.appendChild(chip)
  })
}

async function sub(chip, text) {
  await page.evaluate(([c, t]) => {
    document.getElementById('dm-chip').textContent = c
    document.getElementById('dm-sub-t').textContent = t
  }, [chip, text])
}

async function send(q) {
  await page.getByRole('textbox', { name: '输入指令' }).fill(q)
  await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
}

async function gotoCockpit() {
  await page.goto(ORIGIN + '/')
  await page.waitForLoadState('domcontentloaded')
  await page.waitForTimeout(1300)
  await injectSub()
}

async function main() {
  browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
  context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    recordVideo: { dir: VIDEO_DIR, size: { width: 1280, height: 720 } },
  })
  page = await context.newPage()
  await gotoCockpit()

  mark('S1 intro')
  await sub('S1 · 实机 · contest 模式(真实模型+Mock业务)', 'DriveMind V3 —— 一句话,车就懂你 · 十域智能座舱 · 跨域规划 · 记忆与指代')
  await page.waitForTimeout(13000)

  mark('S2 cross-domain')
  await sub('S2 · 实机 · 跨域规划与条件控制(M2)', '「查上海的天气,如果下雨就播放音乐」→ 条件分支执行')
  await send('查上海的天气，如果下雨就播放音乐')
  await page.waitForTimeout(11000)
  await sub('S2 · 实机 · 跨域规划与条件控制(M2)', '「在上海找几个附近的加油站,然后找几家餐厅」→ 一次规划·顺序执行')
  await send('在上海找几个附近的加油站，然后找几家餐厅')
  await page.waitForTimeout(15000)
  await sub('S2 · 实机 · 跨域规划与条件控制(M2)', '路线与多域卡片一次生成 · 来源标签如实标注(Mock业务)')
  await page.waitForTimeout(4000)

  mark('S3 implicit')
  await sub('S3 · 实机 · 隐式语义理解(M1)', '「我有点冷」→ 升温')
  await send('我有点冷')
  await page.waitForTimeout(7500)
  await sub('S3 · 实机 · 隐式语义理解(M1)', '「车里有点闷」→ 通风')
  await send('车里有点闷')
  await page.waitForTimeout(7000)
  await sub('S3 · 实机 · 隐式语义理解(M1)', '「嗓子有点干,想喝点东西」→ 意图识别;条件未知先澄清,不臆测执行')
  await send('嗓子有点干，想喝点东西')
  await page.waitForTimeout(8000)

  mark('S4 replay + recall')
  await page.goto(REPLAY_URL)
  await injectSub()
  await sub('S4 · 离线回放 · 真实归档曲线(M6/A1)', '30轮上下文成本:第29轮 1289,较基线 4521 降 71.49% · 第30轮真实零调用 · 记忆探针 10/10 · 内部窗口 −47.49%(非官方)')
  await page.waitForTimeout(17000)
  await gotoCockpit()
  await sub('S4 · 实机 · 历史记忆(M3)', '「把音量调到50」…「之前调到的音量是多少」→ 轮次级精确召回')
  await send('把音量调到50')
  await page.waitForTimeout(6000)
  await send('之前调到的音量是多少')
  await page.waitForTimeout(7000)

  mark('S5 fast path + undo/redo')
  await sub('S5 · 实机 · 零LLM快路径(M3/A3)', '「再高两度」→ 模型调用 0 次 · 毫秒级(快路径 12/12,mean 0.301ms 内部基线)')
  await send('再高两度')
  await page.waitForTimeout(5000)
  await sub('S5 · 实机 · 撤销与恢复(A3)', '「撤销刚才的温度调整」→「重做」 · 车辆状态权威联动')
  await send('撤销刚才的温度调整')
  await page.waitForTimeout(5000)
  await send('重做')
  await page.waitForTimeout(5000)
  await sub('S5 · 实机 · 撤销与恢复(A3)', '快路径语句与语音、文字共享同一权威状态')
  await send('把空调温度调到25度')
  await page.waitForTimeout(6000)

  mark('S6 ten domains')
  await sub('S6 · 实机 · 十域扩展(A2/A4)', '「在北京找几个附近的充电站」· 十域 26 工具 · 有序工具选择 50/50(内部基线)')
  await send('在北京找几个附近的充电站')
  await page.waitForTimeout(10000)
  await sub('S6 · 实机 · 十域扩展(A2/A4)', '「今天有哪些电影可以看」· 电影票务域(Mock)')
  await send('今天有哪些电影可以看')
  await page.waitForTimeout(11000)
  await sub('S6 · 实机 · 十域扩展(A2/A4)', '「找几首民谣歌」· 音乐域 · A4 同组对照 token 增幅 0.00%(内部基线)')
  await send('找几首民谣歌')
  await page.waitForTimeout(10000)

  mark('S7 references + voice')
  await sub('S7 · 实机 · 界面指代(A5)', '「第二个」→ 实际 DOM 顺序第 2 项 · 本地解析 0 模型(0.3ms) · A5 10/10(内部)')
  await send('第二个')
  await page.waitForTimeout(5000)
  await sub('S7 · 实机 · 语音播报(M5)', '浏览器合成播报(live 云 ASR/TTS 见历史实测证据)· 播报与展示分离 · 无 Markdown/JSON')
  await page.getByTestId('replay').last().click()
  await page.waitForTimeout(6000)
  await sub('S7 · 实机 · 语音播报(M5)', '「停止播报」随时中断')
  if (await page.getByTestId('stop-speak').isVisible().catch(() => false)) await page.getByTestId('stop-speak').click()
  await page.waitForTimeout(2500)
  await sub('S7 · 实机 · 界面指代(A5)', '失效视图引用 → 系统澄清,不臆测执行(真实记录)')
  await send('第二个')
  await page.waitForTimeout(4000)

  mark('S8 end card')
  await page.goto(END_URL)
  await injectSub()
  await sub('S8 · 总结', '内部自测基线 · 官方阈值未知 · 一键启动:powershell scripts\\start-v3.ps1')
  await page.waitForTimeout(14000)

  await context.close()
  await browser.close()
  mark('recording done')
  for (const f of fs.readdirSync(VIDEO_DIR)) console.log('  video:', f, fs.statSync(VIDEO_DIR + '/' + f).size, 'bytes')
}

main()
  .catch(e => { mark('[fail] ' + String(e?.message || e).slice(0, 400)); return browser?.close() })
  .then(() => { mark('browser closed (video flushed)') })
