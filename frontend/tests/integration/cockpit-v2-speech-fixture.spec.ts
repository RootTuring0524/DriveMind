import { expect, test } from '@playwright/test'

test.use({ launchOptions: {
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
  args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'],
} })

test('captures browser audio bytes and sends edited fixture transcription through v2 Runtime', async ({ page }) => {
  let received = false
  await page.route('**/api/v2/speech/transcriptions', async route => {
    const bytes = route.request().postDataBuffer()!
    const metadata = bytes.toString('utf8')
    const session = metadata.match(/"session_id":"([\w-]+)"/)?.[1]
    const recording = metadata.match(/"recording_id":"([\w-]+)"/)?.[1]
    const start = bytes.indexOf(Buffer.from([0x1a, 0x45, 0xdf, 0xa3]))
    const end = bytes.indexOf('\r\n--', start)
    const declared = Number(metadata.match(/"size_bytes":(\d+)/)?.[1])
    expect(start).toBeGreaterThanOrEqual(0)
    expect(declared).toBeGreaterThan(0)
    expect(end - start).toBe(declared)
    expect(metadata).toContain('audio/webm')
    expect(session && recording).toBeTruthy()
    received = true
    await route.fulfill({ json: {
      type: 'speech_transcript', session_id: session, recording_id: recording, sequence: 0,
      timestamp: new Date().toISOString(), status: 'low_confidence', text: '将主驾驶空调调到25度',
      confidence: 0.4, error: null,
    } })
  })
  await page.goto('/v2')
  await page.getByRole('button', { name: '录音', exact: true }).click()
  await expect(page.getByText('录音中 · 最长 30 秒')).toBeVisible()
  // Allow several packets from the virtual input before finalizing the recording.
  await page.waitForTimeout(400)
  await page.getByRole('button', { name: '完成录音' }).click()
  await expect(page.getByText('识别置信度较低，请核对转写。')).toBeVisible()
  expect(received).toBe(true)
  await page.getByLabel('编辑语音转写').fill('将主驾驶空调调到24度')
  const reply = page.waitForResponse(response => response.url().endsWith('/api/v2/chat'))
  await page.getByRole('button', { name: '发送', exact: true }).click()
  const submitted = await reply
  expect(submitted.request().postDataJSON()).toMatchObject({
    input_source: 'edited_transcript', query: '将主驾驶空调调到24度',
  })
  await expect(page.getByTestId('s2-driver')).toHaveText('24°')
})
