// DriveMind V3 final official demo recording: 1920x1080, one continuous take on the
// unified single-instance live/all10 runtime (testdrive package, port 8777).
// Cloud TTS audio bytes captured from the synthesize response (actual system playback).
import { chromium } from '@playwright/test'
import fs from 'node:fs'

const ORIGIN = 'http://127.0.0.1:8777'
const VIDEO_DIR = 'C:/Users/Root Turing/Desktop/drivemind/Materials/demo-video/raw-final'
const TTS_DIR = 'C:/Users/Root Turing/Desktop/drivemind/Materials/demo-video/tts-captured'
const END_URL = 'file:///C:/Users/Root%20Turing/Desktop/drivemind/Release/.drivemind/video-assets/end-card-hd.html'
fs.mkdirSync(VIDEO_DIR, { recursive: true })
fs.mkdirSync(TTS_DIR, { recursive: true })

let browser, context, page
const t0 = Date.now()
const mark = m => console.log('[t+' + Math.round((Date.now() - t0) / 1000) + 's] ' + m)
let ttsIdx = 0
const ttsEvents = []

async function injectSub() {
  await page.evaluate(() => {
    if (document.getElementById('dm-sub')) return
    const el = document.createElement('div')
    el.id = 'dm-sub'
    el.style.cssText = 'position:fixed;left:0;right:0;bottom:24px;text-align:center;z-index:99999;pointer-events:none'
    el.innerHTML = '<div id="dm-sub-t" style="display:inline-block;background:rgba(8,14,20,.9);border:1px solid #293947;border-radius:12px;padding:10px 28px;font:23px/1.5 \'Microsoft YaHei UI\',system-ui,sans-serif;color:#edf5fb"></div>'
    const chip = document.createElement('div')
    chip.id = 'dm-chip'
    chip.style.cssText = 'position:fixed;left:18px;top:14px;z-index:99999;pointer-events:none;background:rgba(8,14,20,.88);border:1px solid #293947;border-radius:18px;padding:4px 18px;font:17px/1.6 \'Microsoft YaHei UI\',sans-serif;color:#f5ce94'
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

async function main() {
  browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
  context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    recordVideo: { dir: VIDEO_DIR, size: { width: 1920, height: 1080 } },
  })
  page = await context.newPage()
  page.on('response', async response => {
    if (response.url().includes('/api/v3/speech/synthesize') && response.status() === 200) {
      try {
        const body = await response.body()
        if (body.length > 1000) {
          ttsIdx += 1
          const file = TTS_DIR + '/final-tts-' + ttsIdx + '.wav'
          fs.writeFileSync(file, body)
          ttsEvents.push({ file, atMs: Date.now() - t0, size: body.length })
          mark('captured cloud TTS ' + ttsIdx + ' (' + body.length + ' bytes)')
        }
      } catch (e) { mark('tts capture skip: ' + String(e).slice(0, 80)) }
    }
  })

  await page.goto(ORIGIN + '/')
  await page.waitForLoadState('domcontentloaded')
  await page.waitForTimeout(2200)
  await injectSub()

  // Shot 1 (0-10s): intro
  mark('S1 intro')
  await sub('S1 · 实机 · live/all10(真实模型+真实高德/百炼)', 'DriveMind V3 —— 一句话,车就懂你 · 单实例真实服务座舱 · 车辆与音乐为模拟')
  await page.waitForTimeout(10000)

  // Shot 2 (10-24s): real weather + condition
  mark('S2 real weather + condition')
  await sub('S2 · 实机 · 真实高德天气与条件控制(M2)', '「查上海的天气,如果下雨就播放音乐」→ 真实数据确定性执行')
  await send('查上海的天气，如果下雨就播放音乐')
  await page.waitForTimeout(14000)

  // Shot 3 (24-42s): real route on map
  mark('S3 real route on map')
  await sub('S3 · 实机 · 真实路线与地图联动(M2)', '「查从上海站到人民广场的驾车路线」→ 真实高德路线绘制')
  await send('查从上海站到人民广场的驾车路线')
  await page.waitForTimeout(16000)
  await page.screenshot({ path: 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots/final-hd-route.png' })

  // Shot 4 (42-58s): real POI
  mark('S4 real POI cards')
  await sub('S4 · 实机 · 真实POI搜索(M2)', '「找几个上海的加油站,然后找几家餐厅」→ 真实卡片·未返回字段如实标注')
  await send('找几个上海的加油站，然后找几家餐厅')
  await page.waitForTimeout(16000)
  await page.screenshot({ path: 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots/final-hd-poi.png' })

  // Shot 5 (58-74s): implicit semantics
  mark('S5 implicit semantics')
  await sub('S5 · 实机 · 隐式自然语言理解(M1)', '「我有点冷」→ 升温 · 「车里有点闷」→ 通风')
  await send('我有点冷')
  await page.waitForTimeout(7000)
  await send('车里有点闷')
  await page.waitForTimeout(7000)

  // Shot 6 (74-90s): cross-domain multi-task
  mark('S6 cross-domain multi-task')
  await sub('S6 · 实机 · 跨域多任务顺序执行(M2)', '「把空调温度调到24度,音量调到50,然后播放音乐」→ 三工具顺序编排')
  await send('把空调温度调到24度，音量调到50，然后播放音乐')
  await page.waitForTimeout(13000)

  // Shot 7 (90-104s): condition isolation
  mark('S7 condition isolation')
  await sub('S7 · 实机 · 条件判断与独立失败隔离(M2)', '「查北京的天气,如果下雨就开启除湿,无论如何把音量调到40」')
  await send('查北京的天气，如果下雨就开启除湿，无论如何把音量调到40')
  await page.waitForTimeout(14000)

  // Shot 8 (104-122s): relative + fast path + undo/redo (all zero-LLM)
  mark('S8 relative + fast path + undo/redo')
  await sub('S8 · 实机 · 相对控制与零LLM快路径(M3/A3)', '「再高两度」→ 模型调用 0 次 · 毫秒级')
  await send('再高两度')
  await page.waitForTimeout(4500)
  await sub('S8 · 实机 · 撤销与重做(A3)', '「撤销刚才的温度调整」→「重做」')
  await send('撤销刚才的温度调整')
  await page.waitForTimeout(4500)
  await send('重做')
  await page.waitForTimeout(5000)

  // Shot 9 (122-140s): memory recall
  mark('S9 memory recall')
  await sub('S9 · 实机 · 多轮历史记忆(M3/M6)', '「把音量调到60」→「之前调到的音量是多少」→ 轮次级精确召回')
  await send('把音量调到60')
  await page.waitForTimeout(6000)
  await send('之前调到的音量是多少')
  await page.waitForTimeout(8000)

  // Shot 10 (140-152s): UI references
  mark('S10 UI references')
  await sub('S10 · 实机 · 界面结果指代(A5)', '「找几首民谣歌」→ 列表;「第二个」→ 实际DOM顺序·本地解析·0模型')
  await send('找几首民谣歌')
  await page.waitForTimeout(11000)
  await send('第二个')
  await page.waitForTimeout(5000)

  // Shot 11 (152-168s): voice playback (cloud TTS audible + captured)
  mark('S11 voice playback')
  await sub('S11 · 实机 · 语音交互与自然播报(M5)', '点击播报 → 百炼云语音实际播放(音轨已捕获) · 停止可随时中断')
  await page.getByTestId('replay').last().click()
  await page.waitForTimeout(10000)
  await sub('S11 · 实机 · 语音交互(M5)', '「停止播报」随时中断')
  if (await page.getByTestId('stop-speak').isVisible().catch(() => false)) await page.getByTestId('stop-speak').click()
  await page.waitForTimeout(4000)

  // Shot 12 (168-182s): summary card
  mark('S12 summary')
  await page.goto(END_URL)
  await injectSub()
  await sub('S12 · 总结', '内部自测基线 · 官方阈值未知 · 一键启动:powershell scripts\\start-v3.ps1')
  await page.waitForTimeout(14000)

  await context.close()
  await browser.close()
  mark('recording done')
  fs.writeFileSync(TTS_DIR + '/final-tts-events.json', JSON.stringify({ t0OffsetMs: 0, events: ttsEvents }, null, 1))
  for (const f of fs.readdirSync(VIDEO_DIR)) console.log('  video:', f, fs.statSync(VIDEO_DIR + '/' + f).size, 'bytes')
}

main()
  .catch(e => { mark('[fail] ' + String(e?.message || e).slice(0, 400)); return browser?.close() })
  .then(() => { mark('browser closed (video flushed)') })
