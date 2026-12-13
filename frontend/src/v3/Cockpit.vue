<script setup lang="ts">
/** DriveMind V3 cockpit page. One shared product entry (/api/v3/turn) drives dialogue,
 * vehicle state, cards, map and voice; the UI reports its real view snapshot so the
 * runtime can resolve references, and every failure is surfaced explicitly. */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import type { components } from './contracts'
import DialoguePanel from './components/DialoguePanel.vue'
import MapPanel from './components/MapPanel.vue'
import type { BusinessItem, Exchange, MapEntry, Speaker } from './components/types'
import ResultCard from './components/ResultCard.vue'
import VehiclePanel from './components/VehiclePanel.vue'
import { AUDIO_LIMIT_BYTES, decideTurn, fetchHealth, openCockpit, postAsr, postTts, postTurn, readCockpit, RequestError, type HealthInfo } from './services/api'
import { browserAsrAvailable, browserRecognize, browserSpeak, browserTtsAvailable, createRecorder, stopBrowserSpeak, type Recorder } from './services/speech'
import { WAV_HEADER_BYTES } from './services/wav'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']

const mode = ref<Turn['mode']>()
const configured = ref<HealthInfo['configured']>()
const turns = ref<Exchange[]>([])
const speaker = ref<Speaker>('driver')
const busy = ref(false)
const notice = ref('')
const selected = ref<string>()
const last = computed(() => turns.value.at(-1)?.answer)
type Snapshot = components['schemas']['CockpitSnapshot']
type Confirmation = components['schemas']['TurnConfirmation']
type SessionAccess = { sessionId: string; token: string }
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
const confirmations = computed(() => [
  ...(localPrompt.value ? [localPrompt.value] : []),
  ...(snapshot.value?.confirmations ?? []).filter(item => item.confirmation_id !== localPrompt.value?.confirmation_id),
].filter(item => item.vehicle_revision === vehicle.value?.revision))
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

function toggleSelection(id: string) {
  selected.value = selected.value === id ? undefined : id
}

// ---------------------------------------------------------------- turn flow
async function send(query: string, via: 'text' | 'voice') {
  if (!query.trim() || busy.value) return
  busy.value = true
  await boot
  generation++
  const speakerAtSubmit = speaker.value
  const session = access.value
  const request: TurnRequest = {
    query, session_id: session?.sessionId ?? last.value?.session_id, speaker: speakerAtSubmit,
    input_source: via === 'voice' ? 'transcript' : 'text',
  }
  const displayedView = view.value
  if (displayedView) {
    request.ui = {
      view_id: displayedView.view_id, revision: displayedView.revision,
      visible_ids: visibleIds.value, selected_id: selected.value,
    }
  }

  notice.value = ''
  let refreshSnapshot = false
  try {
    const answer: Turn = await postTurn(request, session?.token)
    refreshSnapshot = answer.snapshot_cursor != null
    if (answer.snapshot_cursor != null) cursor.value = Math.max(cursor.value, answer.snapshot_cursor)
    localVehicle.value = answer.vehicle
    localView.value = answer.view ?? null
    localPrompt.value = answer.confirmation ?? undefined
    turns.value.push({ query, via, speaker: speakerAtSubmit, answer })
    if (answer.view?.view_id === displayedView?.view_id) {
      selected.value = answer.ui_target?.id ?? selected.value
    } else {
      selected.value = undefined
      order.value = 'original'
    }
    if (answer.status === 'failed') {
      notice.value = `本轮执行失败${answer.error ? '：' + answer.error : ''}，已如实反馈，请重试或换个说法。`
    }
    if (autoSpeak.value) speak(answer.speech)
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '请求未取得回复，请检查服务连接。'
  } finally {
    busy.value = false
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
      expired: '确认已过期，请重新提出请求。', stale: '车辆状态已变化，请重新提出请求。',
    }[result.status]
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '未取得确认回执，请检查连接后重试。'
  } finally {
    busy.value = false
    void syncCockpit(true)
  }
}

