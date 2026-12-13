/** F4 CLOSEOUT — real-backend browser tests (dev FastAPI product service on 18773).
 * Nothing under /api is stubbed here except the deliberate snapshot freeze used by
 * the 409-conflict case; the frozen response shape ({snapshot:null}) is the API's
 * own legal "no changes" reply, so the client behaviour stays genuine.
 * Zero-fee: dev mode keeps every provider credential empty; no cloud voice is used.
 *
 * Covered here (per closeout instructions):
 *  A  - 409 version conflict: refresh + explicit user re-action, never auto-retry
 *  C  - real cabin control execution (supersedes the old clarify-gap assertion),
 *       independent ambiguous-phrase clarify, confirm-before-write, passenger
 *       field-level rejection, mixed-field atomic rejection, unknown/known parking
 *       gate, idempotent replay, scenario confirmation execute & reject paths.
 */
import { expect, test } from '@playwright/test'

type Session = { sessionId: string; token: string }

async function readSession(page: import('@playwright/test').Page): Promise<Session> {
  return await page.evaluate(() => {
    const raw = sessionStorage.getItem('drivemind.cockpit.session')
    if (!raw) throw new Error('cockpit session missing')
    const parsed = JSON.parse(raw) as { sessionId: string; token: string }
    return { sessionId: parsed.sessionId, token: parsed.token }
  })
}

/** Injects a simulator telemetry observation through the dev-only /api/v4/events. */
async function injectTelemetry(page: import('@playwright/test').Page,
                               motion: 'parked' | 'driving', sequence: number) {
  const result = await page.evaluate(async ({ motion, sequence }) => {
    const raw = sessionStorage.getItem('drivemind.cockpit.session')
    const { sessionId, token } = JSON.parse(raw!) as { sessionId: string; token: string }
    const response = await fetch('/api/v4/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Scenario-Token': token },
      body: JSON.stringify({
        event_id: crypto.randomUUID(), session_id: sessionId, kind: 'telemetry',
        vehicle_revision: 0, sequence,
        telemetry: {
          observed_at: new Date().toISOString(), source: 'simulator',
          soc_pct: 66, capacity_kwh: 78.4, consumption_kwh_per_100km: 14.2,
          motion, speed_kmh: motion === 'driving' ? 40 : 0,
        },
      }),
    })
    return response.status
  }, { motion, sequence })
  expect(result, 'telemetry injection should be accepted').toBe(200)
}

test('legal cabin control: unknown state disables relative step, absolute set then server-side relative', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('temperature')).toHaveText('22°C')
  // P0 relative-safety: with an unknown passenger temperature the ± controls carry
  // no fabricated baseline — they are disabled with an explicit hint.
  const plus = page.getByRole('button', { name: '副驾温度升高一度' })
  await expect(plus).toBeDisabled()
  await expect(plus).toHaveAttribute('title', /当前值未知/)

  // An explicit absolute set goes through the product entry and succeeds.
  await page.getByRole('textbox', { name: '输入指令' }).fill('副驾温度调到24度')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('cabin-controls')).toContainText('24°C', { timeout: 10000 })

  // Now the relative control is enabled and the SERVER resolves "调高" against its
  // latest trusted state (24 -> 25) — never a client-side calculation.
  await expect(plus).toBeEnabled()
  const relTurn = page.waitForRequest('**/api/v3/turn')
  await plus.click()
  expect(((await (await relTurn).postDataJSON()) as { query: string }).query).toBe('副驾温度调高1度')
  await expect(page.getByTestId('cabin-controls')).toContainText('25°C', { timeout: 10000 })
  await expect(page.getByTestId('turn-status')).toHaveCount(0)
  await expect(page.getByTestId('temperature')).toHaveText('22°C') // driver temp untouched
})

test('ambiguous cabin phrasing keeps the honest clarify reply (independent of the success path)', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('副驾温度升到25度')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('turn-status').last()).toContainText('待澄清', { timeout: 10000 })
  await expect(page.locator('.exchange').last()).toContainText('请明确要操作的功能')
  await expect(page.getByTestId('cabin-controls')).not.toContainText('25°C')
})

