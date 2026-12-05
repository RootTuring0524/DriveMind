<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import type { components } from './contracts'
import ResultCard from './ResultCard.vue'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']

const mode = ref<Turn['mode']>()
const query = ref('')
const busy = ref(false)
const error = ref('')
const turns = ref<{ query: string; answer: Turn }[]>([])
const last = computed(() => turns.value.at(-1)?.answer)
const vehicle = computed(() => last.value?.vehicle)
const cards = computed(() => Object.entries(last.value?.view?.cards ?? {}))
const visibleIds = computed(() => cards.value.flatMap(([id, card]) =>
  card.data ? card.data.items.map(item => `${id}.${item.id}`) : [id],
))
const selected = ref<string>()
function toggleSelection(id: string) {
  selected.value = selected.value === id ? undefined : id
}
const latestLine = ref<HTMLElement>()
const modeLabels = { dev: '本地模拟', live: '联网模式', contest: '赛事评测' }
const climateLabels = { comfort: '舒适', fan: '通风', dry: '除湿' }
const canSpeak = typeof window.speechSynthesis?.speak === 'function'

onMounted(async () => {
  try {
    const response = await fetch('/api/v3/health')
    if (!response.ok) throw new Error()
    mode.value = (await response.json()).mode as Turn['mode']
  } catch {
    error.value = '服务暂未连接，请检查启动窗口。'
  }
})

async function send() {
  const text = query.value.trim()
  if (!text || busy.value) return
  const request: TurnRequest = {
    query: text, session_id: last.value?.session_id, speaker: 'driver', input_source: 'text',
  }
  const view = last.value?.view
  if (view) {
    request.ui = { view_id: view.view_id, revision: view.revision, visible_ids: visibleIds.value,
      selected_id: selected.value }
  }

  busy.value = true
  error.value = ''
  try {
    const response = await fetch('/api/v3/turn', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    })
    if (!response.ok) throw new Error()
    const answer: Turn = await response.json()
    turns.value.push({ query: text, answer })
    mode.value = answer.mode
    query.value = ''
    selected.value = answer.view?.view_id === view?.view_id ? (answer.ui_target?.id ?? selected.value) : undefined
    await nextTick()
    latestLine.value?.scrollIntoView({ block: 'nearest', behavior: 'instant' })
  } catch {
    error.value = '请求未取得回复，请检查服务连接。'
  } finally {
    busy.value = false
  }
}

function speak(text: string) {
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'zh-CN'
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(utterance)
}
</script>

<template>
  <div class="cockpit">
    <header class="topbar">
      <div class="brand"><span class="mark" aria-hidden="true">D</span><h1>DriveMind <span>座舱助手</span></h1></div>
      <span class="mode">{{ mode ? modeLabels[mode] : '连接中' }}</span>
    </header>

    <main class="workspace">
      <section class="panel dialogue" aria-labelledby="dialogue">
        <h2 id="dialogue">对话</h2>
        <div class="thread" role="log" aria-label="座舱对话">
          <div v-if="turns.length === 0" class="welcome">
            <h3>今天想做什么？</h3>
            <p>调节空调、查看城市天气，或安排多个操作。</p>
            <button type="button" @click="query = '把主驾驶空调调到24度'">设置空调温度</button>
            <button type="button" @click="query = '查上海天气，然后播放音乐'">查询天气与音乐</button>
          </div>
          <div v-for="turn in turns" :key="turn.answer.turn_id" class="exchange">
            <p class="question">{{ turn.query }}</p>
            <div class="answer">
              <p>{{ turn.answer.reply }}</p>
              <button v-if="canSpeak" type="button" @click="speak(turn.answer.speech)">播报</button>
            </div>
          </div>
          <div ref="latestLine"></div>
        </div>
        <form class="composer" @submit.prevent="send">
          <label class="sr-only" for="query">输入指令</label>
          <input id="query" v-model="query" maxlength="1000" placeholder="输入指令…" :disabled="busy" autocomplete="off" />
          <button type="submit" :disabled="busy || !query.trim()">{{ busy ? '处理中' : '发送' }}</button>
        </form>
        <p v-if="error" class="notice" role="alert">{{ error }}</p>
      </section>

      <aside class="side">
        <section class="panel" aria-labelledby="vehicle-heading">
          <div class="panel-heading">
            <h2 id="vehicle-heading">车辆状态</h2>
            <small v-if="vehicle">仿真 · 版本 {{ vehicle.revision }}</small>
          </div>
          <dl class="state">
            <div><dt>主驾温度</dt><dd data-testid="temperature">{{ vehicle ? vehicle.temperature_c + '°C' : '—' }}</dd></div>
            <div><dt>音量</dt><dd>{{ vehicle ? vehicle.volume + '%' : '—' }}</dd></div>
            <div><dt>空调模式</dt><dd>{{ vehicle ? climateLabels[vehicle.climate] : '—' }}</dd></div>
            <div><dt>模拟音乐</dt><dd>{{ vehicle ? (vehicle.playing ? '播放中' : '已暂停') : '—' }}</dd></div>
          </dl>
        </section>
        <section class="panel" aria-labelledby="results-heading">
          <h2 id="results-heading">本轮结果</h2>
          <p v-if="cards.length === 0" class="empty">完成操作后在这里查看结果。</p>
          <ResultCard v-for="[id, result] in cards" :key="id" :card-id="id" :result="result" :selected-id="selected"
                      @select="toggleSelection" />
        </section>
      </aside>
    </main>
  </div>
</template>
