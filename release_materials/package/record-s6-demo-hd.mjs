// S6 HD demo recording (1920x1080): dual-mode showcase. One continuous take.
// Paid budget: ~12 contest/live DeepSeek turns (<=0.4 CNY cap declared; balance checked).
// Cloud TTS audio bytes are captured from the live instance's own synthesize response
// (the exact audio the system plays) and saved for the audio mix.
import { chromium } from '@playwright/test'
import fs from 'node:fs'

const LIVE = 'http://127.0.0.1:8773'
const MOCK = 'http://127.0.0.1:8774'
const VIDEO_DIR = 'C:/Users/Root Turing/Desktop/drivemind/Materials/demo-video/raw-hd'
const TTS_DIR = 'C:/Users/Root Turing/Desktop/drivemind/Materials/demo-video/tts-captured'
const REPLAY_URL = 'file:///C:/Users/Root%20Turing/Desktop/drivemind/Release/.drivemind/video-assets/m6-curve.html'
const END_URL = 'file:///C:/Users/Root%20Turing/Desktop/drivemind/Release/.drivemind/video-assets/end-card-hd.html'
fs.mkdirSync(VIDEO_DIR, { recursive: true })
fs.mkdirSync(TTS_DIR, { recursive: true })

let browser, context, page
const t0 = Date.now()
const mark = m => console.log('[t+' + Math.round((Date.now() - t0) / 1000) + 's] ' + m)
let ttsCaptureIndex = 0
const ttsEvents = [] // {file, atMs}

