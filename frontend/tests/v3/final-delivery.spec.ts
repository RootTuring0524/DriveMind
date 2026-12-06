import { expect, test, type Page } from '@playwright/test'
import type { components } from '../../src/v3/contracts'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']
const turn = '**/api/v3/turn'
const live = 'http://127.0.0.1:18774/'
const contest = 'http://127.0.0.1:18775/'

async function send(page: Page, query: string): Promise<Turn> {
  await page.getByRole('textbox', { name: '输入指令' }).fill(query)
  const result = page.waitForResponse(turn)
  await page.getByRole('button', { name: '发送' }).click()
  return (await result).json()
}

test('standalone live reports configuration and keeps simulated controls available', async ({ page }) => {
  await page.goto(live)
  await expect(page.getByTestId('mode')).toHaveText('联网服务 · live')
  await expect(page.getByText('DeepSeek 未配置', { exact: false })).toBeVisible()
  await expect(page.getByText('部分地图、位置服务或云语音未配置。')).toBeVisible()
  await expect(page.getByRole('button', { name: /Mock模式|真实模式/ })).toHaveCount(0)
  const answer = await send(page, '座舱里有些凉')
  expect(answer.mode).toBe('live')
  expect(answer.usage.llm_calls).toBe(0)
  expect(answer.actual_calls[0].result?.source).toBe('simulator')
  await expect(page.getByTestId('temperature')).toHaveText('23°C')
})

test('ten-turn speaker history, relative control and undo are visible in the browser', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('mode')).toHaveText('本地离线 · dev')
  const actor = page.getByRole('combobox', { name: '说话人' })
  const first = await send(page, '把温度调到24度')
  await actor.selectOption('passenger')
  const second = await send(page, '把音量调到41')
  expect(second.operations[0].speaker).toBe('passenger')
  expect(second.session_id).toBe(first.session_id)
  for (const query of ['查看车辆状态', '打开通风', '查询当前音量', '开启除湿', '查看当前温度',
    '音量调到32', '查看车辆状态', '把空调温度调到25度']) {
    expect((await send(page, query)).status).toBe('success')
  }
  await actor.selectOption('driver')
  const recalled = await send(page, '主驾第一次调整之后温度是多少')
  expect(recalled.reply).toContain('24度')
  await expect(page.getByText(recalled.reply, { exact: true })).toBeVisible()
  await expect(page.getByTestId('temperature')).toHaveText('25°C')
  expect((await send(page, '再高两度')).vehicle.temperature_c).toBe(27)
  await expect(page.getByTestId('temperature')).toHaveText('27°C')
  const undo = await send(page, '撤销刚才的温度调整')
  expect(undo.usage.llm_calls).toBe(0)
  expect(undo.vehicle.temperature_c).toBe(25)
  await expect(page.getByTestId('temperature')).toHaveText('25°C')
})

test.describe('A5 product browser and runtime', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(contest)
    await expect(page.getByTestId('mode')).toHaveText('赛事评测 · Mock')
    const seed = await send(page, '我有点渴')
    expect(seed.reply).toContain('模拟当前位置')
    expect(seed.actual_calls.map(call => call.tool)).toEqual(['dining_search'])
    expect(seed.usage.llm_calls).toBe(0)
    await expect(page.locator('.result-item')).toHaveCount(4)
  })

  const cases = [
    { id: '01', query: '第一家', label: '巷尾面铺' },
    { id: '02', query: '第四个', label: '江畔茶餐厅' },
    { id: '03', query: '第一个', label: '江畔茶餐厅', order: 'rating',
      displayed: ['江畔茶餐厅', '弄堂小馆', '巷尾面铺', '梧桐素食馆'] },
    { id: '04', query: '第二家', label: '梧桐素食馆', order: 'price_cny',
      displayed: ['巷尾面铺', '梧桐素食馆', '弄堂小馆', '江畔茶餐厅'] },
    { id: '05', query: '就这个', label: '弄堂小馆', select: '弄堂小馆', order: 'rating' },
    { id: '06', query: '哪家价格最低？', label: '巷尾面铺', order: 'rating' },
    { id: '07', query: '最近的是哪家？', label: '巷尾面铺', order: 'rating' },
    { id: '08', query: '请问评分最高的是哪家？', label: '江畔茶餐厅', order: 'price_cny' },
  ]

  for (const scenario of cases) {
    test(`${scenario.id} resolves ${scenario.query}`, async ({ page }) => {
      if (scenario.select) await page.getByRole('button', { name: new RegExp(scenario.select) }).click()
      if (scenario.order) await page.getByRole('combobox', { name: '结果排序' }).selectOption(scenario.order)
      if (scenario.displayed) await expect(page.locator('.result-item .item-label')).toHaveText(scenario.displayed)
      const answer = await send(page, scenario.query)
      expect(answer.path).toBe('ui')
      expect(answer.ui_target?.label).toBe(scenario.label)
      expect(answer.usage.llm_calls).toBe(0)
      await expect(page.getByRole('button', { name: new RegExp(scenario.label) })).toHaveAttribute('aria-pressed', 'true')
    })
  }

  test('09 bounds-checks ordinal references', async ({ page }) => {
    const answer = await send(page, '第九项')
    expect(answer.error).toBe('ui_reference_ambiguous')
    expect(answer.actual_calls).toHaveLength(0)
    await expect(page.getByTestId('turn-status').last()).toContainText('待澄清')
  })

  test('10 rejects a snapshot issued before the current displayed result', async ({ page }) => {
    await page.getByRole('button', { name: /梧桐素食馆/ }).click()
    const previous = page.waitForRequest(turn)
    await send(page, '查看车辆状态')
    const stale = (await previous).postDataJSON() as TurnRequest
    await expect(page.getByRole('combobox', { name: '结果排序' })).toHaveCount(0)
    await page.route(turn, route => {
      const request = route.request().postDataJSON()
      expect(request.ui.selected_id).toBeUndefined()
      return route.continue({ postData: { ...request, ui: stale.ui } })
    }, { times: 1 })
    const answer = await send(page, '就这个')
    expect(answer.error).toBe('ui_context_invalid')
    expect(answer.actual_calls).toHaveLength(0)
    await expect(page.getByText('页面结果已失效，请重新选择。')).toBeVisible()
  })
})
