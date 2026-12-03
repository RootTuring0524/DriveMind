<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { voiceSession } from '../services/speech'
import { errorMessage, post, type Result, type ServerEvent, type V2 } from './api'
import { cockpitConnection } from './connection'
import { isDisplayableTravel, mapMode, type MapMarker } from './amap'
import { musicPlayer } from './music'
import ResultCard from './ResultCard.vue'
import RoutePlot from './RoutePlot.vue'
import './cockpit-v2.css'

const props = defineProps<{ sessionId?: string; musicEnabled: boolean; formal: boolean }>()
defineEmits<{ logout: [] }>()
const operationLabels = { get_weather: '天气查询', plan_route: '路线规划', find_songs: '音乐搜索' }
type ShortcutOperation = keyof typeof operationLabels

const session = props.sessionId ?? crypto.randomUUID()
const player = crypto.randomUUID()
const message = ref('')
const origin = ref('')
const destination = ref('')
const weatherLocation = ref('')
const device = ref<NonNullable<V2['LocationContext-Input']>['device']>(null)
const locating = ref(false)
const locationNotice = ref('')
const recordingId = ref<string>()
const pending = ref(false)
const failure = ref('')
const response = ref<V2['ChatResponse-Output']>()
const responseOperation = ref<ShortcutOperation>()
const turns = ref<{ text: string; reply?: string; status?: string }[]>([])
const dialogue = ref<HTMLElement>()
const view = ref<V2['ServerResultSet']>()
const selection = ref<V2['UIReference']>()
const route = ref<V2['Route-Output']>()
const points = ref<MapMarker[]>([])
const weather = ref<V2['Weather-Output']>()
const routeChoices = ref<V2['Route-Output'][]>([])
const latestSpeech = ref<V2['SpokenReply']>()
let closed = false

function receive(event: ServerEvent) {
  if (event?.type === 'media_playback') music.receive(event)
  if (event?.type === 'ui_result_set' && event.result_set.session_id === session) {
    const incoming = event.result_set
    if (view.value && Date.parse(incoming.created_at) < Date.parse(view.value.created_at)) return
    if (view.value?.view_id === incoming.view_id && incoming.revision < view.value.revision) return
    if (selection.value && (selection.value.view_id !== incoming.view_id || selection.value.revision !== incoming.revision)) {
      selection.value = undefined
    }
    view.value = incoming
  }
}

const { send, vehicle, status, history, start, stop } = cockpitConnection(
  session, player, receive, () => {
    music.disconnect()
    voice.disconnect()
    latestSpeech.value = undefined
  }, () => { if (props.musicEnabled) music.reconnect() }, props.musicEnabled,
)
const music = musicPlayer(session, player, send)
const { state: musicState, pending: musicPending, error: musicError, current: musicCurrent, bound: musicBound } = music
const voice = voiceSession(session, send, (text, id) => {
  message.value = text
  recordingId.value = id
}, music.isAudible)
const { recording, transcribing, speaking, notice } = voice
const playerStatus = { ready: '音频已加载', playing: '正在播放', paused: '已暂停', ended: '播放结束', error: '播放失败', idle: '未选择曲目' }
const labels = { success: '已完成', partial: '部分成功', failed: '失败', clarify: '需要澄清' }
const stepLabels = {
  succeeded: '成功', failed: '失败', denied: '拒绝', condition_false: '条件未满足', dependency_failed: '依赖未满足',
}
const tools: Record<string, string> = {
  get_vehicle_state: '查询车况', set_driver_temperature: '设置主驾温度', set_passenger_temperature: '设置副驾温度',
  set_media_playback: '仿真媒体开关', set_fan_level: '设置风量', set_driver_seat_heating: '座椅加热',
  set_ambient_light: '氛围灯', set_media_volume: '设置媒体音量', set_air_conditioning: '设置空调',
  set_dehumidification: '座舱除湿', set_defog: '风挡除雾', get_weather: '查询天气', find_places: '附近地点',
  resolve_place: '解析地点', plan_route: '规划路线', find_energy_stations: '附近补能', find_songs: '搜索曲目',
  find_playlists: '搜索歌单', control_music: '播放器指令', get_music_state: '读取播放器', preview_song: '模拟试听',
}
const conditions = { clear: '晴', cloudy: '多云', rain: '雨', snow: '雪', fog: '雾', unknown: '未知' }
const steps = computed(() => response.value?.execution?.outcomes.map((outcome, index) => ({
  outcome, name: response.value?.execution?.plan.steps[index]?.call.name,
})) ?? [])
const placeOptions = computed(() => steps.value.flatMap(({ outcome }) => {
  if (outcome.status !== 'succeeded' || !isDisplayableTravel(outcome.result)) return []
  const result = outcome.result
  if (result.kind === 'place_resolution') return result.candidates.map(item => ({
    id: item.entity_id, name: item.name, detail: item.formatted_address, entrances: !/(门|门口|出入口)$/.test(item.name),
  }))
  if (result.kind === 'list') return result.items.flatMap(item => item.kind === 'place' ? [{
    id: item.entity_id, name: item.name, entrances: false,
    detail: [
      item.driving_m != null ? `驾车 ${(item.driving_m / 1000).toFixed(2)} km`
        : item.straight_line_m != null ? `直线 ${(item.straight_line_m / 1000).toFixed(2)} km` : '',
      item.eta_s != null ? `约 ${Math.ceil(item.eta_s / 60)} 分钟` : '',
    ].filter(Boolean).join(' · '),
  }] : [])
  return []
}))
const unexecutedOperation = computed(() => {
  const operation = responseOperation.value
  if (!operation || response.value?.status !== 'success') return
  return steps.value.some(({ name }) => name === operation) ? undefined : operationLabels[operation]
})

