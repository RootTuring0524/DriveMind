<script setup lang="ts">
/** DriveMind V4 cockpit. One shared product entry (/api/v3/turn) drives dialogue,
 * vehicle state, cards, map and voice; the authoritative cockpit state (vehicle
 * telemetry, journey, tasks, confirmations, speech services) comes from the V4
 * snapshot + cursor polling loop. The UI reports its real view snapshot so the
 * runtime can resolve references, and every failure is surfaced explicitly. */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import type { components } from './contracts'
import DialoguePanel from './components/DialoguePanel.vue'
import IdentityPanel from './components/IdentityPanel.vue'
import SimPanel from './components/SimPanel.vue'
import JourneyPanel from './components/JourneyPanel.vue'
import MapPanel from './components/MapPanel.vue'
import TasksPanel from './components/TasksPanel.vue'
import TechDrawer from './components/TechDrawer.vue'
import type { BusinessItem, Exchange, MapEntry, Speaker } from './components/types'
import ResultCard from './components/ResultCard.vue'
import VehiclePanel from './components/VehiclePanel.vue'
import { AUDIO_LIMIT_BYTES, cancelJourney, cancelTurn, changeJourney, changeRule, decideTurn, enrollProfile, fetchHealth, getPreferences, markNotification, openCockpit, planJourney, postAsr, postTaskCommand, postTts, postTurn, previewRule, readCockpit, replanJourney, RequestError, restoreProfile, revokeProfile, savePreferences, saveRule, simulateDrive, simulateFault, type HealthInfo, type JourneyEditRequest, type RuleChange } from './services/api'
import { browserAsrAvailable, browserRecognize, browserSpeak, browserTtsAvailable, createRecorder, stopBrowserSpeak, type Recorder } from './services/speech'
import { WAV_HEADER_BYTES } from './services/wav'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']
type Snapshot = components['schemas']['CockpitSnapshot']
type Confirmation = components['schemas']['TurnConfirmation']
type Task = components['schemas']['TaskRecord']
type SessionAccess = { sessionId: string; token: string; policies: components['schemas']['ActionPolicy'][] }

const mode = ref<Turn['mode']>()
const configured = ref<HealthInfo['configured']>()
const turns = ref<Exchange[]>([])
const speaker = ref<Speaker>('driver')
const busy = ref(false)
const notice = ref('')
const selected = ref<string>()
const last = computed(() => turns.value.at(-1)?.answer)
const access = ref<SessionAccess>()
const snapshot = ref<Snapshot>()
const localVehicle = ref<Turn['vehicle']>()
const localView = ref<Turn['view']>()
const localPrompt = ref<Confirmation>()
const cursor = ref(0)
let boot: Promise<void> | undefined
let updateTimer: ReturnType<typeof setInterval> | undefined
let updatePending = false
let generation = 0
let disposed = false
const storageKey = 'drivemind.cockpit.session'
const decisionIds = new Map<string, { decision: string; id: string }>()

const vehicle = computed(() => localVehicle.value ?? snapshot.value?.vehicle)
const view = computed(() => localView.value === undefined ? snapshot.value?.view : localView.value)
const telemetry = computed(() => snapshot.value?.telemetry?.telemetry ?? null)
const journey = computed(() => snapshot.value?.journey ?? null)
const journeyStale = computed(() => snapshot.value?.journey_stale ?? false)
const driving = computed(() => telemetry.value?.motion === 'driving')
const confirmations = computed(() => [
  ...(localPrompt.value ? [localPrompt.value] : []),
  ...(snapshot.value?.confirmations ?? []).filter(item => item.confirmation_id !== localPrompt.value?.confirmation_id),
].filter(item => item.vehicle_revision === vehicle.value?.revision))
const tasks = computed(() => snapshot.value?.tasks ?? [])

const effectiveAsr = computed(() => snapshot.value?.services.speech_input.state ?? 'unverified')
const effectiveTts = computed(() => snapshot.value?.services.speech_output.state ?? 'unverified')

/* ---- F4: notifications, cancellations, rules, journey edits, identity ---- */
const notifications = computed(() => snapshot.value?.notifications ?? [])
/** Urgent notifications surface as cockpit banners; the full list lives in the
 * tasks tab with read/dismiss controls. */
const urgentBanners = computed(() =>
  notifications.value.filter(n => !n.dismissed_at && n.priority === 'urgent'
    && new Date(n.expires_at).getTime() > Date.now()))

const previewError = ref('')
const planOutcome = ref<components['schemas']['JourneyPlanOutcome'] | null>(null)
const anomalies = ref<components['schemas']['SimulationAnomaly'][]>([])
const cancelState = ref<'idle' | 'cancelling' | 'cancelled' | 'partially_completed' | 'finished'>('idle')
const cancelOperations = ref<components['schemas']['Operation'][]>([])
const completedSteps = ref<string[]>([])
let activeRequestId: string | null = null
let cancelGeneration = 0

const identityStorageKey = 'drivemind.identity.driver.enrolled'
// The enrolment FLAG persists locally; the capability itself never does. A restored
// or revisiting session therefore still shows the registered-identity state.
const enrolled = ref(localStorage.getItem(identityStorageKey) === '1')
const preferences = ref<components['schemas']['Preferences'] | null>(null)
const recoverableTasks = computed(() =>
  (snapshot.value?.tasks ?? []).filter(task => task.recovery != null))

const orders = [
  { value: 'original', label: '原始顺序' },
  { value: 'distance_m', label: '距离由近到远' },
  { value: 'price_cny', label: '价格由低到高' },
  { value: 'rating', label: '评分由高到低' },
] as const
type Order = typeof orders[number]['value']
type Metric = Exclude<Order, 'original'>
const order = ref<Order>('original')
const originalCards = computed(() => Object.entries(view.value?.cards ?? {}))

function metric(item: BusinessItem, key: Metric): number | undefined {
  const value = item.attributes?.[key] ?? (key === 'distance_m' && item.kind === 'route' ? item.distance_m : null)
  return typeof value === 'number' ? value : undefined
}

const availableOrders = computed(() => orders.filter(({ value }) =>
  value === 'original' || originalCards.value.some(([, card]) =>
    (card.data?.items ?? []).filter(item => metric(item, value) !== undefined).length >= 2,
  ),
))
const cards = computed(() => {
  const key = order.value
  if (key === 'original') return originalCards.value
  return originalCards.value.map(([id, card]): [string, typeof card] => {
    if (!card.data) return [id, card]
    const items = [...card.data.items].sort((left, right) => {
      const a = metric(left, key)
      const b = metric(right, key)
      if (a === undefined) return b === undefined ? 0 : 1
      if (b === undefined) return -1
      return key === 'rating' ? b - a : a - b
    })
    return [id, { ...card, data: { ...card.data, items } }]
  })
})

