/** Multi-route map/card/switch UI. AMap SDK is the repository's test stand-in:
 * no real JS key or paid call is used here. Real AMap rendering is verified
 * separately by the delivery live probe. */
import { expect, test } from '@playwright/test'
import type { components } from '../../src/v3/contracts'
import { makeTurn, routeAmapStub } from './helpers'

type ToolResult = components['schemas']['ToolResult']
type BusinessItem = NonNullable<ToolResult['data']>['items'][number]

function multiRouteCard(selected = 0): ToolResult {
  const items: BusinessItem[] = [1, 2, 3].map(index => ({
    kind: 'route' as const, id: `route-${index}`,
    label: `前往西湖 · 路线${index}（${index === 1 ? '推荐' : index === 2 ? '备选' : '最快、最短'}）`,
    source: 'real' as const, provider: 'amap',
    distance_m: index === 1 ? 6200 : index === 2 ? 4611 : 4010,
    duration_s: index === 1 ? 742 : index === 2 ? 730 : 682,
    geometry: { crs: 'gcj02' as const, points: [
      { longitude: 120.213331, latitude: 30.290509 },
      { longitude: 120.180361 + index * 0.004, latitude: 30.263041 },
      { longitude: 120.153576 + index * 0.002, latitude: 30.241349 },
    ] },
    attributes: {
      route_index: index, route_count: 3, selected: index - 1 === selected,
      recommended: index === 1, fastest: index === 3, shortest: index === 3,
      fewest_tolls: index === 1, tolls_cny: 0,
      no_highway: index === 3, no_highway_inferred: index === 3,
    },
  }))
  return {
    source: 'real', title: '导航路线', degraded: false,
    text: '真实驾车路线：从测试起点到西湖，高德实际返回3条候选路线。',
    data: { items },
  }
}

test('multi-route map, cards and card/map switching stay in sync', async ({ page }) => {
  await routeAmapStub(page)
  const captured: Array<Record<string, unknown>> = []
  let selected = 0
  await page.route('**/api/v3/turn', async route => {
    captured.push(route.request().postDataJSON() as Record<string, unknown>)
    const query = String(captured.at(-1)?.query ?? '')
    const match = query.match(/选择第(\d)条路线/)
    if (match) selected = Number(match[1]) - 1
    await route.fulfill({ json: makeTurn({
      view: { view_id: crypto.randomUUID(), revision: 1, cards: { s1: multiRouteCard(selected) } },
    }) })
  })

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('从测试起点导航到西湖')
  await page.getByRole('button', { name: '发送' }).click()
  await page.waitForFunction(() => (window.__amap?.polylines?.length ?? 0) === 3, undefined, { timeout: 10000 })
  await expect(page.getByTestId('map-route-count')).toHaveText('3 条候选路线')
  const polylines = await page.evaluate(() => window.__amap!.polylines.map(line => line.strokeColor))
  expect(polylines[0]).toBe('#2f80ed')
  expect(polylines[1]).toBe('#8a97a6')
  await expect(page.getByTestId('route-item')).toHaveCount(3)
  await expect(page.getByTestId('route-item').nth(0)).toContainText('6.2 km')
  await expect(page.getByTestId('route-item').nth(2)).toContainText('4.0 km')
  await expect(page.getByTestId('route-item').nth(2)).toContainText('不走高速·推断')
  await expect(page.getByTestId('route-item').nth(2)).not.toContainText('no_highway')
  await expect(page.getByTestId('map-route-picker')).toBeVisible()

  // Clicking a route card must send a deterministic turn, not mutate the plan.
  const secondResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/v3/turn' && response.request().method() === 'POST')
  await page.getByTestId('route-item').nth(1).click()
  await secondResponse
  await expect(page.getByRole('textbox', { name: '输入指令' })).toBeEnabled()
  await page.waitForFunction(() => window.__amap?.polylines?.[1]?.strokeColor === '#2f80ed', undefined, { timeout: 10000 })
  expect(captured.at(-1)?.query).toBe('选择第2条路线')

  // Clicking the real-map polyline must use the same switch path.  Select the
  // handler by the route ref attached to the overlay; render order and earlier
  // async renders are not a stable test contract.
  const thirdResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/v3/turn' && response.request().method() === 'POST')
  await page.evaluate(() => window.__amap!.polylineClicks
    ?.filter(item => item.refId?.endsWith('route-3')).at(-1)?.handler())
  await thirdResponse
  await page.waitForTimeout(150)
  expect(captured.at(-1)?.query).toBe('选择第3条路线')
})

test('multi-route cards remain visible when the real map is unavailable', async ({ page }) => {
  await page.route('**/api/v3/map/config', route =>
    route.fulfill({ json: { status: 'unavailable', provider: 'amap', js_key: null, security_service_url: null } }))
  await page.route('**/api/v3/turn', route => route.fulfill({ json: makeTurn({
    view: { view_id: crypto.randomUUID(), revision: 1, cards: { s1: multiRouteCard(0) } },
  }) }))

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('从测试起点导航到西湖')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('map-unconfigured')).toBeVisible()
  await expect(page.getByTestId('map-route-count')).toHaveText('3 条候选路线')
  await expect(page.getByTestId('route-item')).toHaveCount(3)
  await expect(page.getByTestId('map-route-picker')).toBeVisible()
})
