/** Failure feedback: network outage, failed turns and clarification requests are
 * surfaced explicitly instead of silently disappearing. */
import { expect, test } from '@playwright/test'
import { makeTurn, routeTurn } from './helpers'

test('shows a connection notice when the backend is unreachable', async ({ page }) => {
  await page.route('**/api/v3/turn', route => route.abort('connectionrefused'))

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查看车辆状态')
  await page.getByRole('button', { name: '发送' }).click()

  await expect(page.getByTestId('notice')).toContainText('服务未连接')
})

test('failed turns show the status and error code', async ({ page }) => {
  let answer = makeTurn({
    status: 'failed', path: 'slow', reply: '本轮任务未能完成。', speech: '本轮任务未能完成。',
    error: 'model_failure',
  })
  routeTurn(page, () => answer)

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查天气然后放音乐')
  await page.getByRole('button', { name: '发送' }).click()

  await expect(page.getByTestId('turn-status')).toContainText('执行失败：model_failure')
  await expect(page.getByTestId('notice')).toContainText('本轮执行失败')
})

test('clarification requests are labeled as 待澄清', async ({ page }) => {
  let answer = makeTurn({
    status: 'clarify', path: 'slow', reply: '请问您想查询哪个城市的天气？', speech: '请问您想查询哪个城市的天气？',
  })
  routeTurn(page, () => answer)

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查天气')
  await page.getByRole('button', { name: '发送' }).click()

  await expect(page.getByTestId('turn-status')).toContainText('待澄清')
  // The composer accepts the clarification answer directly (send enables once input exists).
  await page.getByRole('textbox', { name: '输入指令' }).fill('上海')
  await expect(page.getByRole('button', { name: '发送' })).toBeEnabled()
})