/** Reported in real display order; ids match the runtime's `步骤ID.业务ID` scheme. */
const visibleIds = computed(() => cards.value.flatMap(([id, card]) =>
  card.data?.items.length ? card.data.items.map(item => `${id}.${item.id}`) : [id],
))

function attrNumber(item: BusinessItem, key: string): number | undefined {
  const value = item.attributes?.[key]
  return typeof value === 'number' ? value : undefined
}

function attrTrue(item: BusinessItem, key: string): boolean {
  return item.attributes?.[key] === true
}

function routeBadges(item: BusinessItem): string[] {
  if (item.kind !== 'route') return []
  const badges: string[] = []
  if (attrTrue(item, 'recommended')) badges.push('推荐')
  if (attrTrue(item, 'fastest')) badges.push('最快')
  if (attrTrue(item, 'shortest')) badges.push('最短')
  if (attrTrue(item, 'fewest_tolls')) badges.push('少收费')
  if (attrTrue(item, 'no_highway')) badges.push('不走高速·推断')
  return badges.length ? badges : ['备选']
}

const mapData = computed(() => {
  const entries: MapEntry[] = []
  let wgs84Count = 0
  for (const [stepId, card] of cards.value) {
    for (const item of card.data?.items ?? []) {
      const refId = `${stepId}.${item.id}`
      if (item.kind === 'route') {
        if (item.geometry.crs !== 'gcj02' || item.geometry.points.length < 2) {
          wgs84Count += item.geometry.crs === 'wgs84' ? 1 : 0
          continue
        }
        entries.push({
          refId, kind: 'route', label: item.label, source: item.source,
          longitude: item.geometry.points[0].longitude, latitude: item.geometry.points[0].latitude,
          path: item.geometry.points.map(point => [point.longitude, point.latitude] as [number, number]),
          routeIndex: attrNumber(item, 'route_index'),
          distanceM: item.distance_m,
          durationS: item.duration_s,
          badges: routeBadges(item),
          tollsCny: attrNumber(item, 'tolls_cny'),
        })
      } else if (item.kind === 'poi' || item.kind === 'dining') {
        if (item.location.crs !== 'gcj02') {
          wgs84Count += 1
          continue
        }
        entries.push({
          refId, kind: item.kind, label: item.label, source: item.source,
          longitude: item.location.longitude, latitude: item.location.latitude,
        })
      }
    }
  }
  return { entries, wgs84Count }
})

/** Route index reported by the server; display order is only a fallback. */
function routeIndexFromRef(refId: string): number | undefined {
  for (const [stepId, card] of cards.value) {
    for (const item of card.data?.items ?? []) {
      if (item.kind !== 'route') continue
      if (`${stepId}.${item.id}` === refId) {
        return attrNumber(item, 'route_index')
      }
    }
  }
  return undefined
}

function defaultRouteRef(view?: Turn['view'] | null): string | undefined {
  if (!view) return undefined
  let first: string | undefined
  for (const [stepId, card] of Object.entries(view.cards ?? {})) {
    for (const item of card.data?.items ?? []) {
      if (item.kind !== 'route') continue
      const refId = `${stepId}.${item.id}`
      first ??= refId
      if (attrTrue(item, 'selected')) return refId
    }
  }
  return first
}

function selectRoute(refId: string) {
  const index = routeIndexFromRef(refId)
  if (index === undefined || busy.value || selected.value === refId) return
  selected.value = refId
  // Reuse the public turn endpoint: the server resolves this deterministically
  // from the saved candidate set (no model, no extra AMap request).
  void send(`选择第${index}条路线`, 'text')
}

function toggleSelection(id: string) {
  if (routeIndexFromRef(id) !== undefined) {
    selectRoute(id)
    return
  }
  selected.value = selected.value === id ? undefined : id
}

// ---------------------------------------------------------------- tabs & dock
const activeTab = ref<'chat' | 'tasks' | 'journey'>('chat')
const pendingTask = ref<string | null>(null)
const toastText = ref('')
let toastTimer: ReturnType<typeof setTimeout> | undefined
function toast(text: string) {
  toastText.value = text
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastText.value = '' }, 2600)
}
const clock = ref(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))
let clockTimer: ReturnType<typeof setInterval> | undefined

async function runTaskCommand(task: Task, decision: 'confirm' | 'reject' | 'pause' | 'resume' | 'cancel', confirmationId?: string) {
  const session = access.value
  if (!session) {
    notice.value = '座舱会话未建立,暂不能操作任务。'
    return
  }
  pendingTask.value = task.task_id
  try {
    await postTaskCommand({
      session_id: session.sessionId, task_id: task.task_id, version: task.version,
      request_id: crypto.randomUUID(), decision,
      confirmation_id: confirmationId ?? null,
    }, session.token)
    toast({
      confirm: '已确认,任务由服务端执行。', reject: '已拒绝该任务动作。',
      pause: '任务已暂停。', resume: '任务已恢复。', cancel: '任务已取消。',
    }[decision])
    await syncCockpit(true)
  } catch (error) {
    if (error instanceof RequestError && error.status === 409) {
      // Version conflict is a SAFETY conflict, never an automatic retry: the UI must
      // not silently re-issue the decision against a newer version, mint a fresh
      // request id, or inherit the user's earlier confirmation. Refresh the
      // authoritative state and require an explicit new user action.
      notice.value = '任务状态已变化(版本冲突),未执行本次操作。已加载服务端最新状态,请核对后重新操作;如需执行将重新确认。'
    } else if (error instanceof RequestError && error.status === 404) {
      notice.value = '任务不存在或已被清理,请刷新确认。'
    } else {
      notice.value = error instanceof RequestError ? error.message : '任务指令未取得回执,请检查连接。'
    }
    await syncCockpit(true)
  } finally {
    pendingTask.value = null
  }
}

/* ---------------- F4: cooperative cancel (INT-06) ----------------
 * Cancel goes to the server with the ORIGINAL request id; the receipt drives the UI
 * state. A front-end abort never masquerades as a server-side cancellation. */
