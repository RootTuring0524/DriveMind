import { expect, test } from '@playwright/test'
import type { V2 } from '../../src/v2/api'

const origin = 'http://127.0.0.1:18767'
const operator = 'fixture-operator-0123456789-long-value'

test('formal host authenticates two tabs and syncs a real simulator stream reset', async ({ page, context }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(origin + '/v2')
  await expect(page.getByLabel('座舱访问凭据')).toBeVisible()
  expect((await page.request.get(origin + '/api/v2/vehicle/state')).status()).toBe(403)
  await page.getByLabel('座舱访问凭据').fill(operator)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByText('车况实时同步')).toBeVisible()
  const second = await context.newPage()
  await second.setViewportSize({ width: 1280, height: 720 })
  await second.goto(origin + '/v2')
  await expect(second.getByText('车况实时同步')).toBeVisible()
  for (const tab of [page, second]) {
    expect(await tab.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(tab.viewportSize()!.width)
  }

  await page.getByRole('button', { name: '主驾 24°C' }).click()
  await expect(second.getByTestId('s2-driver')).toHaveText('24°')
  const old = await (await page.request.get(origin + '/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  const reset = await page.request.post(origin + '/fixture/reset')
  expect(reset.ok()).toBe(true)
  for (const tab of [page, second]) {
    await expect(tab.getByTestId('s2-driver')).toHaveText('18°')
    await expect(tab.getByText('服务已切换到新的状态流。')).toBeVisible()
  }
  const fresh = await (await page.request.get(origin + '/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  expect(fresh.stream_id).not.toBe(old.stream_id)
  expect(fresh.version).toBe(0)
  const history = await second.request.get(origin + '/api/v2/vehicle/history', {
    params: { stream_id: old.stream_id, after_version: old.version },
  })
  expect(history.status()).toBe(409)
  expect(await history.json()).toMatchObject({ code: 'vehicle_stream_changed' })
  await page.getByRole('button', { name: '主驾 24°C' }).click()
  await expect(second.getByTestId('s2-driver')).toHaveText('24°')

  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page.getByLabel('座舱访问凭据')).toBeVisible()
  expect((await second.request.get(origin + '/api/v2/vehicle/state')).status()).toBe(403)
})