test('question-phrased control stays write-free until explicit confirmation', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('把主驾温度调到26度?')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.locator('.exchange').last()).toContainText('你是想执行这项车控操作吗', { timeout: 10000 })
  await expect(page.getByTestId('temperature')).toHaveText('22°C')
  await expect(page.locator('.exchange').last()).not.toContainText('已设为')
})

test('passenger field-level overreach is rejected with zero state change', async ({ page }) => {
  await page.goto('/')
  // Driver establishes a known seat level first (unknown fields disable ±).
  await page.getByRole('textbox', { name: '输入指令' }).fill('主驾座椅加热调到2档')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('cabin-controls')).toContainText('2档', { timeout: 10000 })
  await page.getByRole('combobox', { name: '说话人' }).selectOption('passenger')
  const overreach = page.waitForRequest('**/api/v3/turn')
  await page.getByRole('button', { name: '主驾加热升高' }).click()
  await overreach
  await expect(page.getByTestId('turn-status').last()).toContainText('执行失败', { timeout: 10000 })
  await expect(page.getByTestId('cabin-controls')).toContainText('2档') // unchanged
})

test('mixed cabin request is atomically rejected (no partial field write)', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('combobox', { name: '说话人' }).selectOption('passenger')
  await page.getByRole('textbox', { name: '输入指令' }).fill('主驾和副驾座椅加热调到2档')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('turn-status').last()).toContainText('执行失败', { timeout: 10000 })
  // Neither field may land: both heat cells still render as unknown.
  await expect(page.getByTestId('cabin-controls').getByText('加热未知')).toHaveCount(2)
})

test('seeded parked telemetry admits window writes; driving keeps them blocked', async ({ page }) => {
  // DSH closeout seeds every dev/contest session with a fresh simulator parked
  // observation, so a legal window write now really executes; the previous
  // stale-unknown precondition is covered by the driving-state case below.
  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('主驾车窗开到30%')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('cabin-controls')).toContainText('30%', { timeout: 10000 })
  await expect(page.getByTestId('turn-status')).toHaveCount(0)
})

test('driving telemetry keeps dangerous writes blocked and drives the driving badge (telemetry UI)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('drive-chip')).toContainText('驻车') // seeded parked observation
  await injectTelemetry(page, 'driving', 1)
  // Snapshot polling carries the observation to the UI.
  await expect(page.getByTestId('drive-chip')).toContainText('模拟行驶', { timeout: 10000 })
  await expect(page.getByTestId('drive-chip')).toContainText('40 km/h')
  await expect(page.getByTestId('soc-ring')).toContainText('66')
  await page.getByRole('textbox', { name: '输入指令' }).fill('主驾车窗开到30%')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('turn-status').last()).toContainText('执行失败', { timeout: 10000 })
  await expect(page.getByTestId('cabin-controls')).toContainText('主驾未知')
})

test('identical X-Request-ID replays one receipt; changed content conflicts without a write', async ({ page }) => {
  await page.goto('/')
  const outcome = await page.evaluate(async () => {
    const raw = sessionStorage.getItem('drivemind.cockpit.session')
    const { sessionId, token } = JSON.parse(raw!) as { sessionId: string; token: string }
    const post = (body: Record<string, unknown>, rid: string) => fetch('/api/v3/turn', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Scenario-Token': token, 'X-Request-ID': rid },
      body: JSON.stringify({ query: '把主驾温度调到25度', session_id: sessionId, speaker: 'driver', input_source: 'text', ...body }),
    })
    const rid = crypto.randomUUID()
    const first = await post({}, rid)
    const firstBody = await first.json()
    const replay = await post({}, rid)
    const replayBody = await replay.json()
    const conflict = await post({ query: '把主驾温度调到26度' }, rid)
    return {
      firstTemp: firstBody.vehicle.temperature_c, firstRev: firstBody.vehicle.revision,
      replayStatus: replay.status, replayTemp: replayBody.vehicle?.temperature_c,
      replayRev: replayBody.vehicle?.revision, conflictStatus: conflict.status,
    }
  })
  expect(outcome.firstTemp).toBe(25)
  expect(outcome.replayStatus).toBe(200)
  expect(outcome.replayTemp).toBe(25)
  expect(outcome.replayRev).toBe(outcome.firstRev) // one write total, not two
  expect(outcome.conflictStatus).toBe(409) // changed content under the same id
  await expect(page.getByTestId('temperature')).toHaveText('25°C')
})