async function cancelActiveTurn() {
  const session = access.value
  if (!session || !activeRequestId || busy.value === false) return
  const started = ++cancelGeneration
  cancelState.value = 'cancelling'
  try {
    const receipt = await cancelTurn(session.sessionId, activeRequestId, session.token)
    if (started !== cancelGeneration || disposed) return
    cancelState.value = receipt.state
    cancelOperations.value = receipt.operations ?? []
    completedSteps.value = receipt.completed_steps ?? []
    if (receipt.snapshot_cursor) cursor.value = Math.max(cursor.value, receipt.snapshot_cursor)
    if (receipt.state === 'partially_completed') {
      notice.value = `已部分完成:${receipt.completed_steps?.length ?? 0} 步已提交,其余已取消。`
      void syncCockpit(true)
    } else if (receipt.state === 'cancelled') {
      notice.value = '本轮已取消,未提交任何操作。'
      busy.value = false
    } else if (receipt.state === 'finished') {
      notice.value = '本轮在取消前已正常结束。'
      busy.value = false
    }
  } catch (error) {
    if (started !== cancelGeneration) return
    cancelState.value = 'idle'
    notice.value = error instanceof RequestError ? error.message : '取消请求未取得回执,请稍后重试。'
  }
}

/* ---------------- F4: rules (INT-05) ---------------- */
async function previewRuleFrom(query: string) {
  const session = access.value
  if (!session || !query.trim()) return
  previewError.value = ''
  try {
    const rule = await previewRule(session.sessionId, query, speaker.value, session.token)
    ruleDraft.value = rule
  } catch (error) {
    ruleDraft.value = null
    previewError.value = error instanceof RequestError
      ? `无法生成预览:${error.message}`
      : '无法生成预览,请检查连接。'
  }
}

async function saveRuleFrom(rule: components['schemas']['ScenarioRule']) {
  const session = access.value
  if (!session) return
  try {
    await saveRule(rule, session.token)
    ruleDraft.value = null
    toast('场景已保存,触发时需逐次确认。')
    await syncCockpit(true)
  } catch (error) {
    previewError.value = error instanceof RequestError ? error.message : '保存未成功,请重试。'
  }
}

async function replaceRuleFrom(task: Task, rule: components['schemas']['ScenarioRule']) {
  const session = access.value
  if (!session) return
  const command: RuleChange = {
    session_id: session.sessionId, task_id: task.task_id, version: task.version,
    request_id: crypto.randomUUID(), action: 'replace', replacement: rule,
  }
  try {
    await changeRule(command, session.token)
    ruleDraft.value = null
    editingTask.value = null
    toast('场景已替换为新版本。')
    await syncCockpit(true)
  } catch (error) {
    if (error instanceof RequestError && error.status === 409) {
      // Safety conflict: no auto-retry, no fresh id, no inherited approval.
      previewError.value = '任务状态已变化(版本冲突),未替换。已加载服务端最新状态,请核对后重新编辑并确认。'
      await syncCockpit(true)
    } else {
      previewError.value = error instanceof RequestError ? error.message : '替换未成功,请重试。'
    }
  }
}

async function deleteRuleFrom(task: Task) {
  const session = access.value
  if (!session) return
  const command: RuleChange = {
    session_id: session.sessionId, task_id: task.task_id, version: task.version,
    request_id: crypto.randomUUID(), action: 'delete', replacement: null,
  }
  try {
    await changeRule(command, session.token)
    toast('记录已删除。')
    await syncCockpit(true)
  } catch (error) {
    if (error instanceof RequestError && error.status === 409) {
      notice.value = '记录状态已变化(版本冲突),未删除。已加载服务端最新状态,请核对后重新操作。'
    } else {
      notice.value = error instanceof RequestError ? error.message : '删除未成功,请重试。'
    }
    await syncCockpit(true)
  }
}

const ruleDraft = ref<components['schemas']['ScenarioRule'] | null>(null)
const editingTask = ref<Task | null>(null)

/* ---------------- F4: notifications (INT-05) ---------------- */
async function onNotificationOp(notification: components['schemas']['Notification'], operation: 'read' | 'dismiss') {
  const session = access.value
  if (!session) return
  try {
    await markNotification(session.sessionId, notification.notification_id, operation, session.token)
    await syncCockpit(true)
  } catch (error) {
    notice.value = error instanceof RequestError && error.status === 404
      ? '提醒不存在或已过期,请刷新。'
      : error instanceof RequestError ? error.message : '操作未成功,请重试。'
  }
}

/* ---------------- F4: journey amendments (DriveJourney) ---------------- */
async function onJourneyChange(edit: { destinationQuery?: string; arriveBy?: string | null }) {
  const session = access.value
  const journey = snapshot.value?.journey
  if (!session || !journey) return
  const payload: JourneyEditRequest = {
    session_id: session.sessionId, plan_id: journey.plan_id,
    request_id: crypto.randomUUID(), expected_cursor: cursor.value,
  }
  if (edit.destinationQuery) payload.destination_query = edit.destinationQuery
  if (edit.arriveBy) payload.arrive_by = new Date(edit.arriveBy).toISOString()
  try {
    const next = await changeJourney(payload, session.token)
    if (next.cursor >= cursor.value) useSnapshot(next)
    // The server stages AND revalidates: a published plan (edit cleared) is a real
    // success; a retained journey_edit means still awaiting evidence; a stale flag
    // means revalidation failed and the old plan stays.
    if (!next.journey_edit) {
      toast('修改已核验,行程已更新。')
    } else if (next.journey_stale) {
      notice.value = '修订未能通过路线/能源核验,原行程保留;请调整后重试。'
    } else {
      toast('修改已记录,等待服务端重新核验。')
    }
  } catch (error) {
    if (error instanceof RequestError && error.status === 409) {
      // Safety conflict: the edit is dropped (no auto re-stage with a new cursor);
      // the user re-issues the amendment against the refreshed journey.
      notice.value = '行程基线已变化(版本冲突),本次修改未记录。已加载最新行程,请核对后重新修改。'
    } else if (error instanceof RequestError && error.status === 422) {
      // Atomic lifecycle: an explicit validation failure keeps the original plan.
      notice.value = `修改未通过核验(${error.message}),原行程保留;请调整目的地或时间后重试。`
    } else {
      notice.value = error instanceof RequestError ? error.message : '修改未记录,请重试。'
    }
    await syncCockpit(true)
  }
}

async function onCancelJourney() {
  await send('取消当前行程', 'text')
}

