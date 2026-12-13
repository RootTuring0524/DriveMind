/** V4 cockpit behaviours on top of the frozen public contract: the persistent journey
 * survives ordinary turns, task commands carry version/request-id, speech service
 * health comes from the snapshot and recovers without a reload, and the tech drawer
 * shows real receipts. All network responses are TEST STAND-INS — never real services. */
import { expect, test } from '@playwright/test'
import type { components } from '../../src/v3/contracts'
import { makeTurn, routeAmapStub, routeTurn } from './helpers'

type CockpitSnapshot = components['schemas']['CockpitSnapshot']
type SnapshotUpdate = components['schemas']['SnapshotUpdate']
type CockpitAccess = components['schemas']['CockpitAccess']
type ScenarioSnapshot = components['schemas']['ScenarioSnapshot']
type TaskRecord = components['schemas']['TaskRecord']

const SESSION = crypto.randomUUID()
const TOKEN = 'stand-in-scenario-token'

function gcj02Route(id: string, label: string) {
  return {
    kind: 'route' as const, id, label, source: 'real' as const, provider: 'amap',
    distance_m: 8400, duration_s: 1140,
    geometry: { points: [
      { longitude: 116.32, latitude: 39.85 },
      { longitude: 116.40, latitude: 39.90 },
      { longitude: 116.46, latitude: 39.92 },
    ], crs: 'gcj02' as const },
  }
}

function journeyPlan(): components['schemas']['JourneyPlan'] {
  return {
    plan_id: crypto.randomUUID(), session_id: SESSION,
    vehicle_revision: 3, telemetry_sequence: 5,
    depart_at: '2026-12-13T10:20:00+08:00', arrive_by: '2026-12-13T11:10:00+08:00',
    reserve_pct: 15, required_stops: ['stop-a'], selected_id: 'cand-1',
    candidates: [{
      route: gcj02Route('cand-1', '北京南站 → 天安门'),
      via: [], estimated_kwh: 1.2, remaining_pct: 61, violations: [], unknowns: ['充电价格'],
      legs: [], status: 'conditional', unknown_details: [],
    }],
    energy: {
      vehicle_revision: 3, telemetry_sequence: 5,
      provenance: { kind: 'estimated', degraded: false, unknowns: [] },
      capacity_kwh: 78.4, consumption_kwh_per_100km: 14.2, initial_soc_pct: 68,
      reserve_pct: 15, usable_range_km: 412, assumptions: ['空调开启'],
    },
    stops: [{
      place_id: '彩虹充电站', location: {
        point: { longitude: 116.40, latitude: 39.90, crs: 'gcj02' as const }, source: 'simulator', observed_at: '2026-12-13T10:00:00+08:00',
      },
      dwell_s: 1320, charging: 'unknown', stop_id: 'stop-a', required: true,
    }],
    stop_order: 'fixed',
  }
}

function baseSnapshot(overrides: Partial<CockpitSnapshot> = {}): CockpitSnapshot {
  return {
    session_id: SESSION, cursor: 4, mode: 'dev',
    vehicle: { revision: 3, temperature_c: 24, volume: 30, climate: 'comfort', playing: false },
    telemetry: {
      event_id: crypto.randomUUID(), session_id: SESSION, kind: 'telemetry',
      vehicle_revision: 3, sequence: 5,
      telemetry: {
        observed_at: '2026-12-13T10:24:00+08:00', source: 'simulator',
        soc_pct: 68, capacity_kwh: 78.4, consumption_kwh_per_100km: 14.2,
        motion: 'parked', speed_kmh: 0,
        position: { point: { longitude: 116.32, latitude: 39.85, crs: 'gcj02' as const }, source: 'simulator', observed_at: '2026-12-13T10:24:00+08:00' },
      },
    },
    view: null, journey: null, journey_stale: false,
    tasks: [], confirmations: [],
    services: {
      speech_input: { state: 'ready', observed_at: '2026-12-13T10:00:00+08:00' },
      speech_output: { state: 'ready', observed_at: '2026-12-13T10:00:00+08:00' },
    },
    ...overrides,
  }
}

/** Installs stand-ins for the whole V4 session lifecycle. The update provider is
 * re-evaluated per poll so tests can push snapshot changes mid-test. */
