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

test('formal dev distinguishes unexecuted shortcuts from successful conversation and vehicle execution', async ({ page }) => {
  await page.goto(origin + '/v2')
  await page.getByLabel('座舱访问凭据').fill(operator)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByText('车况实时同步')).toBeVisible()

  const results = page.getByRole('region', { name: '执行结果' })
  const completed = results.getByText('已完成', { exact: true })
  const noToolResult = results.getByText('本轮无工具结果', { exact: true })
  const mockNotice = results.getByText(/当前 Mock 模式未执行/)
  const controls = [
    { button: page.getByRole('region', { name: '天气' }).getByRole('button', { name: '查询', exact: true }), operation: '天气查询' },
    { button: page.getByRole('button', { name: '规划路线', exact: true }), operation: '路线规划' },
    { button: page.getByRole('button', { name: '搜索音乐', exact: true }), operation: '音乐搜索' },
  ]
  await page.getByLabel('手动起点').fill('测试起点')
  await page.getByLabel('目的地').fill('测试终点')
  for (const { button, operation } of controls) {
    const response = page.waitForResponse(item => item.url().endsWith('/api/v2/chat') && item.request().method() === 'POST')
    await button.click()
    const answer = await (await response).json() as V2['ChatResponse-Output']
    expect(answer.status).toBe('success')
    expect(answer.execution?.outcomes ?? []).toHaveLength(0)
    await expect(mockNotice).toHaveText(`当前 Mock 模式未执行${operation}`)
    await expect(completed).toHaveCount(0)
    await expect(noToolResult).toHaveCount(0)
  }

  await page.getByLabel('给座舱发送指令').fill('你好')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(completed).toBeVisible()
  await expect(noToolResult).toBeVisible()
  await expect(mockNotice).toHaveCount(0)

  await page.getByLabel('给座舱发送指令').fill('将主驾驶空调调到25度')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(results.getByText('设置主驾温度', { exact: true })).toBeVisible()
  await expect(page.getByTestId('s2-driver')).toHaveText('25°')
  await expect(completed).toBeVisible()
  await expect(mockNotice).toHaveCount(0)
})

test('weather retains consented device position and distinguishes an explicit manual weather lookup', async ({ page, context }) => {
  await context.grantPermissions(['geolocation'], { origin })
  await context.setGeolocation({ latitude: 39.915, longitude: 116.391, accuracy: 20 })
  await page.goto(origin + '/v2')
  await page.getByLabel('座舱访问凭据').fill(operator)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('button', { name: '使用当前定位' }).click()
  await expect(page.getByText(/已授权设备定位/)).toBeVisible()
  await page.getByLabel('手动起点').fill('测试起点')
  const weather = page.getByRole('region', { name: '天气' })
  const lookup = async (button: '查询' | '查询手动起点天气') => {
    const response = page.waitForResponse(item => item.url().endsWith('/api/v2/chat') && item.request().method() === 'POST')
    await weather.getByRole('button', { name: button, exact: true }).click()
    return (await response).request().postDataJSON() as V2['ChatRequest-Input']
  }
  const current = await lookup('查询')
  expect(current.query).toBe('查询当前位置的天气')
  expect(current.location?.device?.status).toBe('available')
  const manual = await lookup('查询手动起点天气')
  expect(manual.query).toBe('以我填写的手动路线起点为天气查询地点。')
  expect(manual.location?.manual_origin).toMatchObject({ kind: 'address', text: '测试起点' })
  expect(manual.location?.device).toEqual(current.location?.device)
  await weather.getByLabel('天气地点').fill('上海')
  expect((await lookup('查询')).query).toBe('查询这个地点的天气：上海')
})

test('chat shows ambiguous map destinations and a choice asks for the route origin', async ({ page }) => {
  await page.goto(origin + '/v2')
  await page.getByLabel('座舱访问凭据').fill(operator)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByText('车况实时同步')).toBeVisible()
  const before = await (await page.request.get(origin + '/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  await page.getByLabel('给座舱发送指令').fill('我想去示例餐厅')
  await page.getByRole('button', { name: '发送', exact: true }).click()

  const map = page.getByRole('region', { name: '地图与路线' })
  const choices = map.getByRole('button', { name: /^前往/ })
  await expect(choices).toHaveCount(2)
  await expect(choices.first()).toBeEnabled()
  await choices.first().click()

  const chat = page.getByRole('region', { name: '座舱助手' })
  await expect(chat.getByText(/已确定目的地/)).toBeVisible()
  await expect(chat.getByText(/从什么地址出发/)).toBeVisible()
  const after = await (await page.request.get(origin + '/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  expect(after).toEqual(before)
})