/* ---------------- F4 closeout final: DriveJourney planning ---------------- */
async function onJourneyPlan(request: { destinationQuery: string; originQuery?: string; city?: string; departAt: string; arriveBy: string; stopQuery?: string; reservePct?: number }) {
  const session = access.value
  if (!session) { notice.value = '座舱会话未建立,暂不能规划行程。'; return }
  busy.value = true
  try {
    const payload: components['schemas']['JourneyPlanRequest'] = {
      session_id: session.sessionId,
      destination_query: request.destinationQuery,
      depart_at: request.departAt,
      arrive_by: request.arriveBy,
      reserve_pct: request.reservePct ?? 15,
      fixed_order: true,
      ...(request.originQuery ? { origin_query: request.originQuery } : {}),
      ...(request.city ? { city: request.city } : {}),
      stops: request.stopQuery ? [{ query: request.stopQuery, dwell_s: 600, required: true }] : [],
    }
    const outcome = await planJourney(payload, session.token)
    planOutcome.value = outcome.status === 'planned' ? null : outcome
    if (outcome.status === 'planned') {
      toast('路线已规划并发布。')
      await syncCockpit(true)
    } else if (outcome.status === 'needs_clarification') {
      toast('同名地点较多,请在列表中选择。')
    } else {
      notice.value = `行程规划未完成(${outcome.status}):${outcome.explanation}`
    }
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '行程规划未取得结果,请检查连接。'
  } finally {
    busy.value = false
  }
}

async function onPickCandidate(place: components['schemas']['PlaceItem'],
                               base: { destinationQuery: string; departAt: string; arriveBy: string; originQuery?: string; city?: string }) {
  const session = access.value
  if (!session) return
  busy.value = true
  try {
    const outcome = await planJourney({
      session_id: session.sessionId,
      destination: { longitude: place.location.longitude, latitude: place.location.latitude, crs: place.location.crs },
      depart_at: base.departAt, arrive_by: base.arriveBy, reserve_pct: 15, fixed_order: true, stops: [],
      ...(base.originQuery ? { origin_query: base.originQuery } : {}),
      ...(base.city ? { city: base.city } : {}),
    }, session.token)
    planOutcome.value = outcome.status === 'planned' ? null : outcome
    if (outcome.status === 'planned') {
      toast(`已选择「${place.label}」,路线已规划。`)
      await syncCockpit(true)
    } else {
      notice.value = `行程规划未完成(${outcome.status}):${outcome.explanation}`
    }
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '行程规划未取得结果。'
  } finally {
    busy.value = false
  }
}

async function onReplanJourney() {
  const session = access.value
  const journey = snapshot.value?.journey
  if (!session || !journey) return
  busy.value = true
  try {
    const next = await replanJourney(session.sessionId, journey.plan_id, cursor.value, session.token)
    if (next.cursor >= cursor.value) useSnapshot(next)
    if (next.journey_stale) notice.value = '重新计算未通过核验:现有证据不足以支持行程,原行程保留。'
    else toast('已按最新证据重新计算。')
  } catch (error) {
    if (error instanceof RequestError && error.status === 409) {
      notice.value = '行程基线已变化(版本冲突),未重新计算。已加载最新行程,请核对后重试。'
    } else {
      notice.value = error instanceof RequestError ? error.message : '重新计算未取得结果。'
    }
    await syncCockpit(true)
  } finally {
    busy.value = false
  }
}

async function onCancelJourneyReal() {
  const session = access.value
  const journey = snapshot.value?.journey
  if (!session || !journey) return
  busy.value = true
  try {
    const next = await cancelJourney(session.sessionId, journey.plan_id, session.token)
    if (next.cursor >= cursor.value) useSnapshot(next)
    planOutcome.value = null
    toast('行程已取消;同计划的迟到规划结果将被服务端拒绝,不会恢复。')
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '取消未取得回执。'
    await syncCockpit(true)
  } finally {
    busy.value = false
  }
}

/* ---------------- simulation console (dev/contest only) ---------------- */
async function onSimDrive(opts: { distance_km: number; duration_s: number; park: boolean }) {
  const session = access.value
  if (!session || mode.value === 'live') return
  busy.value = true
  try {
    const outcome = await simulateDrive(session.sessionId, opts, session.token)
    if (outcome.snapshot.cursor >= cursor.value) useSnapshot(outcome.snapshot)
    anomalies.value = outcome.anomalies ?? []
    toast(opts.park ? '已模拟驻车。' : '已按模拟模型推进车辆。')
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '模拟未取得结果。'
  } finally {
    busy.value = false
  }
}

async function onSimFault(action: 'inject' | 'clear', code: string) {
  const session = access.value
  if (!session || mode.value === 'live') return
  busy.value = true
  try {
    const outcome = await simulateFault(session.sessionId, action, code, session.token)
    if (outcome.snapshot.cursor >= cursor.value) useSnapshot(outcome.snapshot)
    anomalies.value = outcome.anomalies ?? []
    toast(action === 'inject' ? '已注入模拟异常。' : '已清除模拟异常。')
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '模拟异常操作未取得结果。'
  } finally {
    busy.value = false
  }
}

/* ---------------- F4: identity & preferences (INT-06) ---------------- */
async function onEnroll(speakerWanted: 'driver' | 'passenger') {
  const session = access.value
  if (!session) { notice.value = '会话未建立,无法登记。'; return }
  try {
    const capability = await enrollProfile(session.sessionId, speakerWanted, session.token)
    enrolled.value = speakerWanted === 'driver'
    if (speakerWanted === 'driver') localStorage.setItem(identityStorageKey, '1')
    // The recovery capability is shown exactly once and never persisted by the UI.
    toast(`已登记本地模拟身份。恢复能力(仅显示一次,请自行保存):${capability.recovery_key}`)
    await syncCockpit(true)
  } catch (error) {
    notice.value = error instanceof RequestError && error.status === 409
      ? '登记失败:当前会话已有数据,请使用全新会话登记。'
      : error instanceof RequestError ? error.message : '登记未成功,请重试。'
  }
}

async function onRestore(recoveryKey: string) {
  try {
    const opened = await restoreProfile(recoveryKey)
    access.value = { sessionId: opened.snapshot.session_id, token: opened.token, policies: opened.policies }
    storeAccess(access.value)
    turns.value = []
    localVehicle.value = undefined
    localView.value = undefined
    localPrompt.value = undefined
    decisionIds.clear()
    useSnapshot(opened.snapshot)
    enrolled.value = true
    localStorage.setItem(identityStorageKey, '1')
    toast('已恢复本地档案,开启新会话;未完成任务处于安全暂停。')
    await syncCockpit(true)
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '恢复失败,请核对恢复能力。'
  }
}

async function onRevoke() {
  const session = access.value
  if (!session) return
  try {
    await revokeProfile(session.sessionId, session.token)
    localStorage.removeItem(identityStorageKey)
    enrolled.value = false
    storeAccess()
    access.value = undefined
    snapshot.value = undefined
    turns.value = []
    notice.value = '身份授权已撤销,会话已关闭。可重新发起会话或使用恢复能力另开会话。'
    boot = initializeCockpit()
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '撤销未成功,请重试。'
  }
}

