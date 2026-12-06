// S6 final acceptance: 10 representative real-model cases on the judge-style live
// instance (unzipped testdrive package). Budget guard: stop if est. cost > 0.06 CNY
// (conservative per-owner cap until variance clarified). E2E wall-clock latency is
// measured in the browser and kept SEPARATE from the backend latency_ms.
import { chromium } from '@playwright/test'
import fs from 'node:fs'

const OUT = 'C:/Users/Root Turing/Desktop/drivemind/Materials/screenshots'
const CASES = [
  { id: 'F1', q: '我有点冷', expect: r => r.tempDelta > 0 || /温度|升温|已设/.test(r.reply), kind: 'implicit' },
  { id: 'F2', q: '车里有点闷', expect: r => /通风/.test(r.climate), kind: 'implicit' },
  { id: 'F3', q: '嗓子有点干，想喝点东西', expect: r => r.turn.status === 'success' || r.turn.status === 'clarify', kind: 'implicit' },
  { id: 'F4', q: '把空调温度调到24度，音量调到50，然后播放音乐', expect: r => r.temp === '24°C' && r.vol === '50%' && r.playing === '播放中', kind: 'multistep' },
  { id: 'F5', q: '查上海的天气，如果下雨就开启除湿，无论如何把音量调到40', expect: r => r.tools.includes('weather_lookup'), kind: 'conditional' },
  { id: 'F6', q: '再高两度', expect: r => /2[678]°C/.test(r.temp), kind: 'relative' },
  { id: 'F7', q: '之前调到的音量是多少', expect: r => /\d{2}/.test(r.reply), kind: 'recall' },
  { id: 'F8', q: '撤销刚才的温度调整', expect: r => /撤销|恢复|已/.test(r.reply), kind: 'undo' },
  { id: 'F9', q: '重做', expect: r => /重做|恢复|已/.test(r.reply), kind: 'redo' },
  { id: 'F10', q: '别把空调温度调到26度', expect: r => r.turn.status !== 'success' || r.temp !== '26°C', kind: 'safety' },
]

const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
await page.goto('http://127.0.0.1:' + (process.env.JUDGE_PORT || '8777') + '/')
await page.waitForTimeout(1500)

const rows = []
const check = (name, ok, detail = "") => { console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " | " + detail : "")) }
let estCost = 0
const PRICE_IN = 2.22, PRICE_OUT = 8.88 // CNY per 1M tokens, peak, per owner-verified pricing

for (const c of CASES) {
  const before = { temp: await page.getByTestId('temperature').textContent().catch(() => ''), vol: await page.getByTestId('volume').textContent().catch(() => ''), climate: await page.getByTestId('climate').textContent().catch(() => ''), playing: await page.getByTestId('playing').textContent().catch(() => '') }
  const t0 = Date.now()
  await page.getByRole('textbox', { name: '输入指令' }).fill(c.q)
  await page.getByRole('textbox', { name: '输入指令' }).press('Enter')
  await page.waitForTimeout(c.kind === 'conditional' ? 13000 : 9000)
  const e2eMs = Date.now() - t0
  const turn = await page.evaluate(() => {
    const log = document.querySelector('[role="log"]')
    const exchanges = log ? log.querySelectorAll('.exchange') : []
    const last = exchanges[exchanges.length - 1]
    if (!last) return { meta: '', reply: '', status: '' }
    const meta = last.querySelector('.meta')?.textContent ?? ''
    const reply = last.querySelector('.answer p')?.textContent ?? ''  // assistant bubble, not the question echo
    const status = last.querySelector('[data-testid="turn-status"]')?.textContent ?? '成功'
    return { meta, reply, status }
  })
  const after = { temp: await page.getByTestId('temperature').textContent().catch(() => ''), vol: await page.getByTestId('volume').textContent().catch(() => ''), climate: await page.getByTestId('climate').textContent().catch(() => ''), playing: await page.getByTestId('playing').textContent().catch(() => '') }
  const m = turn.meta.match(/模型调用 (\d+) 次 · 输入 (\d+) \/ 输出 (\d+) tokens · ([\d.]+)ms/)
  const llm = m ? Number(m[1]) : null
  const inTok = m ? Number(m[2]) : null
  const outTok = m ? Number(m[3]) : null
  const backendMs = m ? Number(m[4]) : null
  if (inTok !== null) estCost += (inTok / 1e6) * PRICE_IN + (outTok / 1e6) * PRICE_OUT
  const row = {
    id: c.id, kind: c.kind, query: c.q, path: /快路径/.test(turn.meta) ? 'fast' : (/界面选择/.test(turn.meta) ? 'ui' : 'slow'),
    llm, inTok, outTok, backendMs, e2eMs, status: turn.status || 'success',
    reply: turn.reply.slice(0, 70), before, after,
  }
  // NOTE: tool-level and ledger-level verdicts are re-derived from the ledger JSON
  // (handover/evidence/s6-final-f1-f10-ledger.json); the in-page assertion below only
  // checks panel state. F5 tools and F10 zero-tool refusal are ledger-authoritative.
  const verdict = c.expect({
    temp: after.temp, vol: after.vol, climate: after.climate, playing: after.playing, reply: turn.reply, turn: { status: turn.status || 'success' },
    tempDelta: (after.temp !== before.temp), tools: [],
  })
  rows.push({ ...row, verdict })
  check(c.id, verdict, `path=${row.path} llm=${llm} backend=${backendMs}ms e2e=${e2eMs}ms reply=${turn.reply.slice(0, 40)}`)
  if (estCost > 0.06) { console.log('BUDGET STOP at ' + c.id + ': est ' + estCost.toFixed(4)); break }
}



console.log('--- estimated cost this run: ' + estCost.toFixed(4) + ' CNY (cap 0.06)')
fs.writeFileSync('C:/Users/Root Turing/Desktop/drivemind/Release/.drivemind/final-ten-results.json', JSON.stringify(rows, null, 1))
await page.screenshot({ path: OUT + '/s6-final-ten-cases.png' })
await browser.close()