async function injectSub() {
  await page.evaluate(() => {
    if (document.getElementById('dm-sub')) return
    const el = document.createElement('div')
    el.id = 'dm-sub'
    el.style.cssText = 'position:fixed;left:0;right:0;bottom:22px;text-align:center;z-index:99999;pointer-events:none'
    el.innerHTML = '<div id="dm-sub-t" style="display:inline-block;background:rgba(8,14,20,.88);border:1px solid #293947;border-radius:12px;padding:10px 26px;font:22px/1.5 \'Microsoft YaHei UI\',system-ui,sans-serif;color:#edf5fb"></div>'
    const chip = document.createElement('div')
    chip.id = 'dm-chip'
    chip.style.cssText = 'position:fixed;left:18px;top:14px;z-index:99999;pointer-events:none;background:rgba(8,14,20,.85);border:1px solid #293947;border-radius:18px;padding:4px 16px;font:16px/1.6 \'Microsoft YaHei UI\',sans-serif;color:#f5ce94'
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
  await page.waitForLoadState('domcontentloaded')
  await page.waitForTimeout(1500)
  await injectSub()
}

async function main() {
  browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
  context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    recordVideo: { dir: VIDEO_DIR, size: { width: 1920, height: 1080 } },
  })
  page = await context.newPage()

  // Capture the live instance's cloud TTS bytes (actual system playback audio).
  page.on('response', async response => {
    if (response.url().includes('/api/v3/speech/synthesize') && response.status() === 200) {
      try {
        const body = await response.body()
        ttsCaptureIndex += 1
        const file = TTS_DIR + '/tts-' + ttsCaptureIndex + '.wav'
        fs.writeFileSync(file, body)
        ttsEvents.push({ file, atMs: Date.now() - t0 })
        mark('captured cloud TTS audio -> ' + file + ' (' + body.length + ' bytes)')
      } catch (e) { mark('tts capture failed: ' + String(e).slice(0, 120)) }
    }
  })

  // ---- S1: Mock page (contest) with dual-mode switch UI, 0-16s
  await page.goto(MOCK + '/')
  await gotoCockpit()
  mark('S1 dual-mode selection UI')
  await sub('S1 · 实机 · 双模式选择(Mock模式 · contest)', '本视频主要展示真实服务联调效果;正式量化评测采用真实大模型+Mock业务(内部基线)')
  await page.waitForTimeout(15000)
  await sub('S1 · 实机 · 双模式选择', '点击「真实模式」切换到 live 实例(真实高德+百炼云语音)')
  await page.waitForTimeout(3000)

  // ---- S2: switch to live, 16-22s
  mark('S2 switch to live')
  await page.getByTestId('switch-live').click()
  await page.waitForTimeout(4000)
  await gotoCockpit()
  const liveBadge = await page.getByTestId('mode').textContent()
  mark('live badge=' + liveBadge)
  await sub('S2 · 实机 · 真实模式(live)', '真实模式已确认 · 真实高德地图加载 · 会话/状态/账本独立')
  await page.waitForTimeout(5000)

  // ---- S3: real map + weather condition + route, 24-48s
  mark('S3 live weather condition')
  await sub('S3 · 实机 · 真实模式 · 天气与条件(M2)', '「查上海的天气,如果下雨就播放音乐」(真实高德天气)')
  await send('查上海的天气，如果下雨就播放音乐')
  await page.waitForTimeout(12000)
  await sub('S3 · 实机 · 真实模式 · 路线规划与地图联动(M2)', '「查一下从上海站到人民广场的驾车路线」→ 真实路线绘上地图')
  await send('查一下从上海站到人民广场的驾车路线')
  await page.waitForTimeout(14000)
  await sub('S3 · 实机 · 真实模式', '真实路线已绘制(截图与卡片来源标签见「实时服务」)')
  await page.waitForTimeout(5000)
  await page.screenshot({ path: 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots/s6-hd-live-route.png' })

  // ---- S4: real dining/charging/fuel, 48-72s
  mark('S4 live poi domains')
  await sub('S4 · 实机 · 真实模式 · 附近查询(M2)', '「找几个上海的加油站,再找几家餐厅」→ 真实 POI + 结构化卡片')
  await send('找几个上海的加油站，然后找几家餐厅')
  await page.waitForTimeout(15000)
  await sub('S4 · 实机 · 真实模式 · 充电站(M2)', '「在上海找几个附近的充电站」→ 高德实时数据 · 未返回字段如实标注')
  await send('在上海找几个附近的充电站')
  await page.waitForTimeout(13000)
  await page.screenshot({ path: 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots/s6-hd-live-poi.png' })

  // ---- S5: cloud TTS audible + ASR history, 72-100s
  mark('S5 live cloud TTS')
  await sub('S5 · 实机 · 云语音播报(M5)', '点击播报 → 百炼云语音合成(音频为系统实际播放内容,已录制)')
  await page.getByTestId('replay').last().click()
  await page.waitForTimeout(9000)
  await sub('S5 · 实机 · 云语音播报(M5)', '「停止播报」随时中断')
  if (await page.getByTestId('stop-speak').isVisible().catch(() => false)) await page.getByTestId('stop-speak').click()
  await page.waitForTimeout(2500)
  await sub('S5 · 历史实测 · 真实语音识别(S4归档)', '负责人亲自录音「空调调到24。」→ 云Paraformer转写 → 快路径执行(账本 input_source=transcript)')
  await page.waitForTimeout(9000)

  // ---- S6: cross-domain planning + fast path + undo/redo, 100-125s
  mark('S6 live cross-domain + fast path')
  await sub('S6 · 实机 · 跨域规划(M2)', '「查北京的天气,然后播放音乐」· 一次规划·顺序执行')
  await send('查北京的天气，然后播放音乐')
  await page.waitForTimeout(12000)
  await sub('S6 · 实机 · 零LLM快路径(M3/A3)', '「再高两度」→ 模型调用 0 次 · 毫秒级')
  await send('再高两度')
  await page.waitForTimeout(5000)
  await sub('S6 · 实机 · 撤销与恢复(A3)', '「撤销刚才的温度调整」→「重做」')
  await send('撤销刚才的温度调整')
  await page.waitForTimeout(5000)
  await send('重做')
  await page.waitForTimeout(5000)

  // ---- S7: switch back to Mock (contest) + replay, 125-155s
  mark('S7 switch back to contest')
  await page.getByTestId('switch-contest').click()
  await page.waitForTimeout(4000)
  await gotoCockpit()
  const contestBadge = await page.getByTestId('mode').textContent()
  mark('contest badge=' + contestBadge)
  await sub('S7 · 实机 · 切回 Mock 模式(contest)', '同一应用·独立会话与账本·真实大模型+Mock业务')
  await page.waitForTimeout(6000)
  await page.goto(REPLAY_URL)
  await injectSub()
  await sub('S7 · 离线回放 · 真实归档曲线(M6/A1)', '30轮上下文成本:第29轮 1289,较基线 4521 降 71.49% · 记忆探针 10/10 · 工具选择 50/50(内部基线)')
  await page.waitForTimeout(18000)

  // ---- S8: UI references + ten domains + summary, 155-180s
  await page.goto(MOCK + '/')
  await gotoCockpit()
  mark('S8 references + summary')
  await sub('S8 · 实机 · 界面指代(A5)', '「找几首民谣歌」→ 列表;「第二个」→ 本地解析 0 模型')
  await send('找几首民谣歌')
  await page.waitForTimeout(11000)
  await send('第二个')
  await page.waitForTimeout(5000)
  await sub('S8 · 实机 · 界面指代(A5)', '失效引用 → 系统澄清,不臆测执行 · A5 10/10(内部)')
  await send('就这个')
  await page.waitForTimeout(5000)
  await page.goto(END_URL)
  await injectSub()
  await sub('S8 · 总结', '内部自测基线 · 官方阈值未知 · 一键启动:powershell scripts\\start-v3-dual.ps1')
  await page.waitForTimeout(14000)

  await context.close()
  await browser.close()
  mark('recording done')
  fs.writeFileSync(TTS_DIR + '/tts-events.json', JSON.stringify(ttsEvents, null, 1))
  for (const f of fs.readdirSync(VIDEO_DIR)) console.log('  video:', f, fs.statSync(VIDEO_DIR + '/' + f).size, 'bytes')
}

main()
  .catch(e => { mark('[fail] ' + String(e?.message || e).slice(0, 400)); return browser?.close() })
  .then(() => { mark('browser closed (video flushed)') })
