/** Map rendering and degradation. The AMap SDK and /api/v3/map/config are TEST STAND-INS
 * here (no real JS Key on this machine); real rendering stays marked 未验证 in handover.
 * The legacy 404 is explicitly intercepted; the integrated dev backend is tested without interception. */
import { expect, test } from '@playwright/test'
import type { components } from '../../src/v3/contracts'
import { makeTurn, routeAmapStub, routeTurn } from './helpers'

type ToolResult = components['schemas']['ToolResult']
type BusinessItem = NonNullable<ToolResult['data']>['items'][number]

function routeCard(): ToolResult {
  return {
    source: 'mock', title: '杭州路线', degraded: false,
    text: '为你规划从杭州东站到西湖的路线。',
    data: {
      items: [
        {
          kind: 'route', id: 'r1', label: '驾车方案', source: 'real', provider: 'amap',
          distance_m: 8600, duration_s: 1500,
          geometry: { crs: 'gcj02', points: [
            { longitude: 120.213331, latitude: 30.290509 },
            { longitude: 120.180361, latitude: 30.263041 },
            { longitude: 120.153576, latitude: 30.241349 },
          ] },
        },
        {
          kind: 'poi', id: 'p1', label: '西湖风景名胜区', source: 'real', provider: 'amap',
          location: { crs: 'gcj02', longitude: 120.149122, latitude: 30.245843 },
          address: '杭州市西湖区龙井路1号', attributes: { rating: 4.8 },
        },
        {
          kind: 'poi', id: 'p2', label: '模拟参考点', source: 'mock', provider: 'fixture',
          location: { crs: 'wgs84', longitude: 120.15, latitude: 30.27 },
          address: null, attributes: {},
        },
      ] as BusinessItem[],
    },
  }
}

test('gcj02 route and poi entries render on the stand-in AMap map', async ({ page }) => {
  routeAmapStub(page)
  routeTurn(page, () => makeTurn({ view: { view_id: crypto.randomUUID(), revision: 1, cards: { s1: routeCard() } } }))

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('导航去西湖')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('map-canvas')).toBeVisible()

  const state = await page.evaluate(() => window.__amap)
  expect(state).toBeDefined()
  expect(state!.maps).toBe(1)
  expect(state!.polylines).toHaveLength(1)
  expect(state!.polylines[0].path).toHaveLength(3)
  expect(state!.markers).toHaveLength(1)
  expect(state!.markers[0].title).toContain('西湖风景名胜区')
  expect(state!.markers[0].title).toContain('实时服务')
  expect(state!.fitViews).toBeGreaterThan(0)

  await expect(page.getByTestId('map-wgs84')).toHaveText(/1 个条目为 WGS84 坐标/)
  await expect(page.getByTestId('map-live')).toHaveText('高德地图 · 真实渲染')
  // Card keeps the structured fields (M4) including the excluded wgs84 note.
  await expect(page.getByRole('button', { name: /驾车方案/ })).toContainText('8.6 km')
})

test('unavailable map config degrades explicitly and keeps structured cards', async ({ page }) => {
  await page.route('**/api/v3/map/config', route =>
    route.fulfill({ json: { status: 'unavailable', provider: 'amap', js_key: null, security_service_url: null } }))

  await page.goto('/')
  await expect(page.getByTestId('map-unconfigured')).toBeVisible()
})

test('missing map endpoint (explicit legacy 404 stand-in) also degrades explicitly', async ({ page }) => {
  await page.route('**/api/v3/map/config', route =>
    route.fulfill({ status: 404, json: { detail: 'Not Found' } }))

  await page.goto('/')
  await expect(page.getByTestId('map-unconfigured')).toHaveText(/地图配置接口未部署/)
})

test('integrated dev backend returns unavailable map configuration and degrades explicitly', async ({ page }) => {
  const configResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/v3/map/config' && response.request().method() === 'GET')
  await page.goto('/')
  const response = await configResponse
  expect(response.status()).toBe(200)
  expect(await response.json()).toMatchObject({
    status: 'unavailable', provider: 'amap', js_key: null, security_service_url: null,
  })
  await expect(page.getByTestId('map-unconfigured')).toHaveText(/服务端地图不可用/)
  await expect(page.getByTestId('map-unconfigured')).toHaveText(/路线与地点仍以卡片展示/)
})
