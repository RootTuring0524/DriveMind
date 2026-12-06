import { chromium } from '@playwright/test'
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
await page.goto('http://127.0.0.1:8773/')
await page.waitForTimeout(1000)
const send = async q => { await page.getByRole('textbox', { name: '输入指令' }).fill(q); await page.getByRole('textbox', { name: '输入指令' }).press('Enter') }
await send('把音量调到42'); await page.waitForTimeout(2000)
await send('暂停音乐'); await page.waitForTimeout(2000)
await send('查看车辆状态'); await page.waitForTimeout(2000)
await send('之前调到的音量是多少'); await page.waitForTimeout(2500)
const log = await page.evaluate(() => document.querySelector('[role="log"]').innerText.slice(-240))
console.log(log.replace(/\n/g, ' | '))
await browser.close()