async function refreshPreferences() {
  const session = access.value
  if (!session || !enrolled.value) return
  try {
    preferences.value = await getPreferences(session.sessionId, 'driver', session.token)
  } catch { /* Preferences stay unknown when the profile is absent. */ }
}

async function onPrefSave(values: components['schemas']['Preferences']) {
  const session = access.value
  if (!session) return
  try {
    preferences.value = await savePreferences(session.sessionId, 'driver', 'save', values, session.token)
    toast('偏好已显式保存。')
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '偏好保存未成功。'
  }
}

async function onPrefClear() {
  const session = access.value
  if (!session) return
  try {
    preferences.value = await savePreferences(session.sessionId, 'driver', 'clear', null, session.token)
    toast('偏好已清除。')
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '偏好清除未成功。'
  }
}

// ---------------------------------------------------------------- turn flow
async function send(query: string, via: 'text' | 'voice') {
  if (!query.trim() || busy.value) return
  busy.value = true
  await boot
  generation++
  cancelState.value = 'idle'
  cancelOperations.value = []
  completedSteps.value = []
  const speakerAtSubmit = speaker.value
  const session = access.value
  const request: TurnRequest = {
    query, session_id: session?.sessionId ?? last.value?.session_id, speaker: speakerAtSubmit,
    input_source: via === 'voice' ? 'transcript' : 'text',
  }
  // X-Request-ID drives server-side idempotency AND cooperative cancellation.
  const requestId = crypto.randomUUID()
  activeRequestId = requestId
  const turnHeaders = session?.token
    ? { 'X-Scenario-Token': session.token, 'X-Request-ID': requestId }
    : {}
  const displayedView = view.value
  if (displayedView) {
    // Selected journey markers are a local highlight only — they are not view
    // reference targets and must not be reported as selected_id.
    const reported = selected.value && visibleIds.value.includes(selected.value) ? selected.value : undefined
    request.ui = {
      view_id: displayedView.view_id, revision: displayedView.revision,
      visible_ids: visibleIds.value, selected_id: reported,
    }
  }

  notice.value = ''
  let refreshSnapshot = false
  try {
    const answer: Turn = await postTurn(request, session?.token, requestId)
    refreshSnapshot = answer.snapshot_cursor != null
    if (answer.snapshot_cursor != null) cursor.value = Math.max(cursor.value, answer.snapshot_cursor)
    localVehicle.value = answer.vehicle
    localView.value = answer.view ?? null
    localPrompt.value = answer.confirmation ?? undefined
    turns.value.push({ query, via, speaker: speakerAtSubmit, answer })
    if (answer.view?.view_id === displayedView?.view_id) {
      selected.value = answer.ui_target?.id ?? defaultRouteRef(answer.view) ?? selected.value
    } else {
      selected.value = answer.ui_target?.id ?? defaultRouteRef(answer.view)
      order.value = 'original'
    }
    if (answer.status === 'failed') {
      notice.value = `本轮执行失败${answer.error ? ':' + answer.error : ''},已如实反馈,请重试或换个说法。`
    }
    if (autoSpeak.value) speak(answer.speech)
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '请求未取得回复,请检查服务连接。'
  } finally {
    busy.value = false
    activeRequestId = null
    if ((cancelState.value as string) === 'cancelling') cancelState.value = 'idle'
    if (refreshSnapshot) void syncCockpit(true)
  }
}

async function decide(item: Confirmation, decision: 'confirm' | 'reject' | 'cancel') {
  if (busy.value) return
  busy.value = true
  generation++
  const saved = decisionIds.get(item.confirmation_id)
  const id = saved?.decision === decision ? saved.id : crypto.randomUUID()
  decisionIds.set(item.confirmation_id, { decision, id })
  try {
    const result = await decideTurn({
      session_id: item.session_id, confirmation_id: item.confirmation_id, request_id: id, decision,
    }, access.value?.token)
    decisionIds.delete(item.confirmation_id)
    if (!access.value || result.snapshot_cursor >= cursor.value) {
      localVehicle.value = result.vehicle
      localPrompt.value = result.confirmation ?? undefined
    }
    if (snapshot.value) {
      snapshot.value = { ...snapshot.value,
        confirmations: snapshot.value.confirmations.filter(c => c.confirmation_id !== item.confirmation_id),
      }
    }
    cursor.value = Math.max(cursor.value, result.snapshot_cursor)
    notice.value = {
      completed: '已执行确认的操作。', failed: '确认的操作未能执行。',
      cancelled: '已取消该操作。', rejected: '已拒绝该操作。',
      expired: '确认已过期,请重新提出请求。', stale: '车辆状态已变化,请重新提出请求。',
    }[result.status]
  } catch (error) {
    if (error instanceof RequestError && error.status === 409) {
      // A decision 409 means server state moved or the decision content conflicts:
      // never auto-retry, never mint a replacement id, never inherit the old
      // confirmation. Drop the cached id (the user's next action is a fresh,
      // explicit decision), refresh the authoritative state, and tell the user.
      decisionIds.delete(item.confirmation_id)
      notice.value = '确认状态已变化(版本冲突),本次未执行。已加载服务端最新状态,请核对后重新确认或拒绝。'
    } else {
      notice.value = error instanceof RequestError ? error.message : '未取得确认回执,请检查连接后重试。'
    }
  } finally {
    busy.value = false
    void syncCockpit(true)
  }
}

// ---------------------------------------------------------------- speech output
const speaking = ref(false)
const autoSpeak = ref(false)
let audio: HTMLAudioElement | null = null
let audioUrl: string | null = null
let ttsController: AbortController | null = null
/** Transient backoff after a cloud failure. The authoritative state is the snapshot's
 * services.speech_output — this only gates *when* we are allowed to retry. */
const ttsRetryAt = ref(0)
const ttsFailures = ref(0)