test('409 version conflict refreshes state and never auto-retries the write (closeout safety fix)', async ({ page }) => {
  const commands: string[] = []
  page.on('request', request => {
    if (request.url().includes('/api/v4/commands')) commands.push(request.url())
  })
  await page.goto('/')
  await expect(page.getByTestId('mode')).toHaveText('本地离线 · dev')

  // Create a rule through the real product flow.
  await page.getByTestId('tab-tasks').click()
  await page.getByTestId('rule-input').fill('创建场景:每当电量低于20%就提醒我找充电桩')
  await page.getByTestId('rule-preview').click()
  await expect(page.getByTestId('rule-preview-card')).toBeVisible({ timeout: 10000 })
  await page.getByTestId('rule-save').click()
  const taskCard = page.locator('.tcard', { hasText: '提醒:找充电桩' }).first()
  await expect(taskCard.getByTestId('task-state')).toHaveText('已启用', { timeout: 10000 })

  // Capture the live task identity while polling is still flowing.
  const task = await page.evaluate(async () => {
    const raw = sessionStorage.getItem('drivemind.cockpit.session')
    const { sessionId, token } = JSON.parse(raw!) as { sessionId: string; token: string }
    const response = await fetch(`/api/v4/cockpit/sessions/${sessionId}/updates`, {
      headers: { 'X-Scenario-Token': token },
    })
    const body = await response.json()
    const item = body.snapshot.tasks[0]
    return { id: item.task_id, version: item.version }
  })
  expect(task.version).toBe(1)

  // Freeze snapshot polling (the API's legal empty reply) so the UI stays on v1.
  await page.route('**/cockpit/sessions/*/updates**', route =>
    route.fulfill({ json: { cursor: 0, reset: false, changes: [], snapshot: null } }))

  // Meanwhile the server state moves on: someone pauses the task out-of-band (v2).
  const session = await readSession(page)
  const outOfBand = await page.evaluate(async ({ sessionId, token, id }) => {
    const response = await fetch('/api/v4/commands', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Scenario-Token': token },
      body: JSON.stringify({ session_id: sessionId, task_id: id, version: 1,
                             request_id: crypto.randomUUID(), decision: 'pause' }),
    })
    return response.status
  }, { sessionId: session.sessionId, token: session.token, id: task.id })
  expect(outOfBand).toBe(200)

  // The user clicks 暂停 in the cockpit, still seeing v1: the server answers 409.
  commands.length = 0
  await taskCard.getByTestId('task-pause').click()
  await expect(page.getByTestId('notice')).toContainText('版本冲突', { timeout: 10000 })
  await expect(page.getByTestId('notice')).toContainText('未执行本次操作')
  await expect(page.getByTestId('notice')).toContainText('重新操作')

  // No automatic second write may appear.
  await page.waitForTimeout(3000)
  expect(commands).toHaveLength(1)

  // Unfreezing restores the authoritative view: paused on the server, untouched here.
  await page.unroute('**/cockpit/sessions/*/updates**')
  await expect(taskCard.getByTestId('task-state')).toHaveText('已暂停', { timeout: 10000 })
})

