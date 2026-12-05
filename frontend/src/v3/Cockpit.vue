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
import { AUDIO_LIMIT_BYTES, fetchHealth, postAsr, postTts, postTurn, RequestError } from './services/api'
import { browserAsrAvailable, browserRecognize, browserSpeak, browserTtsAvailable, createRecorder, stopBrowserSpeak, type Recorder } from './services/speech'
import { WAV_HEADER_BYTES } from './services/wav'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']

const mode = ref<Turn['mode']>()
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
  if (!query.trim() || busy.value) return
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
    mode.value = answer.mode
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
  stopSpeaking()
  if (!text.trim()) return
  speaking.value = true
  if (!ttsCloudDown.value) {
    ttsController = new AbortController()
    const blob = await postTts(text, ttsController.signal)
    ttsController = null
    if (blob) {
      audioUrl = URL.createObjectURL(blob)
      audio = new Audio(audioUrl)
      audio.onended = () => resetSpeaking()
      audio.onerror = () => resetSpeaking()
      try {
        await audio.play()
        return
      } catch {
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
const micReady = ref(typeof navigator.mediaDevices?.getUserMedia === 'function' || browserAsrAvailable)
const asrCloudDown = ref(false)
let recorder: Recorder | null = null

function micClick() {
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
  recorder = await createRecorder()
  if (recorder) {
    recording.value = true
    return
  }
  if (browserAsrAvailable) {
    await recognizeLive()
  } else {
    notice.value = '麦克风不可用，请使用文字输入。'
  }
}

function finishRecording() {
  const pending = recorder?.stop().then(result => recognizeFile(result))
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
onMounted(async () => {
  const health = await fetchHealth()
  mode.value = health.mode ?? undefined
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
        <span class="mode" data-testid="mode">{{ mode ? { dev: '本地模拟', live: '联网模式', contest: '赛事评测' }[mode] : '连接中' }}</span>
      </div>
    </header>

    <main class="workspace">
      <DialoguePanel class="dialogue" :turns="turns" :busy="busy" :notice="notice" :speaking="speaking"
                     v-model:auto-speak="autoSpeak" :recording="recording" :recognizing="recognizing" :mic-ready="micReady"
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
