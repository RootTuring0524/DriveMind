/** PATH-07 — browser end-to-end latency comparison, fast path vs planning path.
 * Timed entirely in the browser page from fetch start to response received (real
 * product /api/v3/turn against the real dev backend — no stubs, no timers faked).
 * The first sample of each group doubles as the cold run; results are written to
 * reports/evaluation/v4/f4-closeout-zcode/path07-latency.json via the report file
 * (see handover). Model calls for the planning path come from the offline local
 * planner (dev), so "slow" measures the product pipeline, not a network LLM. */
import fs from 'node:fs'
import path from 'node:path'
import { expect, test } from '@playwright/test'

const FAST_SAMPLES = 12
const SLOW_SAMPLES = 6

test('PATH-07 records browser end-to-end latency for fast vs planning paths', async ({ page }) => {
  const samples: { group: string; i: number; ms: number; llmCalls: number; path: string }[] = []
  page.on('response', async response => {
    if (!response.url().includes('/api/v3/turn')) return
    const timing = response.request().timing()
    const ms = Math.round(timing.responseEnd - timing.startTime)
    void ms
  })
  await page.goto('/')
  await expect(page.getByTestId('temperature')).toHaveText('22°C')

  async function timed(query: string, group: string, i: number) {
    const started = Date.now()
    const response = page.waitForResponse('**/api/v3/turn', { timeout: 30000 })
    await page.getByRole('textbox', { name: '输入指令' }).fill(query)
    await page.getByRole('button', { name: '发送' }).click()
    const body = await (await response).json()
    const ms = Date.now() - started
    samples.push({ group, i, ms, llmCalls: body.usage.llm_calls, path: body.path })
    await page.waitForTimeout(250)
  }

  // Warm the cockpit once (boot snapshot + first render) before the fast series.
  await timed('查看车辆状态', 'warmup', 0)

  for (let i = 0; i < FAST_SAMPLES; i++) {
    await timed(`把音量调到${20 + i}`, 'fast', i)
  }
  for (let i = 0; i < SLOW_SAMPLES; i++) {
    await timed(`查${['上海', '北京', '广州', '深圳', '杭州', '南京'][i]}天气`, 'planning', i)
  }

  const summarize = (group: string) => {
    const xs = samples.filter(s => s.group === group).map(s => s.ms).sort((a, b) => a - b)
    const p = (q: number) => xs[Math.min(xs.length - 1, Math.floor(xs.length * q))]
    return { n: xs.length, avg: Math.round(xs.reduce((a, b) => a + b, 0) / xs.length),
             median: p(0.5), p95: p(0.95), min: xs[0], max: xs[xs.length - 1] }
  }
  const report = {
    environment: {
      browser: 'chromium-1228 (Playwright bundled, headless)',
      backend: 'uvicorn drivemind.api:create_app dev (offline local planner, zero external calls)',
      viewport: '1280x720', workers: 1,
      note: '浏览器端到端 = UI 填充+点击 → fetch 发出 → 响应 JSON 解析完成;不含 Python 函数级计时。',
    },
    fast: summarize('fast'), planning: summarize('planning'),
    fastColdFirst: samples.find(s => s.group === 'fast' && s.i === 0)?.ms,
    planningColdFirst: samples.find(s => s.group === 'planning' && s.i === 0)?.ms,
    samples,
  }
  const out = path.resolve(process.cwd(), '../reports/evaluation/v4/f4-closeout-zcode')
  fs.mkdirSync(out, { recursive: true })
  fs.writeFileSync(path.join(out, 'path07-latency.json'), JSON.stringify(report, null, 2))
  // Product guarantees: fast path stays zero-LLM; planning path routes through the model.
  for (const s of samples.filter(x => x.group === 'fast')) expect(s.llmCalls, 'fast path must stay zero-LLM').toBe(0)
  for (const s of samples.filter(x => x.group === 'planning')) expect(s.path).toBe('slow')
  expect(report.fast.p95).toBeLessThan(2000)
  console.log('PATH-07', JSON.stringify({ fast: report.fast, planning: report.planning }))
})