const responseLabel = computed(() => {
  if (!response.value) return ''
  if (response.value.status === 'success' && steps.value.length === 1 && steps.value[0].name === 'resolve_place') {
    return '已找到地点'
  }
  return response.value.status === 'success' && !steps.value.length && mapMode() !== 'dev'
    ? '已回复' : labels[response.value.status]
})

onMounted(() => {
  start()
  window.speechSynthesis?.getVoices()
})
onUnmounted(() => {
  closed = true
  voice.cancel()
  voice.stopSpeaking('stop')
  stop()
})

function choose(index: number) {
  const resultSet = view.value
  const entity = resultSet?.visible[index]
  if (!resultSet || !entity) return
  selection.value = { result_set_id: resultSet.result_set_id, view_id: resultSet.view_id,
    revision: resultSet.revision, position: index + 1, entity_id: entity.entity_id }
}

function referenceFor(entityId: string) {
  const resultSet = view.value
  if (!resultSet || Date.parse(resultSet.expires_at) <= Date.now()) return
  const index = resultSet.visible.findIndex(item => item.entity_id === entityId)
  if (index < 0) return
  return { result_set_id: resultSet.result_set_id, view_id: resultSet.view_id, revision: resultSet.revision,
    position: index + 1, entity_id: entityId }
}

function goToPlace(entityId: string, query = '就去这里') {
  const reference = referenceFor(entityId)
  if (reference) void submit(query, { reference })
}

function explainRoute() {
  if (!route.value) return
  const reference = referenceFor(route.value.entity_id)
  if (reference) void submit('路线详情', { reference })
}

function locate() {
  if (!navigator.geolocation) {
    locationNotice.value = '无法读取设备位置。可填写路线起点或天气查询地点。'
    return
  }
  locating.value = true
  locationNotice.value = ''
  navigator.geolocation.getCurrentPosition(({ coords, timestamp }) => {
    device.value = {
      status: 'available', coordinates: { longitude: coords.longitude, latitude: coords.latitude, crs: 'WGS84' },
      captured_at: new Date(timestamp).toISOString(), accuracy_m: coords.accuracy,
    }
    locating.value = false
    locationNotice.value = '已授权设备定位，5 分钟内可用于本会话。'
  }, error => {
    device.value = { status: 'unavailable', reason: error.code === 1 ? 'permission_denied' : error.code === 3 ? 'timeout' : 'unavailable' }
    locating.value = false
    locationNotice.value = '未取得设备位置。可填写路线起点或天气查询地点。'
  }, { timeout: 6000, maximumAge: 0 })
}

