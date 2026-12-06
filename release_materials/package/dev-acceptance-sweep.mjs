// S6 Windows dev-mode acceptance sweep (zero paid calls). Screenshots to Materials.
import { chromium } from '@playwright/test'

const ORIGIN = 'http://127.0.0.1:8773'
const OUT = 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots'
const results = []
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })

const check = (name, ok, detail = '') => { results.push([name, ok, detail]); console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' | ' + detail : '')) }
const send = async q => {
  await page.getByRole('textbox', { name: '输入指令' }).fill(q)
  await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
}
const wait = ms => page.waitForTimeout(ms)

await page.goto(ORIGIN + '/')
await page.waitForLoadState('domcontentloaded')
await page.waitForTimeout(1200)
check('health_page', await page.getByTestId('mode').textContent() === '本地模拟', 'mode badge')
check('voice_available', typeof (await page.evaluate(() => window.speechSynthesis?.speak === 'function' && !!window.speechSynthesis)),
  'speechSynthesis present; mic button=' + (await page.getByTestId('mic').count()))

await send('把主驾空调调到24度'); await wait(2500)
check('fast_path', (await page.getByTestId('temperature').textContent()) === '24°C')
const meta1 = await page.locator('.meta').first().textContent()
check('fast_zero_llm', meta1.includes('模型调用 0 次'), meta1.trim())

await send('再高两度'); await wait(2000)
check('relative', (await page.getByTestId('temperature').textContent()) === '26°C')

await send('查上海的天气，如果下雨就播放音乐'); await wait(3000)
check('condition', (await page.getByTestId('playing').textContent()) === '播放中')
const cardText = await page.getByRole('region', { name: '本轮结果' }).first().innerText()
check('structured_cards', cardText.includes('模拟数据') && !cardText.includes('"data"') && !cardText.includes('usage'), 'source label, no raw JSON')

await send('把音量调到55'); await wait(2000)
await send('查看车辆状态'); await wait(2500)
await send('暂停音乐'); await wait(2000)
await send('之前调到的音量是多少'); await wait(2500)
const snap = await page.evaluate(() => document.querySelector('[role="log"]').innerText.slice(-260))
check('history_reference', snap.includes('55'), snap.replace(/\n/g, ' | ').slice(0, 150))

await send('帮我查'); await wait(2500)
check('error_feedback_clarify', (await page.evaluate(() => document.querySelector('[role="log"]').innerText.slice(-120))).includes('请明确'), 'clarify, no fabrication')

await page.screenshot({ path: OUT + '/s6-dev-acceptance.png' })
console.log('---')
console.log(results.map(([n, ok]) => n + ':' + (ok ? 'ok' : 'FAIL')).join(', '))
console.log('sweep: ' + results.filter(r => r[1]).length + '/' + results.length)
await browser.close()
