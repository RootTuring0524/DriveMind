import { expect, test, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import type { components } from '../../src/types/generated/contracts'

type Schema = components['schemas']

async function state(page: Page): Promise<Schema['VehicleState']> {
  const response = await page.request.get('/api/v1/vehicle/state')
  expect(response.ok()).toBeTruthy()
  return await response.json()
}

async function send(page: Page, message: string) {
  await page.getByLabel('文字指令').fill(message)
  await page.getByRole('button', { name: '发送指令' }).click()
}

async function prepare(page: Page, message: string) {
  const response = await page.request.post('/api/v1/chat', {
    data: { session_id: randomUUID(), message } satisfies Schema['AgentRequest'],
  })
  expect(response.ok()).toBeTruthy()
  expect((await response.json() as Schema['AgentResponse']).success).toBeTruthy()
}

test('real chat request persists state and a second tab receives the WebSocket update', async ({ page, context }) => {
  await prepare(page, '将主驾驶空调调到22度')
  const spectator = await context.newPage()
  await Promise.all([page.goto('/'), spectator.goto('/')])
  await expect(page.getByText('Mock 模式')).toBeVisible()
  await expect(spectator.getByText('实时连接', { exact: true })).toBeVisible()

  const initialResponse = await page.request.get('/api/v1/vehicle/state')
  const initial = await initialResponse.json()
  const command = page.getByLabel('文字指令')
  await expect(spectator.getByTestId('temperature')).toHaveText(`${initial.driver_temperature_c}°C`)
  expect(initial.driver_temperature_c).not.toBe(26)
  await command.fill('将主驾驶空调调到26度')
  await page.getByRole('button', { name: '发送指令' }).click()

  await expect(page.getByText('操作成功，已返回模拟车辆状态。')).toBeVisible()
  await expect(page.getByRole('region', { name: '执行记录' }).getByText('ALLOW', { exact: true })).toBeVisible()
  await expect(page.getByTestId('temperature')).toHaveText('26°C')
  await expect(spectator.getByTestId('temperature')).toHaveText('26°C')
  const updated = await (await page.request.get('/api/v1/vehicle/state')).json()
  expect(updated.driver_temperature_c).toBe(26)
  expect(updated.version).toBe(initial.version + 1)

  await command.fill('将主驾驶空调调到100度')
  await page.getByRole('button', { name: '发送指令' }).click()
  await expect(page.getByRole('region', { name: '执行记录' }).getByText('DENY', { exact: true })).toBeVisible()
  await expect(spectator.getByTestId('temperature')).toHaveText('26°C')
  expect(await (await page.request.get('/api/v1/vehicle/state')).json()).toEqual(updated)
})

test('Step 1 real cross-domain plan updates two tabs', async ({ page, context }) => {
  await prepare(page, '暂停媒体')
  const spectator = await context.newPage()
  await Promise.all([page.goto('/'), spectator.goto('/')])
  await expect(spectator.getByText('实时连接', { exact: true })).toBeVisible()
  const before = await state(page)
  await send(page, '将主驾驶空调调到26度，并播放媒体')
  await expect(page.getByTestId('request-status')).toHaveText('全部成功')
  const steps = page.getByTestId('execution-step')
  await expect(steps).toHaveCount(2)
  await expect(steps.nth(0)).toHaveAttribute('data-status', 'succeeded')
  await expect(steps.nth(0)).toContainText('主驾驶空调')
  await expect(steps.nth(1)).toHaveAttribute('data-status', 'succeeded')
  await expect(steps.nth(1)).toContainText('媒体播放')
  for (const tab of [page, spectator]) {
    await expect(tab.getByTestId('temperature')).toHaveText('26°C')
    await expect(tab.getByTestId('media-state')).toHaveText('播放中')
  }
  expect(await state(page)).toMatchObject({ driver_temperature_c: 26, media_playing: true, version: before.version + 2 })
})

test('Step 1 real partial plan retains first write and skips media', async ({ page }) => {
  await prepare(page, '暂停媒体')
  await page.goto('/')
  const before = await state(page)
  await send(page, '将主驾驶空调调到26度，并将副驾驶空调调到100度，并播放媒体')
  await expect(page.getByTestId('request-status')).toHaveText('部分成功')
  const steps = page.getByTestId('execution-step')
  await expect(steps).toHaveCount(3)
  for (const [index, status] of ['succeeded', 'failed', 'skipped'].entries()) {
    await expect(steps.nth(index)).toHaveAttribute('data-status', status)
  }
  await expect(steps.nth(1)).toContainText('副驾驶空调')
  await expect(steps.nth(1)).toContainText('DENY')
  await expect(steps.nth(1)).toContainText('invalid_arguments')
  await expect(steps.nth(2)).toContainText('prior_step_failed')
  await expect(page.getByTestId('temperature')).toHaveText('26°C')
  expect(await state(page)).toMatchObject({
    driver_temperature_c: 26, passenger_temperature_c: before.passenger_temperature_c,
    media_playing: false, version: before.version + 1,
  })
})

test('Step 1 real relative instruction keeps memory within its session', async ({ page }) => {
  await page.goto('/')
  const before = await state(page)
  await send(page, '将主驾驶空调调到25度')
  await expect(page.getByTestId('request-status').last()).toHaveText('全部成功')
  await send(page, '再低两度')
  const statuses = page.getByTestId('request-status')
  await expect(statuses).toHaveCount(2)
  await expect(statuses.nth(1)).toHaveText('全部成功')
  await expect(page.getByTestId('temperature')).toHaveText('23°C')
  const adjusted = await state(page)
  expect(adjusted.version).toBe(before.version + 2)
  await page.getByRole('button', { name: '新会话' }).click()
  await send(page, '再低两度')
  await expect(page.getByTestId('request-status')).toHaveText('需要澄清')
  expect(await state(page)).toEqual(adjusted)
})