function weatherQuery(useManualOrigin = false) {
  if (useManualOrigin) {
    return submit('以我填写的手动路线起点为天气查询地点。', { operation: 'get_weather' })
  }
  const place = weatherLocation.value.trim()
  return submit(place ? `查询这个地点的天气：${place}` : '查询当前位置的天气', { operation: 'get_weather' })
}

async function consume(result: Result) {
  if (!isDisplayableTravel(result)) {
    routeChoices.value = []
    route.value = undefined
    points.value = []
    return
  }
  if (result.kind === 'weather') weather.value = result
  if (result.kind === 'route_options' || result.kind === 'route') {
    routeChoices.value = result.kind === 'route_options' ? result.routes : [result]
    route.value = routeChoices.value[0]
    points.value = []
  } else if (result.kind === 'place_resolution' || result.kind === 'place') {
    routeChoices.value = []
    route.value = undefined
    const locations = result.kind === 'place' ? [result] : result.candidates
    points.value = locations.map(item => ({ location: item.location, label: item.name, source: item.provenance.source }))
  } else if (result.kind === 'list' && result.items.some(item => item.kind === 'place')) {
    routeChoices.value = []
    route.value = undefined
    points.value = result.items.flatMap(item => item.kind === 'place' ? [{ location: item.location, label: item.name, source: item.provenance.source }] : [])
  } else if (result.kind === 'music_dispatch') {
    if (!recording.value && !transcribing.value) {
      voice.stopSpeaking('interrupt')
      await music.apply(result)
    }
  } else if (result.kind === 'music_state') {
    music.receive(result.state)
  }
}

function speakLatest() {
  if (latestSpeech.value && voice.speak(latestSpeech.value)) latestSpeech.value = undefined
}

async function submit(text: string, options: { fromEditor?: boolean; operation?: ShortcutOperation; reference?: V2['UIReference'] } = {}) {
  const query = text.trim()
  if (!query || pending.value || recording.value || transcribing.value) return
  voice.stopSpeaking('interrupt')
  failure.value = ''
  pending.value = true
  const capture = options.fromEditor ? recordingId.value : undefined
  if (options.fromEditor) {
    message.value = ''
    recordingId.value = undefined
  }
  const requestId = crypto.randomUUID()
  const cached = device.value
  if (cached?.status === 'available' && Date.now() - Date.parse(cached.captured_at) > 5 * 60 * 1000) {
    device.value = null
    locationNotice.value = '设备位置已过期，请重新定位或填写查询地点。'
  }
  const location = device.value || origin.value.trim() ? {
    device: device.value, manual_origin: origin.value.trim() ? { kind: 'address' as const, text: origin.value.trim(), city_hint: null } : null,
  } : null
  if (options.operation === 'get_weather') weather.value = undefined
  const turn = { text: query, reply: undefined as string | undefined, status: undefined as string | undefined }
  turns.value = [...turns.value.slice(-19), turn]
  const entry = turns.value[turns.value.length - 1]
  try {
    const payload: V2['ChatRequest-Input'] = {
      request_id: requestId, session_id: session, query, input_source: capture ? 'edited_transcript' : 'text',
      recording_id: capture ?? null, ui: options.reference ?? selection.value ?? null, location,
    }
    const answer = await post<V2['ChatResponse-Output']>('/chat', payload)
    if (closed) return
    if (answer.session_id !== session || answer.request_id !== requestId) throw new Error('服务返回了不匹配的会话。')
    response.value = answer
    responseOperation.value = options.operation
    entry.reply = answer.reply
    entry.status = answer.status
    if (answer.error?.code === 'ui_context_invalid') selection.value = undefined
    latestSpeech.value = answer.speech ?? undefined
    if (answer.speech && capture) speakLatest()
    for (const outcome of answer.execution?.outcomes ?? []) {
      if (outcome.status === 'succeeded') await consume(outcome.result)
    }
  } catch (cause) {
    if (!closed) {
      failure.value = errorMessage(cause)
      entry.reply ??= failure.value
      entry.status ??= 'failed'
    }
  } finally {
    pending.value = false
    await nextTick()
    dialogue.value?.scrollTo({ top: dialogue.value.scrollHeight })
  }
}

