import { expect, test } from '@playwright/test'

test('reads the authoritative vehicle at launch and resumes it after reload', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('temperature')).toHaveText('22°C')
  const input = page.getByRole('textbox', { name: '输入指令' })
  await input.fill('把温度调到25度')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('temperature')).toHaveText('25°C')
  await page.reload()
  await expect(page.getByTestId('temperature')).toHaveText('25°C')
})