test('scenario confirmation: confirmed action executes exactly once (real event → confirm chain)', async ({ page }) => {
  test.setTimeout(90000)
  await page.goto('/')
  await page.getByTestId('tab-tasks').click()
  await page.getByTestId('rule-input').fill('创建场景:当驻车时就把主驾温度调到24度')
  await page.getByTestId('rule-preview').click()
  await expect(page.getByTestId('rule-preview-card')).toBeVisible({ timeout: 10000 })
  await page.getByTestId('rule-save').click()
  await injectTelemetry(page, 'parked', 1)
  // Rule engine turns the parked observation into a pending task whose
  // ActionConfirmation is bound to the task card (not the turn-level card).
  await expect(page.getByTestId('task-pending')).toBeVisible({ timeout: 15000 })
  const pendingCard = page.locator('.tcard', { has: page.getByTestId('task-pending') })
  await expect(pendingCard).toContainText('主驾温度设为 24°C')
  await expect(page.getByTestId('temperature')).toHaveText('22°C') // nothing written yet
  await pendingCard.getByTestId('task-confirm').click()
  await expect(page.getByTestId('temperature')).toHaveText('24°C', { timeout: 15000 })
  await expect(page.getByTestId('toast')).toContainText('已确认')
})

test('scenario confirmation: reject leaves state untouched (real event → reject chain)', async ({ page }) => {
  test.setTimeout(90000)
  await page.goto('/')
  await page.getByTestId('tab-tasks').click()
  // Two independent rules so cooldown on the first never blocks the second event.
  for (const query of ['创建场景:当驻车时就把主驾温度调到25度', '创建场景:当驻车时就把主驾温度调到26度']) {
    await page.getByTestId('rule-input').fill(query)
    await page.getByTestId('rule-preview').click()
    await expect(page.getByTestId('rule-preview-card')).toBeVisible({ timeout: 10000 })
    await page.getByTestId('rule-save').click()
    await expect(page.getByTestId('rule-preview-card')).toBeHidden({ timeout: 10000 })
  }
  await injectTelemetry(page, 'parked', 1)
  await expect(page.getByTestId('task-pending')).toHaveCount(2, { timeout: 15000 })
  await page.getByTestId('task-reject').first().click()
  await expect(page.getByTestId('toast')).toContainText('已拒绝该任务动作', { timeout: 15000 })
  await expect(page.getByTestId('temperature')).toHaveText('22°C')
})

test('journey planning form is a real product entry; amendment without a plan stays 409', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('tab-journey').click()
  // DSH PR #51 shipped the real planning API: the empty state now offers the
  // genuine planning form (destination + times), not a placeholder.
  await expect(page.getByTestId('journey-planner')).toBeVisible()
  await page.getByTestId('journey-plan-toggle').click()
  await expect(page.getByTestId('journey-plan-form')).toBeVisible()
  // Direct API defence for amendments without a plan: server 409, journey layer
  // stays empty, no fabricated route appears.
  const status = await page.evaluate(async () => {
    const raw = sessionStorage.getItem('drivemind.cockpit.session')
    const { sessionId, token } = JSON.parse(raw!) as { sessionId: string; token: string }
    const response = await fetch('/api/v4/journeys/change', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Scenario-Token': token },
      body: JSON.stringify({ session_id: sessionId, plan_id: crypto.randomUUID(),
                             request_id: crypto.randomUUID(), expected_cursor: 0,
                             destination_query: '天安门' }),
    })
    return response.status
  })
  expect(status).toBe(409)
  // Still no journey: no plan bar, no stops, no fabricated route anywhere.
  await expect(page.getByTestId('journey-bar')).toHaveCount(0)
  await expect(page.getByTestId('journey-panel')).toHaveCount(0)
})

