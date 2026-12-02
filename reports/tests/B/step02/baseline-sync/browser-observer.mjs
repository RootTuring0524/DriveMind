import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { createInterface } from 'node:readline'

const require = createRequire(resolve('frontend/package.json'))
const { chromium } = require('@playwright/test')
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || '/usr/bin/chromium',
  args: ['--autoplay-policy=no-user-gesture-required'],
})
try {
  const page = await browser.newPage()
  await page.evaluate(() => { window.probeAudio = new Audio() })
  for await (const line of createInterface({ input: process.stdin })) {
    const command = JSON.parse(line)
    const observation = await page.evaluate(async ({ action, clip }) => {
      const audio = window.probeAudio
      const eventName = action === 'load' ? 'loadeddata' : 'playing'
      const event = new Promise((resolve, reject) => {
        audio.addEventListener(eventName, resolve, { once: true })
        audio.addEventListener('error', () => reject(new Error('Browser audio error')), { once: true })
      })
      if (action === 'load') audio.src = 'data:audio/wav;base64,' + clip
      else await audio.play()
      const observed = await event
      return {
        event: observed.type,
        trusted: observed.isTrusted,
        timestamp: new Date().toISOString(),
        position_ms: Math.floor(audio.currentTime * 1000),
      }
    }, command)
    assert.ok(observation.trusted)
    console.log(JSON.stringify(observation))
  }
} finally {
  await browser.close()
}
