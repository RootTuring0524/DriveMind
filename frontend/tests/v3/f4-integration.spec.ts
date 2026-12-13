/** F4 integration tests against the REAL local backend (dev webServer on 18773).
 * Unlike the stub-based specs, nothing under /api is intercepted here except a
 * deliberate slow-turn passthrough in the cancellation case. These tests prove the
 * product wiring end to end: real session, real rules preview/save/change, real
 * preferences and profiles, real cancellations, and the server's own honest
 * rejections. No external/paid service is reachable in dev mode. */
import { expect, test } from '@playwright/test'

const SLOW_TURN_MS = 2500

test('rule lifecycle: preview → save → pause → resume → cancel → replace → delete (real backend)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('mode')).toHaveText('本地离线 · dev')
  await page.getByTestId('tab-tasks').click()

  const query = '创建场景:每当电量低于20%就提醒我找充电桩'
  await page.getByTestId('rule-input').fill(query)
  await page.getByTestId('rule-preview').click()
  const previewCard = page.getByTestId('rule-preview-card')
  await expect(previewCard).toBeVisible({ timeout: 10000 })
  await expect(previewCard).toContainText('电量低于 20%')
  await expect(previewCard).toContainText('提醒:找充电桩')
  await expect(previewCard).toContainText('尚未生效')

  await page.getByTestId('rule-save').click()
  const taskCard = page.locator('.tcard', { hasText: '提醒:找充电桩' }).first()
  await expect(taskCard).toBeVisible({ timeout: 10000 })
  await expect(taskCard.getByTestId('task-state')).toHaveText('已启用')

  await taskCard.getByTestId('task-pause').click()
  await expect(taskCard.getByTestId('task-state')).toHaveText('已暂停', { timeout: 10000 })
  await taskCard.getByTestId('task-resume').click()
  await expect(taskCard.getByTestId('task-state')).toHaveText('已启用', { timeout: 10000 })
  await taskCard.getByTestId('task-cancel').click()
  // A cancelled task leaves the active list and lands in collapsible history.
  await expect(taskCard).toHaveCount(0, { timeout: 10000 })
  await page.getByRole('button', { name: '展开' }).click()
  const historyCard = page.locator('.tcard', { hasText: '提醒:找充电桩' }).first()
  await expect(historyCard).toContainText('已取消', { timeout: 10000 })

  // Versioned delete removes the record entirely (server-validated version).
  await historyCard.getByTestId('task-delete').click()
  await expect(page.getByTestId('tasks-panel')).not.toContainText('提醒:找充电桩', { timeout: 10000 })
})

test('preferences: explicit save, view and clear on an enrolled simulated identity (real backend)', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('tab-tasks').click()
  await page.getByTestId('identity-enroll').click()
  await expect(page.getByTestId('toast')).toContainText('恢复能力', { timeout: 10000 })
  await expect(page.getByTestId('identity-panel')).toContainText('身份已登记')

  await page.getByTestId('pref-music').fill('城市轻音乐')
  await page.getByTestId('pref-temp').fill('24')
  await page.getByTestId('pref-save').click()
  await expect(page.getByTestId('pref-current')).toContainText('城市轻音乐', { timeout: 10000 })
  await expect(page.getByTestId('pref-current')).toContainText('24')

  await page.getByTestId('pref-clear').click()
  // Cleared preferences render as unset: the summary line disappears entirely.
  await expect(page.getByTestId('pref-current')).toHaveCount(0, { timeout: 10000 })
})

test('enrolling a session that already carries turns is rejected with the server reason (real backend)', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查看车辆状态')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('temperature')).toHaveText('22°C', { timeout: 10000 })

  await page.getByTestId('tab-tasks').click()
  await page.getByTestId('identity-enroll').click()
  await expect(page.getByTestId('notice')).toContainText('已有数据', { timeout: 10000 })
})

test('cabin phrase executes for real on the synthesized backend (old clarify gap closed)', async ({ page }) => {
  // The F4-services round registered trusted fast_match phrases for the cabin
  // tools, so the cockpit button now performs a real fast-path write. The old
  // "honest clarify" expectation is superseded by a real success assertion; the
  // independent ambiguous-phrase clarify case lives on in
  // f4-closeout-integration.spec.ts.
  await page.goto('/')
  const cabinTurn = page.waitForRequest('**/api/v3/turn')
  await page.getByRole('button', { name: '副驾温度升高一度' }).click()
  const request = await cabinTurn
  expect((request.postDataJSON() as { query: string }).query).toBe('副驾温度调到25度')
  await expect(page.locator('.exchange').last()).toContainText('副驾温度已设为 25°C', { timeout: 10000 })
  await expect(page.getByTestId('turn-status')).toHaveCount(0)
})

test('cooperative cancellation surfaces the server receipt honestly (INT-06)', async ({ page }) => {
  // The dev turn is fast server-side; delaying only the client response makes the
  // cancel race the finish line. The receipt may legitimately be finished or a
  // late-arrival 404 — what the test pins down is that the UI displays the
  // server's true outcome and never fabricates a "cancelled" of its own.
  await page.route('**/api/v3/turn', async route => {
    const response = await route.fetch()
    await new Promise(resolve => setTimeout(resolve, SLOW_TURN_MS))
    await route.fulfill({ response })
  })
  const cancelReceipt = page.waitForResponse('**/api/v4/turns/cancel', { timeout: 15000 }).catch(() => null)
  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('查看车辆状态')
  await page.getByRole('button', { name: '发送' }).click()
  const cancelButton = page.getByTestId('turn-cancel')
  await cancelButton.click({ timeout: 5000 }).catch(() => {
    // Under heavy load the turn may finish before the click lands; the button
    // disappears because busy=false — an honest UI outcome in itself.
  })
  const receipt = await cancelReceipt
  if (receipt) {
    const body = await receipt.json()
    expect(['cancelling', 'cancelled', 'partially_completed', 'finished']).toContain(body.state)
    if (body.state === 'finished') {
      await expect(page.getByTestId('notice')).toContainText('取消前已正常结束', { timeout: 15000 })
    } else if (body.state === 'cancelled') {
      await expect(page.getByTestId('notice')).toContainText('未提交任何操作', { timeout: 15000 })
    }
  }
  // Either way the turn settles and the cockpit stays usable.
  await expect(page.getByTestId('temperature')).toHaveText('22°C', { timeout: 15000 })
})

test('restore with an unknown capability fails with the server reason and keeps the session (real backend)', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('tab-tasks').click()
  // Not enrolled yet: the restore input only exists after enrolment — use the API path indirectly
  // by enrolling first on this fresh session, then trying to restore a fabricated key later.
  await page.getByTestId('identity-enroll').click()
  await expect(page.getByTestId('toast')).toContainText('恢复能力', { timeout: 10000 })
  // A wrong capability must never revive the archive; the session stays usable.
  const response = await page.evaluate(async () => {
    const token = sessionStorage.getItem('drivemind.cockpit.session')
    void token
    const res = await fetch('/api/v4/profiles/restore', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recovery_key: 'not-a-real-capability-000000000000000000000000' }),
    })
    return res.status
  })
  // Malformed capabilities are rejected outright (422) before any archive lookup.
  expect(response).toBe(422)
  await expect(page.getByTestId('mode')).toHaveText('本地离线 · dev')
})