async function speak(text: string) {
  stopSpeaking()
  if (!text.trim()) return
  speaking.value = true
  const cloudUsable = Date.now() >= ttsRetryAt.value
  if (cloudUsable) {
    const controller = new AbortController()
    ttsController = controller
    const blob = await postTts(text, controller.signal)
    if (controller.signal.aborted || ttsController !== controller) return
    ttsController = null
    if (blob) {
      ttsFailures.value = 0
      audioUrl = URL.createObjectURL(blob)
      const playingAudio = new Audio(audioUrl)
      audio = playingAudio
      const endPlayback = () => { if (audio === playingAudio) resetSpeaking() }
      playingAudio.onended = endPlayback
      playingAudio.onerror = endPlayback
      try {
        await playingAudio.play()
        return
      } catch {
        if (audio !== playingAudio) return
        resetSpeaking()
      }
    } else {
      ttsFailures.value += 1
      ttsRetryAt.value = Date.now() + Math.min(300_000, 30_000 * 2 ** (ttsFailures.value - 1))
    }
  }
  if (browserTtsAvailable) {
    browserSpeak(text, () => resetSpeaking())
  } else {
    notice.value = '云端播报不可用且浏览器不支持语音合成,本轮仅保留文字。'
    speaking.value = false
  }
}

function resetSpeaking() {
  speaking.value = false
}

function stopSpeaking() {
  // Per core contract: abort the in-flight synthesize request, pause audio and release its URL.
  ttsController?.abort()
  ttsController = null
  audio?.pause()
  audio = null
  if (audioUrl) {
    URL.revokeObjectURL(audioUrl)
    audioUrl = null
  }
  stopBrowserSpeak()
  speaking.value = false
}

// ---------------------------------------------------------------- speech input
const recording = ref(false)
const recognizing = ref(false)
const startingMic = ref(false)
const micReady = ref(typeof navigator.mediaDevices?.getUserMedia === 'function' || browserAsrAvailable)
const recSeconds = ref(0)
let recorder: Recorder | null = null
let recTimer: ReturnType<typeof setInterval> | undefined
const RECORDING_LIMIT_S = 60
const asrRetryAt = ref(0)
const asrFailures = ref(0)

/** Cloud attempts are gated only by the local failure backoff — the snapshot's
 * service state labels what the user sees and resets recovery (VOICE-03), but a
 * dev substitute or a recovered provider must always get one honest attempt. */
const cloudAsrAllowed = computed(() => Date.now() >= asrRetryAt.value)

const asrChip = computed(() => {
  if (asrFailures.value > 0 && Date.now() < asrRetryAt.value) return { label: '语音识别：浏览器引擎（非本地）', cls: 'amber' }
  if (effectiveAsr.value === 'unavailable') return { label: '语音识别 ● 云端未配置', cls: 'warn' }
  if (effectiveAsr.value === 'degraded') return { label: '语音识别 ● 云端（降级恢复中）', cls: 'amber' }
  if (effectiveAsr.value === 'unverified') return { label: '语音识别 ● 云端（未验证）', cls: 'warn' }
  return { label: '语音识别 ● 云端', cls: 'ok' }
})
const ttsChip = computed(() => {
  if (ttsFailures.value > 0 && Date.now() < ttsRetryAt.value) return { label: '播报：浏览器', cls: 'amber' }
  if (effectiveTts.value === 'unavailable') return { label: '播报 ● 云端未配置', cls: 'warn' }
  if (effectiveTts.value === 'degraded') return { label: '播报 ● 云端（降级恢复中）', cls: 'amber' }
  if (effectiveTts.value === 'unverified') return { label: '播报 ● 云端（未验证）', cls: 'warn' }
  return { label: '播报 ● 云端', cls: 'ok' }
})

function micClick() {
  if (startingMic.value || recognizing.value || busy.value) return
  // Barge-in: the microphone preempts any ongoing playback (VOICE-06).
  if (speaking.value) stopSpeaking()
  if (recording.value) {
    finishRecording()
    return
  }
  notice.value = ''
  void startRecording()
}

async function startRecording() {
  startingMic.value = true
  try {
    recorder = await createRecorder()
    if (recorder) {
      recording.value = true
      recSeconds.value = 0
      recTimer = setInterval(() => {
        recSeconds.value += 1
        if (recSeconds.value >= RECORDING_LIMIT_S) finishRecording()
      }, 1000)
    } else if (browserAsrAvailable) await recognizeLive()
    else notice.value = '麦克风不可用,请使用文字输入。'
  } finally {
    startingMic.value = false
  }
}

function stopRecTimer() {
  clearInterval(recTimer)
  recTimer = undefined
}

function finishRecording() {
  if (!recorder) return
  stopRecTimer()
  recognizing.value = true
  const pending = recorder.stop().then(result => recognizeFile(result)).catch(() => {
    recognizing.value = false
    notice.value = '录音处理失败,请重新录音或使用文字输入。'
  })
  recording.value = false
  recorder = null
  void pending
}

function cancelRecording() {
  // Cancel discards the capture and releases the device without uploading anything.
  stopRecTimer()
  recorder?.cancel()
  recording.value = false
  recorder = null
  recognizing.value = false
  recSeconds.value = 0
}

async function recognizeFile(result: { blob: Blob } | null) {
  recognizing.value = true
  try {
    if (!result || result.blob.size <= WAV_HEADER_BYTES) {
      notice.value = '未能录到声音,请再试一次或使用文字输入。'
      return
    }
    if (result.blob.size > AUDIO_LIMIT_BYTES) {
      notice.value = '录音超过 5MB 上限,请缩短后重试或使用文字输入。'
      return
    }
    const cloudAllowed = cloudAsrAllowed.value
    const outcome = cloudAllowed
      ? await postAsr(result.blob)
      : { status: 'missing' as const, reason: '云端退避中' }
    if (outcome.status === 'ok') {
      asrFailures.value = 0
      asrRetryAt.value = 0
      await send(outcome.transcript, 'voice')
      return
    }
    if (outcome.status === 'unavailable' || outcome.status === 'missing') {
      asrFailures.value += 1
      asrRetryAt.value = Date.now() + Math.min(300_000, 30_000 * 2 ** (asrFailures.value - 1))
      notice.value = `云端识别暂不可用(${outcome.reason}),已切换浏览器引擎识别,请再次点击麦克风说话。`
      if (browserAsrAvailable) await recognizeLive()
      else notice.value += '浏览器引擎也不可用,请使用文字输入。'
    }
  } finally {
    recognizing.value = false
  }
}

async function recognizeLive() {
  recognizing.value = true
  try {
    const result = await browserRecognize()
    if (result?.transcript) await send(result.transcript, 'voice')
    else notice.value = '未能识别到内容,请再试一次或使用文字输入。'
  } finally {
    recognizing.value = false
  }
}

