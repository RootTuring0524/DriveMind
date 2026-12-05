/** WAV recording regressions (D-006). The browser must capture real 16kHz mono PCM16
 * WAV, upload it with the correct MIME/filename, support cancel with device release,
 * and never upload silence. Transcribe responses here are stand-ins; the follow-up
 * turn runs against the real product API. */
import { expect, test } from '@playwright/test'

/** Wraps getUserMedia so tests can assert real device release. */
const TRACK_HOOK = `
  window.__micTracks = [];
  const origGetUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = async constraints => {
    const stream = await origGetUserMedia(constraints);
    window.__micTracks.push(...stream.getTracks());
    return stream;
  };
`

test('mic uploads a valid 16kHz mono PCM16 WAV named input.wav', async ({ page }) => {
  let upload: { contentType: string | null; body: Buffer } | null = null
  await page.route('**/api/v3/speech/transcribe', async route => {
    upload = { contentType: route.request().headers()['content-type'] ?? null, body: route.request().postDataBuffer()! }
    await route.fulfill({ json: { status: 'ok', provider: 'bailian', transcript: '把空调温度调到24度' } })
  })
  await page.addInitScript(TRACK_HOOK)

  await page.goto('/')
  const mic = page.getByTestId('mic')
  await mic.click()
  await expect(mic).toHaveClass(/recording/)
  await page.waitForTimeout(400) // let the fake device produce a few frames
  await mic.click()

  await expect(page.getByTestId('temperature')).toHaveText('24°C', { timeout: 10000 })
  expect(upload).not.toBeNull()
  expect(upload!.contentType).toContain('multipart/form-data')

  const body = upload!.body
  expect(body.indexOf(Buffer.from('input.wav'))).toBeGreaterThan(-1) // filename
  expect(body.indexOf(Buffer.from('Content-Type: audio/wav'))).toBeGreaterThan(-1) // part MIME

  const riff = body.indexOf(Buffer.from('RIFF'))
  expect(riff).toBeGreaterThan(-1)
  expect(body.subarray(riff + 8, riff + 12).toString('ascii')).toBe('WAVE')
  expect(body.subarray(riff + 12, riff + 16).toString('ascii')).toBe('fmt ')
  expect(body.readUInt16LE(riff + 20)).toBe(1) // PCM (uncompressed)
  expect(body.readUInt16LE(riff + 22)).toBe(1) // mono
  expect(body.readUInt32LE(riff + 24)).toBe(16000) // sample rate
  expect(body.readUInt32LE(riff + 28)).toBe(32000) // byte rate = 16000 * 2
  expect(body.readUInt16LE(riff + 32)).toBe(2) // block align
  expect(body.readUInt16LE(riff + 34)).toBe(16) // PCM16
  expect(body.subarray(riff + 36, riff + 40).toString('ascii')).toBe('data')
  const dataSize = body.readUInt32LE(riff + 40)
  expect(dataSize).toBeGreaterThan(0)
  expect(body.length).toBeGreaterThan(riff + 44 + dataSize)
})

test('cancel stops capture, releases the microphone and uploads nothing', async ({ page }) => {
  const uploads: string[] = []
  await page.route('**/api/v3/speech/transcribe', route => {
    uploads.push('transcribe')
    return route.fulfill({ json: { status: 'ok', provider: 'bailian', transcript: '不应到达' } })
  })
  await page.addInitScript(TRACK_HOOK)

  await page.goto('/')
  const mic = page.getByTestId('mic')
  await mic.click()
  await expect(mic).toHaveClass(/recording/)
  await expect(page.getByTestId('mic-cancel')).toBeVisible()

  await page.getByTestId('mic-cancel').click()
  await expect(page.getByTestId('mic-cancel')).toHaveCount(0)
  await expect(mic).not.toHaveClass(/recording/)
  await expect(mic).toBeEnabled()

  const states = await page.evaluate(() => (window.__micTracks ?? []).map(track => track.readyState))
  expect(states.length).toBeGreaterThan(0)
  expect(states.every(state => state === 'ended')).toBe(true) // device released

  await page.waitForTimeout(600)
  expect(uploads).toHaveLength(0) // cancelled audio never leaves the page
})

test('a successful upload also releases the microphone afterwards', async ({ page }) => {
  await page.route('**/api/v3/speech/transcribe', route =>
    route.fulfill({ json: { status: 'ok', provider: 'bailian', transcript: '查看车辆状态' } }))
  await page.addInitScript(TRACK_HOOK)

  await page.goto('/')
  const mic = page.getByTestId('mic')
  await mic.click()
  await expect(mic).toHaveClass(/recording/)
  await page.waitForTimeout(300)
  await mic.click()
  await expect(page.getByTestId('temperature')).not.toHaveText('—', { timeout: 10000 })
  await page.waitForTimeout(400)

  const states = await page.evaluate(() => (window.__micTracks ?? []).map(track => track.readyState))
  expect(states.every(state => state === 'ended')).toBe(true)
})
