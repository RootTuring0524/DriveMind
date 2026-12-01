import { expect, test } from '@playwright/test'

test('real chat request persists state and a second tab receives the WebSocket update', async ({ page, context }) => {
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
  await expect(page.getByText('ALLOW', { exact: true })).toBeVisible()
  await expect(page.getByTestId('temperature')).toHaveText('26°C')
  await expect(spectator.getByTestId('temperature')).toHaveText('26°C')
  const updated = await (await page.request.get('/api/v1/vehicle/state')).json()
  expect(updated.driver_temperature_c).toBe(26)
  expect(updated.version).toBe(initial.version + 1)

  await command.fill('将主驾驶空调调到100度')
  await page.getByRole('button', { name: '发送指令' }).click()
  await expect(page.getByText('DENY', { exact: true })).toBeVisible()
  await expect(spectator.getByTestId('temperature')).toHaveText('26°C')
  expect(await (await page.request.get('/api/v1/vehicle/state')).json()).toEqual(updated)
})