// ---------------------------------------------------------------- speech output
const speaking = ref(false)
const autoSpeak = ref(false)
const ttsCloudDown = ref(false)
let audio: HTMLAudioElement | null = null
let audioUrl: string | null = null
let ttsController: AbortController | null = null

async function speak(text: string) {
  stopSpeaking()
  if (!text.trim()) return
  speaking.value = true
  if (!ttsCloudDown.value) {
    const controller = new AbortController()
    ttsController = controller
    const blob = await postTts(text, controller.signal)
    if (controller.signal.aborted || ttsController !== controller) return
    ttsController = null
    if (blob) {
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
      ttsCloudDown.value = true
    }
  }
  if (browserTtsAvailable) {
    browserSpeak(text, () => resetSpeaking())
  } else {
    notice.value = '云端播报不可用且浏览器不支持语音合成，本轮仅保留文字。'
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
const asrCloudDown = ref(false)
let recorder: Recorder | null = null

function micClick() {
  if (startingMic.value || recognizing.value || busy.value) return
  if (recording.value) {
    finishRecording()
    return
  }
  if (browserAsrAvailable && asrCloudDown.value) {
    void recognizeLive()
    return
  }
  notice.value = ''
  void startRecording()
}

async function startRecording() {
  startingMic.value = true
  try {
    recorder = await createRecorder()
    if (recorder) recording.value = true
    else if (browserAsrAvailable) await recognizeLive()
    else notice.value = '麦克风不可用，请使用文字输入。'
  } finally {
    startingMic.value = false
  }
}

function finishRecording() {
  if (!recorder) return
  recognizing.value = true
  const pending = recorder.stop().then(result => recognizeFile(result)).catch(() => {
    recognizing.value = false
    notice.value = '录音处理失败，请重新录音或使用文字输入。'
  })
  recording.value = false
  recorder = null
  void pending
}

function cancelRecording() {
  // Cancel discards the capture and releases the device without uploading anything.
  recorder?.cancel()
  recording.value = false
  recorder = null
  recognizing.value = false
}

async function recognizeFile(result: { blob: Blob } | null) {
  recognizing.value = true
  try {
    if (!result || result.blob.size <= WAV_HEADER_BYTES) {
      notice.value = '未能录到声音，请再试一次或使用文字输入。'
      return
    }
    if (result.blob.size > AUDIO_LIMIT_BYTES) {
      notice.value = '录音超过 5MB 上限，请缩短后重试或使用文字输入。'
      return
    }
    const outcome = asrCloudDown.value ? { status: 'missing' as const, reason: '' } : await postAsr(result.blob)
    if (outcome.status === 'ok') {
      await send(outcome.transcript, 'voice')
      return
    }
    if (outcome.status === 'unavailable') {
      notice.value = `云端识别不可用（${outcome.reason}），`
      notice.value += browserAsrAvailable ? '改用浏览器识别，请再次点击麦克风说话。' : '请使用文字输入。'
    }
    asrCloudDown.value = true
  } finally {
    recognizing.value = false
  }
}

async function recognizeLive() {
  recognizing.value = true
  try {
    const result = await browserRecognize()
    if (result?.transcript) await send(result.transcript, 'voice')
    else notice.value = '未能识别到内容，请再试一次或使用文字输入。'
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
        notice.value = '先前会话已失效，请重新提出需要执行的请求。'
      }
    }
    const opened = await openCockpit()
    if (disposed) return
    access.value = { sessionId: opened.snapshot.session_id, token: opened.token }
    storeAccess(access.value)
    useSnapshot(opened.snapshot)
  } catch { /* Retain compatibility with the standalone V3 turn endpoint. */ }
}

async function syncCockpit(full = false) {
  const session = access.value
  if (!session || busy.value || updatePending || disposed) return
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
      notice.value = '会话已失效，请重新提出需要执行的请求。'
      boot = initializeCockpit()
    }
  } finally {
    updatePending = false
  }
}

