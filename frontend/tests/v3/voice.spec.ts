/** Voice flows. The /api/v3/speech/transcribe and /api/v3/speech/synthesize responses
 * here are TEST STAND-INS for the Codex/DSH endpoints that are not deployed on this
 * branch; the final turn still runs against the real product API. */
import { expect, test } from '@playwright/test'

/** Stand-in audio payload (3s of silence), not real synthesized speech. */
function silentWav(): Buffer {
  const sampleRate = 8000
  const dataSize = sampleRate * 3 * 2
  const buffer = Buffer.alloc(44 + dataSize)
  buffer.write('RIFF', 0)
  buffer.writeUInt32LE(36 + dataSize, 4)
  buffer.write('WAVE', 8)
  buffer.write('fmt ', 12)
  buffer.writeUInt32LE(16, 16)
  buffer.writeUInt16LE(1, 20)
  buffer.writeUInt16LE(1, 22)
  buffer.writeUInt32LE(sampleRate, 24)
  buffer.writeUInt32LE(sampleRate * 2, 28)
  buffer.writeUInt16LE(2, 32)
  buffer.writeUInt16LE(16, 34)
  buffer.write('data', 36)
  buffer.writeUInt32LE(dataSize, 40)
  return buffer
}

const WAV_STAND_IN = silentWav()

test('mic recording uploads to cloud ASR stand-in and submits the transcript', async ({ page }) => {
  const asrRequests: { contentType: string | null }[] = []
  await page.route('**/api/v3/speech/transcribe', async route => {
    const request = route.request()
    asrRequests.push({ contentType: request.headers()['content-type'] ?? null })
    await route.fulfill({ json: { status: 'ok', provider: 'bailian', transcript: '把空调温度调到24度' } })
  })

  await page.goto('/')
  const mic = page.getByTestId('mic')
  await expect(mic).toBeEnabled()
  await mic.click() // start recording on the fake device
  await expect(mic).toHaveClass(/recording/)
  await mic.click() // stop and upload

  await expect(page.getByTestId('temperature')).toHaveText('24°C', { timeout: 10000 })
  expect(asrRequests).toHaveLength(1)
  expect(asrRequests[0].contentType).toContain('multipart/form-data')
  await expect(page.getByTestId('notice')).toHaveCount(0)
})

test('empty cloud ASR shows no-speech notice and allows immediate retry without browser fallback', async ({ page }) => {
  let attempts = 0
  await page.route('**/api/v3/speech/transcribe', async route => {
    attempts += 1
    if (attempts === 1) {
      await route.fulfill({
        status: 503,
        headers: { 'X-Speech-Reason': 'no_speech' },
        json: { status: 'unavailable', provider: 'bailian', reason: 'service_unavailable' },
      })
    } else {
      await route.fulfill({ json: { status: 'ok', provider: 'bailian', transcript: '把空调温度调到24度' } })
    }
  })

  await page.goto('/')
  const mic = page.getByTestId('mic')
  await expect(mic).toBeEnabled()
  await mic.click()
  await expect(mic).toHaveClass(/recording/)
  await mic.click()

  await expect(page.getByTestId('notice')).toContainText('未识别到有效语音')
  await expect(page.getByTestId('notice')).not.toContainText('浏览器引擎')
  // No local backoff / hung browser recognition: the cloud control is usable now.
  await expect(mic).toBeEnabled()
  await expect(mic).not.toContainText('识别中')

  await mic.click()
  await expect(mic).toHaveClass(/recording/)
  await mic.click()
  await expect(page.getByTestId('temperature')).toHaveText('24°C', { timeout: 10000 })
  expect(attempts).toBe(2)
})

test('cloud TTS stand-in plays and 停止播报 stops it', async ({ page }) => {
  const synthesizeBodies: string[] = []
  await page.route('**/api/v3/speech/synthesize', async route => {
    synthesizeBodies.push(String(route.request().postDataJSON()?.text ?? ''))
    await route.fulfill({ body: WAV_STAND_IN, contentType: 'audio/wav' })
  })

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查看车辆状态')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('temperature')).not.toHaveText('—')

  await page.getByTestId('replay').last().click()
  await expect(page.getByTestId('stop-speak')).toBeVisible()
  expect(synthesizeBodies.length).toBeGreaterThan(0)
  expect(synthesizeBodies[0]).not.toMatch(/[{}#*`]/) // speech text stays colloquial (M5)

  await page.getByTestId('stop-speak').click()
  await expect(page.getByTestId('stop-speak')).toHaveCount(0)
})

test('unavailable cloud TTS falls back to browser speech with an explicit label', async ({ page }) => {
  await page.route('**/api/v3/speech/synthesize', route =>
    route.fulfill({ status: 503, json: { status: 'unavailable', provider: 'bailian', reason: 'not_configured' } }))

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查看车辆状态')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('temperature')).not.toHaveText('—')

  await page.getByTestId('replay').last().click()
  await expect(page.getByText('播报：浏览器')).toBeVisible() // engine label stays honest
})
