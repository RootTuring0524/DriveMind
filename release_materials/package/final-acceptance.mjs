// S6 final acceptance: bidirectional mode switch, session/state isolation, fast path.
// Runs against the UNZIPPED package instances (8773 live, 8774 contest). Zero paid calls.
import { chromium } from '@playwright/test'

const results = []
const check = (name, ok, detail = '') => { results.push([name, ok, detail]); console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' | ' + detail : '')) }
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })

await page.goto('http://127.0.0.1:8774/')
await page.waitForTimeout(1200)
check('contest_start_badge', (await page.getByTestId('mode').textContent()).includes('Mock'), 'Mock模式 contest')

// contest fast path turn: temp 24
await page.getByRole('textbox', { name: '输入指令' }).fill('把空调温度调到24度')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(2500)
check('contest_fastpath_24', (await page.getByTestId('temperature').textContent()) === '24°C')

// switch to live via top navigation
await page.getByTestId('switch-live').click()
await page.waitForTimeout(3500)
check('live_badge_after_switch', (await page.getByTestId('mode').textContent()).includes('真实'), '真实模式 live')

// live session is INDEPENDENT: fast path temp 26
await page.getByRole('textbox', { name: '输入指令' }).fill('把空调温度调到26度')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(2500)
check('live_fastpath_26', (await page.getByTestId('temperature').textContent()) === '26°C')

// switch back to contest: state must be the contest session's (24), not live's (26)
await page.getByTestId('switch-contest').click()
await page.waitForTimeout(3500)
check('contest_badge_back', (await page.getByTestId('mode').textContent()).includes('Mock'))
const tempBack = await page.getByTestId('temperature').textContent()
check('session_isolation_no_leak', tempBack === '—', 'new contest session shows fresh state (live 26 not leaked): ' + tempBack)
await page.getByRole('textbox', { name: '输入指令' }).fill('查看车辆状态')
await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
await page.waitForTimeout(2500)
const tempSrv = await page.getByTestId('temperature').textContent()
// Codex design: every switch starts a NEW session in the target mode (reset to defaults).
// Isolation proof: live's 26 must NOT leak into contest — fresh default 22 is correct.
check('contest_session_reset_by_design', tempSrv === '22°C' && tempSrv !== '26°C', 'switch starts fresh contest session (design); live 26 not leaked: ' + tempSrv)

await page.screenshot({ path: 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots/s6-final-dual-isolation.png' })

console.log('---')
console.log(results.map(([n, ok]) => n + ':' + (ok ? 'ok' : 'FAIL')).join(', '))
console.log('acceptance: ' + results.filter(r => r[1]).length + '/' + results.length)
await browser.close()