function routeCockpit(page: import('@playwright/test').Page, snapshot: () => CockpitSnapshot) {
  const access: CockpitAccess = { token: TOKEN, snapshot: snapshot(), policies: [{
    tool: 'set_temperature', risk: 'simulated_write', permission: 'explicit_request',
    scenario: 'deny', fields: ['temperature_c'],
  }] }
  void page.route('**/api/v4/cockpit/sessions', route => route.fulfill({ json: access }))
  void page.route('**/api/v4/cockpit/sessions/*/updates**', async route => {
    const current = snapshot()
    const body: SnapshotUpdate = { cursor: current.cursor, reset: false, changes: [], snapshot: current }
    await route.fulfill({ json: body })
  })
}

test('persistent journey stays on the map and in the 行程 tab across ordinary turns', async ({ page }) => {
  routeAmapStub(page)
  const state = { journey: journeyPlan() as components['schemas']['JourneyPlan'] | null, stale: false }
  routeCockpit(page, () => baseSnapshot({ journey: state.journey, journey_stale: state.stale }))
  routeTurn(page, () => makeTurn({ view: null, reply: '上海天气晴。' }))

  await page.goto('/')
  await expect(page.getByTestId('map-journey')).toBeVisible()

  // An ordinary weather turn must NOT wipe the persistent journey layer (MAP-06).
  await page.getByRole('textbox', { name: '输入指令' }).fill('查上海天气')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.locator('.exchange').last()).toContainText('上海天气晴')
  await expect(page.getByTestId('map-journey')).toBeVisible()

  // The 行程 tab shows stops, the energy estimate and the unknown charging fact.
  await page.getByTestId('tab-journey').click()
  await expect(page.getByTestId('journey-panel')).toBeVisible()
  await expect(page.getByTestId('journey-energy')).toContainText('412 km')
  await expect(page.getByTestId('journey-panel')).toContainText('充电 未知')
  await expect(page.getByTestId('journey-panel')).toContainText('有条件成立')

  // Baseline drift is surfaced, never hidden.
  state.stale = true
  await expect(page.getByTestId('journey-stale')).toBeVisible({ timeout: 8000 })
  await expect(page.getByTestId('map-journey-stale')).toBeVisible()
})

test('task decisions go through /api/v4/commands with version and request id', async ({ page }) => {
  routeCockpit(page, () => baseSnapshot({
    tasks: [{
      task_id: crypto.randomUUID(),
      rule: {
        rule_id: crypto.randomUUID(), session_id: SESSION, owner: 'driver',
        all_of: [{ kind: 'soc_below', threshold_pct: 30 }, { kind: 'motion', equals: 'driving' }],
        action: { kind: 'adjust_temperature', delta_c: -1 },
        enabled: true, cooldown_s: 60, expires_at: '2026-12-20T10:00:00+08:00',
        authorization: 'confirm_each',
      },
      state: 'pending', version: 2, updated_at: '2026-12-13T10:24:00+08:00',
      confirmation: {
        confirmation_id: crypto.randomUUID(), session_id: SESSION, task_id: crypto.randomUUID(),
        owner: 'driver', event_id: crypto.randomUUID(), sequence: 5, vehicle_revision: 3,
        action: { kind: 'set_temperature', value_c: 23 }, expires_at: '2026-12-19T10:30:00+08:00',
      },
      notification: { notification_id: crypto.randomUUID(), task_id: crypto.randomUUID(),
        priority: 'normal', text: '是否将模拟主驾温度设为 23°C？', expires_at: '2026-12-19T10:30:00+08:00' },
    }],
  }))
  const commands: unknown[] = []
  await page.route('**/api/v4/commands', async route => {
    commands.push(route.request().postDataJSON())
    const empty: ScenarioSnapshot = {
      session_id: SESSION,
      vehicle: { revision: 3, temperature_c: 24, volume: 30, climate: 'comfort', playing: false },
      latest: null, tasks: [], traces: [],
    }
    await route.fulfill({ json: empty })
  })

  await page.goto('/')
  await page.getByTestId('notification-banner').waitFor()
  await page.getByTestId('tab-tasks').click()
  await expect(page.getByTestId('task-pending')).toBeVisible()

  await page.getByTestId('task-confirm').click()
  await expect(page.getByTestId('toast')).toContainText('已确认')
  expect(commands).toHaveLength(1)
  const command = commands[0] as { task_id: string; version: number; request_id: string; decision: string; confirmation_id?: string | null }
  expect(command.version).toBe(2)
  expect(command.decision).toBe('confirm')
  expect(command.request_id).toMatch(/^[0-9a-f-]{36}$/)
  expect(command.confirmation_id).toMatch(/^[0-9a-f-]{36}$/)
})

