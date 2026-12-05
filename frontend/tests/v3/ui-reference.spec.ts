/** UI snapshot reporting: visible ids in real display order, selected id semantics,
 * and invalidation when the view changes. Uses a stand-in /api/v3/turn because the
 * base3 dev catalog has no multi-item business cards yet (DSH scope). */
import { expect, test } from '@playwright/test'
import type { components } from '../../src/v3/contracts'
import { makeTurn, routeTurn } from './helpers'
import type { ToolResult } from './helpers'

type BusinessItem = NonNullable<ToolResult['data']>['items'][number]

function diningCard(): ToolResult {
  const item = (id: string, label: string, price: number, rating: number): BusinessItem => ({
    kind: 'dining', id, label, source: 'mock', provider: 'fixture',
    location: { crs: 'gcj02', longitude: 120.1, latitude: 30.2 },
    address: `${label}路1号`, attributes: { price_cny: price, rating, distance_m: price * 10 },
  })
  return {
    source: 'mock', title: '附近餐饮', degraded: false,
    text: '找到三家附近餐厅（模拟数据）。',
    data: { items: [item('d1', '面馆', 32, 4.2), item('d2', '火锅店', 88, 4.9), item('d3', '快餐', 25, 4.0)] },
  }
}

function climateCard(): ToolResult {
  return { source: 'simulator', title: '空调模式', degraded: false, text: '已切换至除湿模式', data: null }
}

test('reports visible ids in display order and carries the clicked selection', async ({ page }) => {
  const requests: components['schemas']['TurnRequest'][] = []
  const viewId = crypto.randomUUID()
  let answer = makeTurn({ view: { view_id: viewId, revision: 1, cards: { s1: diningCard(), s2: climateCard() } } })
  routeTurn(page, () => answer, requests)

  await page.goto('/')
  const composer = page.getByRole('textbox', { name: '输入指令' })
  await composer.fill('找附近吃的')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByRole('button', { name: /火锅店/ })).toBeVisible()

  // Click the second item, then ask an ordinal question.
  await page.getByRole('button', { name: /火锅店/ }).click()
  answer = makeTurn({
    status: 'success', path: 'ui', reply: '已定位到火锅店。', speech: '已定位到火锅店。',
    ui_target: { id: 's1.d2', label: '火锅店', source: 'mock' },
    view: { view_id: viewId, revision: 1, cards: { s1: diningCard(), s2: climateCard() } },
  })
  await composer.fill('就这个')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByText('已定位到火锅店。')).toBeVisible()

  expect(requests[1].ui).toBeDefined()
  expect(requests[1].ui!.visible_ids).toEqual(['s1.d1', 's1.d2', 's1.d3', 's2'])
  expect(requests[1].ui!.selected_id).toBe('s1.d2')
  expect(requests[1].ui!.view_id).toBe(viewId)
  await expect(page.getByRole('button', { name: /火锅店/ })).toHaveAttribute('aria-pressed', 'true')
})

test('selection is not carried into requests made against a newer view', async ({ page }) => {
  const requests: components['schemas']['TurnRequest'][] = []
  const viewId = crypto.randomUUID()
  let answer = makeTurn({ view: { view_id: viewId, revision: 1, cards: { s1: diningCard() } } })
  routeTurn(page, () => answer, requests)

  await page.goto('/')
  const composer = page.getByRole('textbox', { name: '输入指令' })
  await composer.fill('找附近吃的')
  await page.getByRole('button', { name: '发送' }).click()
  await page.getByRole('button', { name: /火锅店/ }).click()

  await composer.fill('查上海天气')
  await page.getByRole('button', { name: '发送' }).click()
  expect(requests[1].ui!.selected_id).toBe('s1.d2')

  // The next answer produces a NEW view id, so the stale selection must be dropped
  // from any later request instead of guessing it still applies.
  answer = makeTurn({ view: { view_id: crypto.randomUUID(), revision: 2, cards: { s1: diningCard() } } })
  await composer.fill('再查一次')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByRole('button', { name: /火锅店/ })).toBeVisible() // new render settled

  await composer.fill('换个说法再问')
  await page.getByRole('button', { name: '发送' }).click()
  expect(requests[3].ui!.selected_id).toBeUndefined()
})
