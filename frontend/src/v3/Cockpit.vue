<script setup lang="ts">
/** DriveMind V3 cockpit page. One shared product entry (/api/v3/turn) drives dialogue,
 * vehicle state, cards, map and voice; the UI reports its real view snapshot so the
 * runtime can resolve references, and every failure is surfaced explicitly. */
import { computed, onMounted, ref } from 'vue'
import type { components } from './contracts'
import DialoguePanel from './components/DialoguePanel.vue'
import MapPanel from './components/MapPanel.vue'
import type { Exchange, MapEntry } from './components/types'
import ResultCard from './components/ResultCard.vue'
import VehiclePanel from './components/VehiclePanel.vue'
import { AUDIO_LIMIT_BYTES, fetchHealth, postAsr, postTts, postTurn, RequestError, type HealthInfo } from './services/api'
import { browserAsrAvailable, browserRecognize, browserSpeak, browserTtsAvailable, createRecorder, stopBrowserSpeak, type Recorder } from './services/speech'
import { WAV_HEADER_BYTES } from './services/wav'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']

const mode = ref<Turn['mode']>()
const peer = ref<HealthInfo['peer']>()
const configured = ref<HealthInfo['configured']>()
const switching = ref(false)
const switchingNotice = ref('')
const modeOptions = [{ mode: 'contest', label: 'Mock模式' }, { mode: 'live', label: '真实模式' }] as const
const turns = ref<Exchange[]>([])
const busy = ref(false)
const notice = ref('')
const selected = ref<string>()
const last = computed(() => turns.value.at(-1)?.answer)
const vehicle = computed(() => last.value?.vehicle)
const view = computed(() => last.value?.view)
const cards = computed(() => Object.entries(view.value?.cards ?? {}))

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
  if (!query.trim() || busy.value || switching.value) return
  const request: TurnRequest = {
    query, session_id: last.value?.session_id, speaker: 'driver',
    input_source: via === 'voice' ? 'transcript' : 'text',
  }
  const displayedView = view.value
  if (displayedView) {
    request.ui = {
      view_id: displayedView.view_id, revision: displayedView.revision,
      visible_ids: visibleIds.value, selected_id: selected.value,
    }
  }

  busy.value = true
  notice.value = ''
  try {
    const answer: Turn = await postTurn(request)
    turns.value.push({ query, via, answer })
    // Compare against the view that WAS displayed: a new view invalidates the old
    // selection, while a resolved reference carries its id over within the same view.
    selected.value = answer.ui_target?.id
      ?? (answer.view?.view_id === displayedView?.view_id ? selected.value : undefined)
    if (answer.status === 'failed') {
      notice.value = `本轮执行失败${answer.error ? '：' + answer.error : ''}，已如实反馈，请重试或换个说法。`
    }
    if (autoSpeak.value) speak(answer.speech)
  } catch (error) {
    notice.value = error instanceof RequestError ? error.message : '请求未取得回复，请检查服务连接。'
  } finally {
    busy.value = false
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
  if (switching.value) return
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
  if (startingMic.value || recognizing.value || switching.value || busy.value) return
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

// ---------------------------------------------------------------- boot
const switchBlocked = computed(() => busy.value || startingMic.value || recognizing.value || switching.value)

async function switchMode(target: 'live' | 'contest') {
  if (switchBlocked.value || !peer.value || target !== peer.value.mode) return
  switching.value = true
  switchingNotice.value = ''
  const health = await fetchHealth(true)
  peer.value = health.peer ?? peer.value
  if (health.mode !== mode.value || health.peer?.mode !== target || !health.peer.ready) {
    switchingNotice.value = '对端服务不可用或模式不匹配，请检查双模式启动窗口后重试。'
    switching.value = false
    return
  }
  cancelRecording()
  stopSpeaking()
  window.location.replace(`http://127.0.0.1:${health.peer.port}/`)
}

onMounted(async () => {
  const health = await fetchHealth(true)
  mode.value = health.mode ?? undefined
  peer.value = health.peer
  configured.value = health.configured
  if (!health.reachable) notice.value = '服务暂未连接，请检查启动窗口。'
})
</script>

<template>
  <div class="cockpit">
    <header class="topbar">
      <div class="brand"><span class="mark" aria-hidden="true">D</span><h1>DriveMind <span>座舱助手</span></h1></div>
      <div class="topbar-status">
        <span v-if="asrCloudDown && browserAsrAvailable" class="chip warn">语音识别：浏览器</span>
        <span v-else-if="asrCloudDown" class="chip warn">语音识别不可用</span>
        <span v-if="ttsCloudDown" class="chip warn">播报：浏览器</span>
        <span v-if="mapData.wgs84Count > 0" class="chip">WGS84×{{ mapData.wgs84Count }}</span>
        <span class="mode" data-testid="mode">{{ mode ? { dev: '本地离线 · dev', live: '真实模式 · live', contest: 'Mock模式 · contest' }[mode] : '模式未确认' }}</span>
      </div>
    </header>

    <section class="mode-bar" aria-label="运行模式">
      <div class="mode-options">
        <button v-for="option in modeOptions" :key="option.mode" type="button"
                :aria-pressed="mode === option.mode" :data-testid="'switch-' + option.mode"
                :disabled="switchBlocked || peer?.mode !== option.mode" @click="switchMode(option.mode)">
          <strong>{{ option.label }}</strong>
          <small>{{ option.mode === 'contest' ? '真实模型 + 模拟业务' : '真实服务优先 · 需 API 配置，可能收费' }}</small>
        </button>
      </div>
      <div class="mode-notes" aria-live="polite">
        <p>两个模式的会话和车辆状态独立。切换会结束录音和播报，指令不会重发。</p>
        <p v-if="switching">正在核对对端服务…</p>
        <p v-else-if="switchingNotice" class="notice" role="alert">{{ switchingNotice }}</p>
        <p v-else-if="!peer">当前是单实例或连接未确认，请使用双模式启动命令启用切换。</p>
        <p v-else-if="!peer.ready" class="notice">对端暂不可用，请检查双模式启动窗口。</p>
        <p v-else-if="switchBlocked">请等当前请求或识别完成后切换。</p>
        <p v-if="mode && mode !== 'dev' && configured && !configured.model" class="notice">DeepSeek 未配置，请在本地设置模型 ID 和 API Key。</p>
        <p v-if="mode === 'live'">车控、音乐和票务仍为模拟。<span v-if="configured && (!configured.map || !configured.location || !configured.speech)" class="notice">部分地图、位置服务或云语音未配置。</span></p>
      </div>
    </section>

    <main class="workspace">
      <DialoguePanel class="dialogue" :turns="turns" :busy="busy || switching" :notice="notice" :speaking="speaking"
                     v-model:auto-speak="autoSpeak" :recording="recording" :recognizing="recognizing || startingMic" :mic-ready="micReady"
                     @submit="send" @mic="micClick" @mic-cancel="cancelRecording" @replay="speak" @stop="stopSpeaking" />

      <aside class="side">
        <VehiclePanel :vehicle="vehicle" @send="query => send(query, 'text')" />
        <MapPanel :entries="mapData.entries" :wgs84-count="mapData.wgs84Count" :selected-id="selected"
                  @select="toggleSelection" />
        <section class="panel" aria-labelledby="results-heading">
          <div class="panel-heading">
            <h2 id="results-heading">本轮结果</h2>
            <small v-if="cards.length > 0">点击条目可作为“这个/第 N 个”指代目标</small>
          </div>
          <p v-if="cards.length === 0" class="empty">完成操作后在这里查看结果。</p>
          <ResultCard v-for="[id, result] in cards" :key="id" :card-id="id" :result="result" :selected-id="selected"
                      @select="toggleSelection" />
        </section>
      </aside>
    </main>
  </div>
</template>
