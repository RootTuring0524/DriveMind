import { expect, test, type Page } from '@playwright/test'

const live = 'http://127.0.0.1:18774/'
const contest = 'http://127.0.0.1:18775/'
const turn = '**/api/v3/turn'

async function command(page: Page, query: string) {
  await page.getByRole('textbox', { name: '输入指令' }).fill(query)
  const response = page.waitForResponse(turn)
  await page.getByRole('button', { name: '发送' }).click()
  return (await response).json()
}

test('switches real loopback instances with isolated history, state and no replay', async ({ page }) => {
  const requests: string[] = []
  page.on('request', request => {
    if (request.url().endsWith('/api/v3/turn')) requests.push(request.url())
  })
  await page.goto(contest)
  await expect(page.getByTestId('mode')).toHaveText('Mock模式 · contest')
  await expect(page.getByTestId('switch-contest')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText('DeepSeek 未配置', { exact: false })).toBeVisible()
  const original = await command(page, '把空调温度调到27度')
  expect(original.mode).toBe('contest')
  expect(original.vehicle.temperature_c).toBe(27)
  expect(original.usage.llm_calls).toBe(0)
  await expect(page.getByTestId('temperature')).toHaveText('27°C')

  await page.getByTestId('switch-live').click()
  await expect(page).toHaveURL(live)
  await expect(page.getByTestId('mode')).toHaveText('真实模式 · live')
  await expect(page.getByTestId('switch-live')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText('部分地图、位置服务或云语音未配置。')).toBeVisible()
  await expect(page.getByText('把空调温度调到27度')).toHaveCount(0)
  const fresh = await command(page, '查看车辆状态')
  expect(fresh.mode).toBe('live')
  expect(fresh.session_id).not.toBe(original.session_id)
  expect(fresh.vehicle.temperature_c).not.toBe(27)
  expect(fresh.usage.llm_calls).toBe(0)

  await page.getByTestId('switch-contest').click()
  await expect(page).toHaveURL(contest)
  await expect(page.getByTestId('mode')).toHaveText('Mock模式 · contest')
  await expect(page.getByText('把空调温度调到27度')).toHaveCount(0)
  expect(requests).toEqual([`${contest}api/v3/turn`, `${live}api/v3/turn`])
})

test('blocks switching during a turn and retains history if the peer fails', async ({ page }) => {
  await page.goto(contest)
  await expect(page.getByTestId('mode')).toHaveText('Mock模式 · contest')
  let releaseTurn!: () => void
  const gate = new Promise<void>(resolve => { releaseTurn = resolve })
  await page.route(turn, async route => {
    await gate
    await route.continue()
  })
  const pending = command(page, '查看车辆状态')
  try {
    await expect(page.getByTestId('switch-live')).toBeDisabled()
    await expect(page.getByText('请等当前请求或识别完成后切换。')).toBeVisible()
  } finally {
    releaseTurn()
  }
  expect((await pending).mode).toBe('contest')
  await page.route('**/api/v3/health?check_peer=1', async route => {
    const response = await route.fetch()
    const health = await response.json()
    health.dual_mode.peer_ready = false
    await route.fulfill({ response, json: health })
  })
  await page.getByTestId('switch-live').click()
  await expect(page.getByRole('alert')).toContainText('对端服务不可用')
  await expect(page).toHaveURL(contest)
  await expect(page.getByText('查看车辆状态', { exact: true })).toBeVisible()
})

test('switching ends an active recording without sending audio or a turn', async ({ page }) => {
  let submissions = 0
  page.on('request', request => {
    if (request.method() === 'POST') submissions += 1
  })
  await page.goto(contest)
  await expect(page.getByTestId('mode')).toHaveText('Mock模式 · contest')
  const mic = page.getByTestId('mic')
  await mic.click()
  await expect(mic).toHaveClass(/recording/)
  await page.getByTestId('switch-live').click()
  await expect(page).toHaveURL(live)
  await expect(page.getByTestId('mode')).toHaveText('真实模式 · live')
  await expect(mic).not.toHaveClass(/recording/)
  expect(submissions).toBe(0)
})

test('switching stops current playback before leaving the instance', async ({ page }) => {
  await page.addInitScript(() => {
    HTMLMediaElement.prototype.play = async () => console.log('dual-mode-test: playing')
    HTMLMediaElement.prototype.pause = () => console.log('dual-mode-test: paused')
  })
  await page.route('**/api/v3/speech/synthesize', route =>
    route.fulfill({ body: 'playback stand-in', contentType: 'audio/wav' }))
  await page.goto(live)
  await expect(page.getByTestId('mode')).toHaveText('真实模式 · live')
  await command(page, '查看车辆状态')
  const playing = page.waitForEvent('console', message => message.text() === 'dual-mode-test: playing')
  await page.getByTestId('replay').last().click()
  await playing
  const paused = page.waitForEvent('console', message => message.text() === 'dual-mode-test: paused')
  await page.getByTestId('switch-contest').click()
  await paused
  await expect(page).toHaveURL(contest)
  await expect(page.getByTestId('mode')).toHaveText('Mock模式 · contest')
})

test('single-instance dev remains usable without advertising switching', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('mode')).toHaveText('本地离线 · dev')
  await expect(page.getByTestId('switch-live')).toBeDisabled()
  await expect(page.getByTestId('switch-contest')).toBeDisabled()
  await expect(page.getByText('当前是单实例', { exact: false })).toBeVisible()
  expect((await command(page, '查看车辆状态')).mode).toBe('dev')
})