test('speech service health recovers from the snapshot without a reload', async ({ page }) => {
  const speechInput: components['schemas']['ServiceHealth'] = {
    state: 'degraded', reason: 'upstream timeout', observed_at: '2026-12-13T10:00:00+08:00',
  }
  routeCockpit(page, () => baseSnapshot({
    services: {
      speech_input: speechInput,
      speech_output: { state: 'ready', observed_at: '2026-12-13T10:00:00+08:00' },
    },
  }))
  await page.goto('/')
  await expect(page.getByTestId('asr-state')).toContainText('降级恢复中')

  // The server observing recovery resets the client state machine (VOICE-03).
  speechInput.state = 'ready'
  speechInput.observed_at = '2026-12-13T10:05:00+08:00'
  await expect(page.getByTestId('asr-state')).toContainText('云端', { timeout: 8000 })
  await expect(page.getByTestId('asr-state')).not.toContainText('降级')
})

test('tech drawer shows the latest receipt and policies without touching the cockpit', async ({ page }) => {
  routeCockpit(page, () => baseSnapshot())
  routeTurn(page, () => makeTurn({
    status: 'success', path: 'fast', latency_ms: 128,
    usage: { llm_calls: 0, input_tokens: null, output_tokens: null, model_attempts: 0 },
    operations: [{
      turn_id: crypto.randomUUID(), step_id: 's1', tool: 'temperature', speaker: 'driver',
      before: { revision: 1, temperature_c: 22, volume: 30, climate: 'comfort', playing: false },
      after: { revision: 2, temperature_c: 24, volume: 30, climate: 'comfort', playing: false },
    }],
  }))

  await page.goto('/')
  await page.getByRole('textbox', { name: '输入指令' }).fill('把主驾温度调到24度')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByTestId('temperature')).toHaveText('24°C', { timeout: 10000 })

  await page.getByTestId('tech-open').click()
  const drawer = page.getByTestId('tech-drawer')
  await expect(drawer).toBeVisible()
  await expect(drawer).toContainText('快路径(零模型)')
  await expect(drawer).toContainText('128 ms')
  await expect(drawer).toContainText('temperature_c: 22 → 24')
  await expect(drawer).toContainText('set_temperature')
  await page.getByTestId('tech-drawer-close').click()
  await expect(drawer).toHaveCount(0)
})

test('driving mode is driven by telemetry and labels itself as simulated', async ({ page }) => {
  const motion = { value: 'driving' as 'driving' | 'parked', speed: 42 }
  routeCockpit(page, () => baseSnapshot({
    telemetry: {
      event_id: crypto.randomUUID(), session_id: SESSION, kind: 'telemetry',
      vehicle_revision: 3, sequence: 6,
      telemetry: {
        observed_at: '2026-12-13T10:24:00+08:00', source: 'simulator',
        soc_pct: 68, motion: motion.value, speed_kmh: motion.speed,
      },
    },
  }))
  await page.goto('/')
  await expect(page.getByTestId('drive-chip')).toContainText('模拟行驶')
  await expect(page.getByTestId('drive-chip')).toContainText('42 km/h')
  await expect(page.locator('.cockpit.driving')).toHaveCount(1)

  motion.value = 'parked'
  await expect(page.getByTestId('drive-chip')).toContainText('驻车', { timeout: 8000 })
  await expect(page.locator('.cockpit.driving')).toHaveCount(0)
})

test('cabin fields without backend tools render read-only, never as buttons', async ({ page }) => {
  routeCockpit(page, () => baseSnapshot({
    vehicle: {
      revision: 3, temperature_c: 24, volume: 30, climate: 'comfort', playing: false,
      cabin: { passenger_temperature_c: 22, fan_pct: 40, driver_heat_level: 2 },
    },
  }))
  await page.goto('/')
  await expect(page.getByText('副驾(未接入控制)')).toBeVisible()
  await expect(page.getByText('分区控制')).toContainText('只读展示')
  // The only writable controls remain the registered four (turn-entry quick controls).
  await expect(page.getByRole('button', { name: '温度降低一度' })).toBeEnabled()
  await expect(page.getByText('副驾(未接入控制)')).not.toContainText('button')
})

test('cockpit layout holds at 1440×900 with three columns', async ({ page }) => {
  routeCockpit(page, () => baseSnapshot())
  routeAmapStub(page)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await expect(page.getByTestId('map-canvas')).toBeVisible()
  await expect(page.getByTestId('tab-chat')).toBeVisible()
  await expect(page.getByTestId('tab-tasks')).toBeVisible()
  await expect(page.getByTestId('tab-journey')).toBeVisible()
  const columns = page.locator('.col-left, .col-mid, .col-right')
  await expect(columns).toHaveCount(3)
  // No horizontal overflow at the acceptance viewport.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})
