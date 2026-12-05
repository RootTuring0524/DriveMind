import { expect, test } from '@playwright/test'

test('sends fast and conditional turns through the product API', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'DriveMind 座舱助手' })).toBeVisible()

  async function send(query: string) {
    await page.getByRole('textbox', { name: '输入指令' }).fill(query)
    await page.getByRole('button', { name: '发送' }).click()
  }

  await send('把空调温度调到24度')
  await expect(page.getByTestId('temperature')).toHaveText('24°C')
  await page.getByRole('button', { name: /空调温度.*车辆仿真/ }).click()
  const turnWithSnapshot = page.waitForResponse(response => response.url().endsWith('/api/v3/turn'))
  await send('再高两度')
  const response = await turnWithSnapshot
  expect(response.request().postDataJSON().ui.selected_id).toBe('s1')
  const result = await response.json()
  expect(result.path).toBe('fast')
  expect(result.usage.model_attempts).toBe(0)
  await expect(page.getByTestId('temperature')).toHaveText('26°C')

  await send('查上海天气，如果下雨就开启除湿，否则播放音乐')
  const results = page.getByRole('region', { name: '本轮结果' })
  await expect(results.getByRole('button', { name: /上海天气.*模拟数据/ })).toBeVisible()
  await expect(results.getByRole('button', { name: /已切换至除湿模式/ })).toBeVisible()
  await expect(results.getByRole('button', { name: /模拟音乐/ })).toHaveCount(0)
  await expect(page.getByText('仿真 · 版本 3')).toBeVisible()
  await send('第二个')
  await expect(page.getByText('已定位到空调模式。')).toBeVisible()
  await expect(results.getByRole('button', { name: /已切换至除湿模式/ })).toHaveAttribute('aria-pressed', 'true')
})