// ---------------------------------------------------------------- boot and reconnect
function useSnapshot(next: Snapshot) {
  if (view.value?.view_id !== next.view?.view_id) selected.value = undefined
  snapshot.value = next
  cursor.value = next.cursor
  localVehicle.value = undefined
  localView.value = undefined
  localPrompt.value = undefined
  const ids = new Set(next.confirmations.map(item => item.confirmation_id))
  for (const id of decisionIds.keys()) if (!ids.has(id)) decisionIds.delete(id)
  // Server-observed speech health overrides the local backoff so a recovered cloud
  // service is retried immediately (the F1 latch defect fix).
  if (next.services.speech_input.state === 'ready') {
    asrFailures.value = 0
    asrRetryAt.value = 0
  }
  if (next.services.speech_output.state === 'ready') {
    ttsFailures.value = 0
    ttsRetryAt.value = 0
  }
}

function storeAccess(value?: SessionAccess) {
  try {
    if (value) sessionStorage.setItem(storageKey, JSON.stringify(value))
    else sessionStorage.removeItem(storageKey)
  } catch { /* The cockpit still works if browser storage is unavailable. */ }
}

async function initializeCockpit() {
  try {
    const stored = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null') as SessionAccess | null
    if (stored?.sessionId && stored.token) {
      try {
        const resumed = await readCockpit(stored.sessionId, stored.token)
        if (disposed) return
        if (resumed.snapshot) {
          access.value = stored
          useSnapshot(resumed.snapshot)
          return
        }
      } catch (error) {
        if (!(error instanceof RequestError) || error.status !== 403) throw error
        storeAccess()
        notice.value = '先前会话已失效,请重新提出需要执行的请求。'
      }
    }
    const opened = await openCockpit()
    if (disposed) return
    access.value = { sessionId: opened.snapshot.session_id, token: opened.token, policies: opened.policies }
    storeAccess(access.value)
    useSnapshot(opened.snapshot)
  } catch { /* Retain compatibility with the standalone V3 turn endpoint. */ }
}

async function syncCockpit(full = false) {
  const session = access.value
  if (!session || updatePending || disposed) return
  const started = generation
  updatePending = true
  try {
    const result = await readCockpit(session.sessionId, session.token, full ? undefined : cursor.value)
    if (!disposed && started === generation && result.snapshot && result.cursor >= cursor.value) {
      useSnapshot(result.snapshot)
    }
  } catch (error) {
    if (error instanceof RequestError && error.status === 403 && started === generation && !disposed) {
      access.value = undefined
      storeAccess()
      turns.value = []
      snapshot.value = undefined
      localVehicle.value = undefined
      localView.value = undefined
      localPrompt.value = undefined
      decisionIds.clear()
      cursor.value = 0
      selected.value = undefined
      notice.value = '会话已失效,请重新提出需要执行的请求。'
      boot = initializeCockpit()
    }
  } finally {
    updatePending = false
  }
}

onMounted(async () => {
  boot = initializeCockpit()
  await boot
  // Enrolled identities load their explicit preferences with the session, so a
  // restored/revisiting cockpit shows what the occupant actually saved.
  void refreshPreferences()
  updateTimer = setInterval(() => void syncCockpit(), 2000)
  clockTimer = setInterval(() => { clock.value = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) }, 15_000)
  const health = await fetchHealth()
  mode.value = health.mode ?? undefined
  configured.value = health.configured
  if (!health.reachable) notice.value = '服务暂未连接,请检查启动窗口。'
})
onUnmounted(() => {
  disposed = true
  clearInterval(updateTimer)
  clearInterval(clockTimer)
  stopRecTimer()
})

// ---------------------------------------------------------------- tech drawer
const drawerOpen = ref(false)
const policies = computed(() => access.value?.policies ?? [])
</script>

