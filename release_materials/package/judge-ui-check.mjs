// Judge-style UI check on the final correction candidate (live/all10, port 8777).
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
const require = createRequire(new URL('../../frontend/package.json', import.meta.url))
const { chromium } = require('@playwright/test')
const out = path.resolve(process.env.JUDGE_OUTPUT_DIR || fileURLToPath(new URL('../../.drivemind/judge-evidence', import.meta.url)))
fs.mkdirSync(out, { recursive: true })

const results = []
const check = (name, ok, detail = '') => { results.push([name, ok, detail]); console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' | ' + detail : '')) }
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })

await page.goto('http://127.0.0.1:' + (process.env.JUDGE_PORT || '8777') + '/')
await page.waitForTimeout(1500)
check('mode_badge_live', (await page.getByTestId('mode').textContent()).includes('live'), await page.getByTestId('mode').textContent())
check('ui_no_dual_entry', (await page.getByTestId('switch-live').count()) === 0 && (await page.getByTestId('switch-contest').count()) === 0, 'single-instance UI, no dual switch buttons')
check('voice_available', (await page.evaluate(() => typeof window.speechSynthesis?.speak === 'function')) === true && await page.getByTestId('mic').count() === 1, 'TTS + mic present')

// zero-paid fast path through the UI
await page.getByRole('textbox', { name: '输入指令' }).fill('把空调温度调到24度')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(3000)
check('fastpath_24', (await page.getByTestId('temperature').textContent()) === '24°C')
const meta = await page.locator('.meta').last().textContent()
check('fastpath_zero_llm', meta.includes('模型调用 0 次'), meta.trim())

await page.screenshot({ path: path.join(out, 'judge-live-ui.png') })
console.log('---')
console.log(results.map(([n, ok]) => n + ':' + (ok ? 'ok' : 'FAIL')).join(', '))
console.log('judge UI check: ' + results.filter(r => r[1]).length + '/' + results.length)
await browser.close()
if (results.some(r => !r[1])) process.exitCode = 1
