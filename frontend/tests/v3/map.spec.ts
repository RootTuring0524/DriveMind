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
  // Overlay rendering is async (config fetch → SDK script → map create → render):
  // conditionally wait for the exact expected counts instead of reading once.
  await page.waitForFunction(
    () => (window.__amap?.markers?.length ?? 0) === 1 && (window.__amap?.polylines?.length ?? 0) === 1,
    undefined, { timeout: 10000 },
  )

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

test('dining and energy entries render structured cards and place markers (fixture stand-in)', async ({ page }) => {
  routeAmapStub(page)
  const diningCard: ToolResult = {
    source: 'mock', title: '附近餐饮', degraded: false, text: '找到两家餐厅（模拟数据）。',
    data: {
      items: [
        {
          kind: 'dining', id: 'd1', label: '老地方面馆', source: 'mock', provider: 'fixture',
          location: { crs: 'gcj02', longitude: 116.397, latitude: 39.908 },
          address: '东城区安定路 1 号',
          attributes: { price_cny: 45, rating: 4.6, distance_m: 850, cuisine: '面食' },
        },
        {
          kind: 'dining', id: 'd2', label: '川味小馆', source: 'mock', provider: 'fixture',
          location: { crs: 'gcj02', longitude: 116.402, latitude: 39.915 },
          address: null,
          attributes: { price_cny: 78, rating: 4.2, distance_m: 2100 },
        },
      ] as BusinessItem[],
    },
  }
  const energyCard: ToolResult = {
    source: 'real', title: '附近充电站', degraded: false, text: '找到 1 个充电站。',
    data: {
      items: [
        {
          kind: 'poi', id: 'c1', label: '国家电网充电站（工体站）', source: 'real', provider: 'amap',
          location: { crs: 'gcj02', longitude: 116.447, latitude: 39.931 },
          address: '朝阳区工人体育场东路',
          attributes: { distance_m: 3200 },
        },
      ] as BusinessItem[],
    },
  }
  routeTurn(page, () => makeTurn({
    view: { view_id: crypto.randomUUID(), revision: 1, cards: { s1: diningCard, s2: energyCard } },
  }))

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('找地方吃饭和充电')
  await page.getByRole('button', { name: '发送' }).click()

  // Structured fields per M4: price/rating/distance formatting, address, source labels.
  const dining = page.getByRole('button', { name: /老地方面馆/ })
  await expect(dining).toContainText('东城区安定路 1 号')
  await expect(dining).toContainText('¥45')
  await expect(dining).toContainText('评分 4.6')
  await expect(dining).toContainText('850 m')
  await expect(dining).toContainText('模拟数据')
  const energy = page.getByRole('button', { name: /国家电网充电站/ })
  await expect(energy).toContainText('朝阳区工人体育场东路')
  await expect(energy).toContainText('3.2 km')
  await expect(energy).toContainText('实时服务')

  // Both dining entries and the energy station appear as sourced markers on the map.
  // Overlays render asynchronously after the SDK script loads — wait on the exact
  // expected count (CI read 0 here once; a single evaluate is not a valid read).
  await page.waitForFunction(
    () => (window.__amap?.markers?.length ?? 0) === 3,
    undefined, { timeout: 10000 },
  )
  const state = await page.evaluate(() => window.__amap)
  expect(state!.markers).toHaveLength(3)
  const titles = state!.markers.map(marker => marker.title ?? '')
  expect(titles.filter(title => title.includes('面馆'))).toHaveLength(1)
  expect(titles.filter(title => title.includes('充电站'))).toHaveLength(1)
  expect(state!.fitViews).toBeGreaterThan(0)
})