<template>
  <div class="cockpit" :class="{ driving }">
    <header class="topbar">
      <div class="brand"><span class="mark" aria-hidden="true">D</span><h1>DriveMind <small>座舱助手</small></h1></div>
      <span class="chip amber" data-testid="drive-chip">● {{ driving ? '模拟行驶' : '驻车' }}<template v-if="driving && telemetry?.speed_kmh != null"> · {{ telemetry.speed_kmh }} km/h</template></span>
      <div class="top-mid">
        <span class="clock">{{ clock }}</span>
        <span class="chip" data-testid="mode">{{ mode ? { dev: '本地离线 · dev', live: '联网服务 · live', contest: '赛事评测 · Mock' }[mode] : '连接未确认' }}</span>
      </div>
      <span class="chip" :class="asrChip.cls" data-testid="asr-state"><span class="dot" aria-hidden="true"></span>{{ asrChip.label }}</span>
      <span class="chip" :class="ttsChip.cls" data-testid="tts-state"><span class="dot" aria-hidden="true"></span>{{ ttsChip.label }}</span>
      <span v-if="mapData.wgs84Count > 0" class="chip">WGS84×{{ mapData.wgs84Count }}</span>
      <button type="button" class="chip" data-testid="tech-open" @click="drawerOpen = true">技术详情</button>
    </header>

    <p v-if="mode && mode !== 'dev' && configured && !configured.model" class="notice setup-notice" role="status">
      DeepSeek 未配置,请检查本地 .env 中的模型 ID 和 API Key。
    </p>
    <p v-if="mode === 'live' && configured && (!configured.map || !configured.location || !configured.speech)"
       class="notice setup-notice" role="status">部分地图、位置服务或云语音未配置。</p>

    <aside class="col-left">
      <VehiclePanel :vehicle="vehicle" :telemetry="telemetry" :energy="journey?.energy ?? null"
                    :driving="driving" :pending="busy ? 'busy' : null" :policies="policies"
                    @send="query => send(query, 'text')" />
    </aside>

    <section class="col-mid" aria-label="地图与出行">
      <MapPanel :entries="mapData.entries" :wgs84-count="mapData.wgs84Count" :selected-id="selected"
                :journey="journey" :journey-stale="journeyStale"
                @select="toggleSelection" />
    </section>

    <aside class="col-right">
      <div v-for="item in confirmations" :key="item.confirmation_id" class="confirm-card"
           :aria-label="'待确认操作 ' + item.tool" data-testid="confirmation-card">
        <div class="ch"><b>{{ item.impact }}</b><span class="risk">需确认</span></div>
        <div class="cd">{{ item.speaker === 'driver' ? '主驾' : '副驾' }}请求 · {{ item.tool }}
          <template v-if="item.condition"> · 条件依据:{{ item.condition.city }}{{ { rain: '下雨', snow: '下雪', clear: '晴', cloudy: '多云', unknown: '天气未知' }[item.condition.observed_weather] }}({{ { real: '真实', simulator: '模拟', mock: '模拟', cache: '缓存' }[item.condition.source] }})</template>
        </div>
        <small class="cd">截止 {{ new Date(item.expires_at).toLocaleTimeString() }} · 过期自动失效,不会默认执行</small>
        <div class="rops">
          <button type="button" class="primary" :disabled="busy" data-testid="confirm-yes" @click="decide(item, 'confirm')">确认执行</button>
          <button type="button" class="ghost" :disabled="busy" data-testid="confirm-reject" @click="decide(item, 'reject')">拒绝</button>
          <button type="button" class="ghost" :disabled="busy" data-testid="confirm-cancel" @click="decide(item, 'cancel')">取消</button>
        </div>
      </div>

      <div v-for="notif in urgentBanners" :key="notif.notification_id" class="banner urgent"
           data-testid="notification-banner">
        <span class="btitle"><span class="dot real" aria-hidden="true"></span>{{ notif.text }}</span>
        <small>紧急 · 有效至 {{ new Date(notif.expires_at).toLocaleTimeString() }}</small>
        <div class="rops">
          <button type="button" class="pill-btn" :disabled="busy" @click="activeTab = 'tasks'">查看任务</button>
          <button type="button" class="pill-btn" :disabled="busy" @click="onNotificationOp(notif, 'dismiss')">忽略</button>
        </div>
      </div>

      <nav class="right-tabs" aria-label="座舱页签">
        <button type="button" class="tab" :class="{ active: activeTab === 'chat' }" data-testid="tab-chat"
                @click="activeTab = 'chat'">助手</button>
        <button type="button" class="tab" :class="{ active: activeTab === 'tasks' }" data-testid="tab-tasks"
                @click="activeTab = 'tasks'">任务<span v-if="tasks.some(t => t.state === 'pending')" class="badge-count">待确认</span></button>
        <button type="button" class="tab" :class="{ active: activeTab === 'journey' }" data-testid="tab-journey"
                @click="activeTab = 'journey'">行程</button>
      </nav>

      <section v-show="activeTab === 'chat'" class="tabpage active" style="display:flex">
        <DialoguePanel :turns="turns" :busy="busy" :notice="notice" :speaking="speaking"
                       v-model:auto-speak="autoSpeak" v-model:speaker="speaker"
                       :recording="recording" :recognizing="recognizing || startingMic" :mic-ready="micReady"
                       :rec-seconds="recSeconds" :recording-limit="RECORDING_LIMIT_S"
                       @submit="send" @mic="micClick" @mic-cancel="cancelRecording" @replay="speak" @stop="stopSpeaking"
                       @tech="drawerOpen = true" />
        <section class="results-block" aria-labelledby="results-heading">
          <div class="panel-heading">
            <h2 id="results-heading" style="font-size:13px">本轮结果</h2>
            <small v-if="cards.length > 0">点击条目可作为“这个/第 N 个”指代目标</small>
          </div>
          <label v-if="availableOrders.length > 1" class="result-order">
            结果排序
            <select v-model="order" :disabled="busy">
              <option v-for="option in availableOrders" :key="option.value" :value="option.value">{{ option.label }}</option>
            </select>
          </label>
          <p v-if="cards.length === 0" class="empty">完成操作后在这里查看结果。</p>
          <ResultCard v-for="[id, result] in cards" :key="id" :card-id="id" :result="result" :selected-id="selected"
                      @select="toggleSelection" />
        </section>
      </section>

      <section v-show="activeTab === 'tasks'" class="tabpage" :class="{ active: activeTab === 'tasks' }" style="display:flex">
        <TasksPanel :tasks="tasks" :notifications="notifications" :busy="busy || pendingTask !== null"
                    :preview="ruleDraft" :preview-error="previewError"
                    @command="runTaskCommand" @preview="previewRuleFrom"
                    @preview-cancel="ruleDraft = null; previewError = ''"
                    @save="saveRuleFrom" @replace="replaceRuleFrom" @delete="deleteRuleFrom"
                    @notification-op="onNotificationOp" />
        <IdentityPanel :busy="busy || pendingTask !== null" :enrolled="enrolled" :speaker="'driver'"
                       :preferences="preferences" :recoverable-tasks="recoverableTasks"
                       @enroll="onEnroll" @restore="onRestore" @revoke="onRevoke"
                       @pref-save="onPrefSave" @pref-clear="onPrefClear" />
        <SimPanel :busy="busy || pendingTask !== null" :live="mode === 'live'" :anomalies="anomalies"
                  @drive="onSimDrive" @fault="onSimFault" />
      </section>

      <section v-show="activeTab === 'journey'" class="tabpage" :class="{ active: activeTab === 'journey' }" style="display:flex">
        <JourneyPanel :journey="journey" :stale="journeyStale" :journey-edit="snapshot?.journey_edit ?? null"
                      :busy="busy" :plan-outcome="planOutcome"
                      @change-journey="onJourneyChange" @cancel-journey="onCancelJourneyReal"
                      @replan="onReplanJourney" @plan="onJourneyPlan" @pick-candidate="onPickCandidate" />
      </section>
    </aside>

    <footer class="dock">
      <div class="dock-quick collapse-on-drive" aria-label="快捷操作">
        <button type="button" @click="send('把主驾温度调到24度', 'text')">❄ 空调</button>
        <button type="button" @click="send('查询上海天气', 'text')">☁ 天气</button>
        <button type="button" @click="send('播放音乐', 'text')">♪ 音乐</button>
        <button type="button" @click="send('下雨的话打开除湿', 'text')">⚙ 场景</button>
      </div>
      <div class="top-mid" style="flex:1;justify-content:flex-start;gap:8px">
        <span class="chip" v-if="journey">持续行程进行中 · 独立于对话结果</span>
        <span class="chip warn" v-if="journeyStale">行程基线过期</span>
        <template v-if="busy">
          <span class="chip info" data-testid="cancel-state">{{ ({ cancelling: '取消中…', cancelled: '已取消', partially_completed: '部分完成', finished: '已结束' } as Record<string, string>)[cancelState] ?? '' }}</span>
          <button type="button" class="chip warn" style="cursor:pointer" data-testid="turn-cancel"
                  :disabled="cancelState === 'cancelling'" @click="cancelActiveTurn">取消本轮</button>
        </template>
        <span v-if="cancelState === 'partially_completed'" class="chip warn" data-testid="partial-operations">
          已提交 {{ cancelOperations.length }} 项操作({{ completedSteps.join('、') || '见详情' }})
        </span>
      </div>
    </footer>

    <TechDrawer :turns="turns" :policies="policies" :open="drawerOpen" @close="drawerOpen = false" />
    <p v-if="toastText" class="toast" data-testid="toast">{{ toastText }}</p>
  </div>
</template>
