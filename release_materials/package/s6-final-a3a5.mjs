// A3 browser E2E latency (send -> state reflected, wall clock, NOT backend latency_ms)
// + A5 live real-POI ordinal/attribute references (path=ui, free).
import { chromium } from '@playwright/test'
import fs from 'node:fs'

const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
await page.goto('http://127.0.0.1:' + (process.env.JUDGE_PORT || '8777') + '/')
await page.waitForTimeout(1500)

// A3: fast-path E2E wall clock (temperature reflected in the panel)
const latencies = []
for (let i = 0; i < 6; i++) {
  const before = await page.getByTestId('temperature').textContent()
  const target = before === '24°C' ? '把空调温度调到25度' : '把空调温度调到24度'
  const t0 = Date.now()
  await page.getByRole('textbox', { name: '输入指令' }).fill(target)
  await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
  await page.getByTestId('temperature').waitFor({ state: 'visible', timeout: 8000 })
  // poll until value changes from `before`
  let e2e = null
  for (let k = 0; k < 60; k++) {
    const now = await page.getByTestId('temperature').textContent()
    if (now !== before) { e2e = Date.now() - t0; break }
    await page.waitForTimeout(50)
  }
  latencies.push(e2e)
  await page.waitForTimeout(800)
}
latencies.sort((a, b) => a - b)
console.log('A3 browser E2E fast-path latencies (ms):', latencies.join(', '))
console.log('A3 mean=' + Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length) + 'ms p50=' + latencies[Math.floor(latencies.length / 2)] + 'ms max=' + latencies[latencies.length - 1] + 'ms')
console.log('(backend latency_ms for the same turns is recorded separately in the ledger; these browser wall-clock numbers include rendering)')

// A5: live real-POI references
await page.getByRole('textbox', { name: '输入指令' }).fill('找几个上海的加油站')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(15000)
const items = await page.getByRole('region', { name: '本轮结果' }).getByRole('button').allTextContents()
console.log('A5 list DOM order (' + items.length + '):')
items.forEach((t, i) => console.log('  ' + (i + 1) + '. ' + t.slice(0, 60)))

await page.getByRole('textbox', { name: '输入指令' }).fill('第一个')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(4000)
let snap = await page.evaluate(() => document.querySelector('[role="log"]').innerText.slice(-200))
console.log('A5-01 第一个 ->', snap.replace(/\n/g, ' | ').slice(0, 180))

await page.getByRole('textbox', { name: '输入指令' }).fill('最近的')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(4000)
snap = await page.evaluate(() => document.querySelector('[role="log"]').innerText.slice(-200))
console.log('A5-02 最近的 ->', snap.replace(/\n/g, ' | ').slice(0, 180))

await page.screenshot({ path: 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots/s6-final-a5-live.png' })
await browser.close()