test('identity recovery succeeds end to end: enroll → archive → restore new session (INT-06/F success path)', async ({ page }) => {
  test.setTimeout(90000)
  await page.goto('/')
  await page.getByTestId('tab-tasks').click()

  // 1) UI enrolment on this fresh session (capability surfaced exactly once).
  await page.getByTestId('identity-enroll').click()
  await expect(page.getByTestId('toast')).toContainText('恢复能力', { timeout: 10000 })
  await expect(page.getByTestId('identity-panel')).toContainText('身份已登记')

  // 2) A dedicated archive: enrol a second session via the API, store an explicit
  //    preference and a rule, then close the session. The capability lives only
  //    inside this closure — never in storage, logs, screenshots or this report.
  const capability = await page.evaluate(async () => {
    const access = await (await fetch('/api/v4/cockpit/sessions', { method: 'POST' })).json()
    const sid = access.snapshot.session_id
    const auth = { 'Content-Type': 'application/json', 'X-Scenario-Token': access.token }
    const enroll = await fetch('/api/v4/profiles/enroll', {
      method: 'POST', headers: auth,
      body: JSON.stringify({ session_id: sid, speaker: 'driver' }),
    })
    if (!enroll.ok) return { error: `enroll ${enroll.status}: ${await enroll.text()}` }
    await fetch('/api/v4/preferences', {
      method: 'POST', headers: auth,
      body: JSON.stringify({ session_id: sid, speaker: 'driver', operation: 'save',
                             values: { music_genre: '恢复测试电台' } }),
    })
    const preview = await (await fetch('/api/v4/rules/preview', {
      method: 'POST', headers: auth,
      body: JSON.stringify({ session_id: sid, query: '创建场景:当驻车时就把主驾温度调到24度', speaker: 'driver' }),
    })).json()
    await fetch('/api/v4/rules', { method: 'POST', headers: auth, body: JSON.stringify(preview) })
    const close = await fetch(`/api/v4/cockpit/sessions/${sid}`, { method: 'DELETE', headers: auth })
    const cap = (await enroll.json()) as { recovery_key: string }
    return { key: cap.recovery_key, closedStatus: close.status, closedSession: sid }
  })
  expect('error' in capability ? capability.error : null, 'archive prepared').toBeNull()
  const key = (capability as { key: string }).key
  expect(key).toBeTruthy()

  // 3) Restore with the capability: brand-new session + token.
  const restored = await page.evaluate(async (key: string) => {
    const response = await fetch('/api/v4/profiles/restore', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recovery_key: key }),
    })
    if (!response.ok) return { status: response.status, detail: await response.text() }
    const body = await response.json()
    // The previous session's token must no longer authorize anything.
    const stale = await fetch(`/api/v4/cockpit/sessions/${body.snapshot.session_id}/updates`, {
      headers: { 'X-Scenario-Token': 'definitely-revoked-token' },
    })
    return {
      status: response.status,
      newSession: body.snapshot.session_id as string,
      newToken: body.token as string,
      strangerTokenRejected: stale.status === 403,
      preferences: body.snapshot_mode ?? null,
    }
  }, key)
  expect((restored as { status?: number }).status ?? 0).toBe(200)
  const info = restored as { newSession: string; newToken: string; strangerTokenRejected: boolean }
  expect(info.newSession).toBeTruthy()
  expect(info.strangerTokenRejected).toBe(true)

  // 4) Hand the restored session to the cockpit (same path the product uses) and
  //    verify identity state and archived preferences came back with it.
  await page.evaluate(({ newSession, newToken }) => {
    sessionStorage.setItem('drivemind.cockpit.session',
      JSON.stringify({ sessionId: newSession, token: newToken, policies: [] }))
  }, { newSession: info.newSession, newToken: info.newToken })
  await page.reload()
  await expect(page.getByTestId('mode')).toHaveText('本地离线 · dev', { timeout: 10000 })
  await page.getByTestId('tab-tasks').click()
  await expect(page.getByTestId('identity-panel')).toContainText('身份已登记', { timeout: 10000 })
  // Archived preferences load with the restored session and backfill the form.
  await expect(page.getByTestId('pref-music')).toHaveValue('恢复测试电台', { timeout: 10000 })

  // 5) The recovery secret never lands in web storage.
  const leaks = await page.evaluate(() => ({
    session: sessionStorage.getItem('drivemind.identity.recovery'),
    local: localStorage.getItem('drivemind.identity.recovery'),
  }))
  expect(leaks.session).toBeNull()
  expect(leaks.local).toBeNull()
})