onMounted(async () => {
  boot = initializeCockpit()
  updateTimer = setInterval(() => void syncCockpit(), 2000)
  const health = await fetchHealth()
  mode.value = health.mode ?? undefined
  configured.value = health.configured
  if (!health.reachable) notice.value = '服务暂未连接，请检查启动窗口。'
})
onUnmounted(() => {
  disposed = true
  clearInterval(updateTimer)
})
</script>

<template>
  <div class="cockpit">
    <header class="topbar">
      <div class="brand"><span class="mark" aria-hidden="true">D</span><h1>DriveMind <span>座舱助手</span></h1></div>
      <div class="topbar-status">
        <span v-if="asrCloudDown && browserAsrAvailable" class="chip warn">语音识别：浏览器</span>
        <span v-else-if="asrCloudDown" class="chip warn">语音识别不可用</span>
        <span v-if="ttsCloudDown" class="chip warn">{{ browserTtsAvailable ? '播报：浏览器' : '语音播报不可用' }}</span>
        <span v-if="mapData.wgs84Count > 0" class="chip">WGS84×{{ mapData.wgs84Count }}</span>
        <span class="mode" data-testid="mode">{{ mode ? { dev: '本地离线 · dev', live: '联网服务 · live', contest: '赛事评测 · Mock' }[mode] : '连接未确认' }}</span>
      </div>
    </header>

    <p v-if="mode && mode !== 'dev' && configured && !configured.model" class="notice setup-notice" role="status">
      DeepSeek 未配置，请检查本地 .env 中的模型 ID 和 API Key。
    </p>
    <p v-if="mode === 'live' && configured && (!configured.map || !configured.location || !configured.speech)"
       class="notice setup-notice" role="status">部分地图、位置服务或云语音未配置。</p>

    <main class="workspace">
      <DialoguePanel class="dialogue" :turns="turns" :busy="busy" :notice="notice" :speaking="speaking"
                     v-model:auto-speak="autoSpeak" v-model:speaker="speaker"
                     :recording="recording" :recognizing="recognizing || startingMic" :mic-ready="micReady"
                     @submit="send" @mic="micClick" @mic-cancel="cancelRecording" @replay="speak" @stop="stopSpeaking" />

      <aside class="side">
        <VehiclePanel :vehicle="vehicle" @send="query => send(query, 'text')" />
        <section v-for="item in confirmations" :key="item.confirmation_id" class="panel"
                 :aria-label="'待确认操作 ' + item.tool">
          <h2>待确认操作</h2>
          <p>{{ item.impact }} · {{ item.speaker === 'driver' ? '主驾请求' : '副驾请求' }}</p>
          <p v-if="item.condition">
            {{ item.condition.city }}的天气结果满足条件（{{ { real: '真实', simulator: '模拟', mock: '模拟', cache: '缓存' }[item.condition.source] }}）：{{ { rain: '下雨', snow: '下雪', clear: '晴', cloudy: '多云', unknown: '未知' }[item.condition.observed_weather] }}。
          </p>
          <small>{{ item.tool }} · 截止 {{ new Date(item.expires_at).toLocaleTimeString() }}</small>
          <div>
            <button type="button" :disabled="busy" @click="decide(item, 'confirm')">确认执行</button>
            <button type="button" :disabled="busy" @click="decide(item, 'reject')">拒绝</button>
            <button type="button" :disabled="busy" @click="decide(item, 'cancel')">取消</button>
          </div>
        </section>
        <MapPanel :entries="mapData.entries" :wgs84-count="mapData.wgs84Count" :selected-id="selected"
                  @select="toggleSelection" />
        <section class="panel" aria-labelledby="results-heading">
          <div class="panel-heading">
            <h2 id="results-heading">本轮结果</h2>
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
      </aside>
    </main>
  </div>
</template>