function controlMusic(action: V2['MusicControlRequest']['command']) {
  if (recording.value || transcribing.value || notice.value === '等待麦克风授权…') return
  voice.stopSpeaking('interrupt')
  return music.control(action)
}
</script>

<template>
  <div class="s2">
    <header class="s2-top">
      <div class="s2-brand"><span>D</span> DriveMind <small>智能座舱</small></div>
      <div class="s2-top-right">
        <button v-if="formal" type="button" @click="$emit('logout')">退出登录</button>
        <a v-else href="/">经典座舱</a>
        <span class="s2-live" :data-status="status" role="status">
          {{ status === 'live' ? '车况实时同步' : status === 'stale' ? '连接断开 · 状态可能过期' : '正在连接车况' }}
        </span>
      </div>
    </header>
    <main class="s2-grid">
      <section class="s2-card s2-chat" aria-labelledby="s2-chat">
        <h1 id="s2-chat">座舱助手</h1>
        <div ref="dialogue" class="s2-dialogue" aria-live="polite">
          <p v-if="!turns.length" class="s2-empty">可以问天气、规划目的地、查询附近充电站或加油站，也可以调整空调和座椅。</p>
          <div v-for="(turn, index) in turns" :key="index" class="s2-turn">
            <p class="s2-query">{{ turn.text }}</p>
            <p v-if="turn.reply" class="s2-reply" :data-status="turn.status">{{ turn.reply }}</p>
          </div>
          <p v-if="pending" role="status">正在处理…</p>
        </div>
        <form class="s2-compose" @submit.prevent="submit(message, { fromEditor: true })">
          <label for="s2-command">{{ recordingId ? '编辑语音转写' : '给座舱发送指令' }}</label>
          <textarea id="s2-command" v-model="message" rows="2" maxlength="2000" placeholder="例如：我想去合肥工业大学"></textarea>
          <div class="s2-controls">
            <button v-if="!recording" type="button" :disabled="pending || transcribing" @click="voice.start">录音</button>
            <button v-else type="button" @click="voice.finish">完成录音</button>
            <button v-if="recording || transcribing || notice === '等待麦克风授权…'" type="button" @click="voice.cancel">取消</button>
            <button v-if="speaking" type="button" @click="voice.stopSpeaking('stop')">停止播报</button>
            <button v-else-if="latestSpeech" type="button" @click="speakLatest">播报回复</button>
            <button class="s2-primary" type="submit" :disabled="!message.trim() || pending || recording || transcribing">发送</button>
          </div>
          <small v-if="notice || recording || transcribing" role="status">
            {{ recording ? '录音中 · 最长 30 秒' : transcribing ? '正在转写…' : notice }}
          </small>
        </form>
      </section>

      <div class="s2-middle">
        <section class="s2-card s2-map" aria-labelledby="s2-map">
          <div class="s2-title"><h2 id="s2-map">地图与路线</h2><button type="button" :disabled="locating" @click="locate">使用当前定位</button></div>
          <RoutePlot :route="route" :points="points" />
          <p v-if="locationNotice" role="status">{{ locationNotice }}</p>
          <div v-if="placeOptions.length" class="s2-place-choices" aria-label="候选地点">
            <div v-for="(place, index) in placeOptions" :key="place.id" class="s2-place-option">
              <div><strong>{{ index + 1 }} · {{ place.name }}</strong><small v-if="place.detail">{{ place.detail }}</small></div>
              <div class="s2-controls">
                <button v-if="place.entrances" type="button"
                  :disabled="pending || recording || transcribing || !referenceFor(place.id)"
                  :aria-label="`查看${place.name}的入口`" @click="goToPlace(place.id, '查看这个地点的入口')">看入口</button>
                <button type="button" :disabled="pending || recording || transcribing || !referenceFor(place.id)"
                  :aria-label="`前往${place.name}`" @click="goToPlace(place.id)">去这里</button>
              </div>
            </div>
          </div>
          <div v-if="routeChoices.length" class="s2-controls">
            <button v-for="option in routeChoices" :key="option.entity_id" type="button"
              :aria-pressed="option.entity_id === route?.entity_id" @click="route = option">
              {{ (option.distance_m / 1000).toFixed(2) }} km · {{ Math.ceil(option.duration_s / 60) }} 分钟
            </button>
            <button v-if="route" type="button" :disabled="pending || !referenceFor(route.entity_id)"
              @click="explainRoute">说明这条路线</button>
          </div>
          <details v-if="route?.segments.length" class="s2-route-details">
            <summary>道路与分段</summary>
            <ol>
              <li v-for="(segment, index) in route.segments" :key="index">
                {{ segment.instruction || segment.road_name || '路线分段' }}
                <small v-if="segment.distance_m != null"> · {{ segment.distance_m }} 米</small>
              </li>
            </ol>
          </details>
          <div class="s2-route-form">
            <label>手动起点<input v-model="origin" maxlength="100" placeholder="输入出发地址" /></label>
            <label>目的地<input v-model="destination" maxlength="100" placeholder="输入地址或地点" /></label>
            <button type="button" :disabled="pending || !origin.trim() || !destination.trim()"
              @click="submit(`从手动起点 ${origin.trim()} 规划驾车路线到 ${destination.trim()}`, { operation: 'plan_route' })">规划路线</button>
          </div>
        </section>
        <section class="s2-card s2-business" aria-labelledby="s2-business">
          <div class="s2-title"><h2 id="s2-business">执行结果</h2><span v-if="response && !unexecutedOperation" class="s2-tag" :data-status="response.status">{{ responseLabel }}</span></div>
          <p v-if="failure || response?.error" class="s2-error" role="status">{{ failure || response?.error?.message }}</p>
          <p v-if="unexecutedOperation && !failure" class="s2-empty" role="status">{{ mapMode() === 'dev' ? '当前 Mock 模式未执行' : '本轮未执行' }}{{ unexecutedOperation }}</p>
          <p v-else-if="!steps.length && !failure" class="s2-empty">{{ response ? '本轮无工具结果' : '等待指令' }}</p>
          <div v-for="{ outcome, name } in steps" :key="outcome.call_id" class="s2-step">
            <div class="s2-title"><strong>{{ tools[name ?? ''] ?? name }}</strong><small>{{ stepLabels[outcome.status] }}</small></div>
            <ResultCard v-if="outcome.status === 'succeeded'" :result="outcome.result"
              @select="song => controlMusic({ action: 'select', track_id: song.entity_id })" />
            <p v-else-if="'error' in outcome" class="s2-error">{{ outcome.error.message }} · {{ outcome.error.code }}</p>
          </div>
          <div v-if="view?.visible.length" class="s2-controls" aria-label="引用页面结果">
            <button v-for="(entry, index) in view.visible" :key="entry.entity_id" type="button"
              :aria-pressed="selection?.entity_id === entry.entity_id" @click="choose(index)">{{ index + 1 }} · {{ entry.label }}</button>
          </div>
        </section>
      </div>

      <aside class="s2-side">
        <section class="s2-card s2-vehicle" aria-labelledby="s2-vehicle">
          <div class="s2-title"><h2 id="s2-vehicle">车辆状态</h2><small>{{ vehicle ? `版本 ${vehicle.version}` : '等待快照' }}</small></div>
          <div class="s2-temperatures">
            <div><small>主驾驶</small><strong data-testid="s2-driver">{{ vehicle ? vehicle.driver_temperature_c + '°' : '—' }}</strong></div>
            <div><small>副驾驶</small><strong>{{ vehicle ? vehicle.passenger_temperature_c + '°' : '—' }}</strong></div>
          </div>
          <dl>
            <div><dt>速度</dt><dd>{{ vehicle ? vehicle.speed_kph + ' km/h' : '—' }}</dd></div>
            <div><dt>挡位</dt><dd>{{ vehicle?.gear ?? '—' }}</dd></div>
            <div><dt>电量</dt><dd>{{ vehicle ? vehicle.battery_percent + '%' : '—' }}</dd></div>
            <div><dt>风量</dt><dd>{{ vehicle?.fan_level ?? '—' }}</dd></div>
            <div><dt>空调</dt><dd>{{ vehicle ? (vehicle.air_conditioning_on ? '开' : '关') : '—' }}</dd></div>
            <div><dt>座椅加热</dt><dd>{{ vehicle?.driver_seat_heating_level ?? '—' }}</dd></div>
            <div><dt>除湿</dt><dd>{{ vehicle ? (vehicle.dehumidification_on ? '开' : '关') : '—' }}</dd></div>
            <div><dt>除雾</dt><dd>{{ vehicle ? (vehicle.defog_on ? '开' : '关') : '—' }}</dd></div>
          </dl>
          <small v-if="vehicle">仿真车辆 · {{ new Date(vehicle.timestamp).toLocaleTimeString() }}</small>
          <p v-if="history" class="s2-empty">{{ history }}</p>
        </section>

        <section class="s2-card s2-weather" aria-labelledby="s2-weather">
          <div class="s2-title"><h2 id="s2-weather">天气</h2><button type="button" :disabled="pending" @click="weatherQuery()">查询</button></div>
          <label>天气地点<input v-model="weatherLocation" maxlength="100" placeholder="输入城市或地址，留空使用设备定位" /></label>
          <button v-if="origin.trim()" type="button" :disabled="pending" @click="weatherQuery(true)">查询手动起点天气</button>
          <template v-if="weather"><strong>{{ weather.temperature_c }}°C</strong>
            <p>{{ weather.name }} · {{ conditions[weather.condition] }}</p>
            <small>最近一次观测 · {{ weather.provenance.source === 'fixture' ? '固定 Mock' : weather.provenance.provider }} · {{ new Date(weather.provenance.observed_at).toLocaleTimeString() }}</small>
          </template>
          <p v-else class="s2-empty">暂无天气观测</p>
        </section>

        <section v-if="musicEnabled" class="s2-card s2-media" aria-labelledby="s2-media">
          <div class="s2-title"><h2 id="s2-media">音乐</h2><button type="button" @click="music.refresh" :disabled="!musicBound">刷新</button></div>
          <p>{{ musicState?.current_track?.name ?? '未选择曲目' }}</p>
          <small data-testid="music-observed">{{ musicCurrent && musicState ? playerStatus[musicState.status]
            : musicState?.current_track ? '历史曲目 · 请重新选择以播放' : '暂无播放器回执' }}</small>
          <p v-if="musicPending || musicError" role="status">{{ musicError || musicPending }}</p>
          <div class="s2-controls">
            <button type="button" :disabled="!musicCurrent || !musicState?.current_track || !!musicPending || recording || transcribing" @click="controlMusic({ action: 'previous' })">上一首</button>
            <button type="button" :disabled="!musicCurrent || !musicState?.current_track || !!musicPending || recording || transcribing"
              @click="controlMusic({ action: musicState?.status === 'playing' ? 'pause' : 'play' })">{{ musicCurrent && musicState?.status === 'playing' ? '暂停' : '播放' }}</button>
            <button type="button" :disabled="!musicCurrent || !musicState?.current_track || !!musicPending || recording || transcribing" @click="controlMusic({ action: 'next' })">下一首</button>
          </div>
        </section>
      </aside>
    </main>
    <footer class="s2-shortcuts" aria-label="快捷操作">
      <button type="button" :disabled="pending" @click="submit('查询当前车辆状态')">查询车况</button>
      <button type="button" :disabled="pending" @click="submit('将主驾驶空调调到24度')">主驾 24°C</button>
      <button type="button" :disabled="pending" @click="submit('查询当前位置附近的餐厅')">附近餐厅</button>
      <button type="button" :disabled="pending" @click="submit('查找当前位置附近的充电站')">附近充电</button>
      <button v-if="musicEnabled" type="button" :disabled="pending" @click="submit('搜索合成音乐', { operation: 'find_songs' })">搜索音乐</button>
    </footer>
  </div>
</template>
