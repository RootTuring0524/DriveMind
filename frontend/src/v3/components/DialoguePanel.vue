<script setup lang="ts">
/** Dialogue thread, composer, microphone input and speech playback controls.
 * Voice engines are labeled explicitly (cloud/browser); text input always remains.
 * Technical metrics moved to the tech drawer (UI-12): the bubble stays driver-clean. */
import { nextTick, ref, watch } from 'vue'
import type { Exchange, Speaker } from './types'

const props = defineProps<{
  turns: Exchange[]
  busy: boolean
  notice: string
  speaking: boolean
  recording: boolean
  recognizing: boolean
  micReady: boolean
  recSeconds?: number
  recordingLimit?: number
}>()

const autoSpeak = defineModel<boolean>('autoSpeak', { default: false })
const speaker = defineModel<Speaker>('speaker', { required: true })

const emit = defineEmits<{
  submit: [query: string, via: 'text' | 'voice']
  mic: []
  'mic-cancel': []
  replay: [speech: string]
  stop: []
  tech: []
}>()

const pathLabels = { fast: '快路径', slow: '规划', fallback: '降级回复', ui: '界面选择' } as const
const statusLabels = { success: '', partial: '部分完成', failed: '执行失败', clarify: '待澄清' } as const
const draft = ref('')
const latestLine = ref<HTMLElement>()

watch(() => props.turns.length, async () => {
  await nextTick()
  latestLine.value?.scrollIntoView({ block: 'nearest', behavior: 'instant' })
})

function submit() {
  const text = draft.value.trim()
  if (!text || props.busy) return
  emit('submit', text, 'text')
  draft.value = ''
}
</script>

<template>
  <section class="panel dialogue" aria-labelledby="dialogue" style="flex:3 1 0%;min-height:0;display:flex;flex-direction:column;gap:10px">
    <div class="panel-heading">
      <h2 id="dialogue">对话</h2>
      <div class="dialogue-controls">
        <select v-model="speaker" aria-label="说话人" :disabled="busy || recording || recognizing">
          <option value="driver">主驾</option>
          <option value="passenger">副驾</option>
        </select>
        <label class="auto-speak"><input v-model="autoSpeak" type="checkbox" data-testid="auto-speak" /> 自动播报</label>
      </div>
    </div>
    <div class="thread" role="log" aria-label="座舱对话">
      <div v-if="turns.length === 0" class="welcome">
        <h3>今天想做什么？</h3>
        <p>调节空调、查看天气、安排音乐，或用一句话组合多个操作。</p>
        <button type="button" @click="emit('submit', '把主驾空调调到24度', 'text')">设置空调温度</button>
        <button type="button" @click="emit('submit', '查上海天气，然后播放音乐', 'text')">查询天气与音乐</button>
        <button type="button" @click="emit('submit', '查看车辆状态', 'text')">查看车辆状态</button>
      </div>
      <div v-for="exchange in turns" :key="exchange.answer.turn_id" class="exchange">
        <p class="question">
          <small class="speaker">{{ exchange.speaker === 'driver' ? '主驾' : '副驾' }}</small>
          <span v-if="exchange.via === 'voice'" class="via" title="语音输入">🎙</span><span>{{ exchange.query }}</span>
        </p>
        <div class="answer">
          <p>{{ exchange.answer.reply }}</p>
          <p v-if="exchange.answer.status !== 'success'" class="notice" data-testid="turn-status">
            {{ statusLabels[exchange.answer.status] }}{{ exchange.answer.error ? '：' + exchange.answer.error : '' }}
          </p>
          <div class="answer-actions">
            <button type="button" data-testid="replay" @click="emit('replay', exchange.answer.speech)">播报</button>
            <button type="button" class="meta" data-testid="turn-detail" @click="emit('tech')">
              {{ pathLabels[exchange.answer.path] }} · {{ exchange.answer.latency_ms }}ms · 执行详情
            </button>
          </div>
        </div>
      </div>
      <p v-if="busy" class="working" aria-live="polite"><span class="step cur">正在处理…</span><span class="step">规划</span><span class="step">执行</span></p>
      <div ref="latestLine" />
    </div>
    <form class="composer" @submit.prevent="submit">
      <button type="button" class="mic" :class="{ recording }" data-testid="mic"
              :disabled="busy || recognizing" :title="recording ? '结束录音并识别' : '点击说话'" @click="emit('mic')">
        {{ recording ? '■' : recognizing ? '识别中' : '🎙' }}
      </button>
      <button v-if="recording" type="button" class="mic cancel" data-testid="mic-cancel"
              title="取消录音并释放麦克风" @click="emit('mic-cancel')">✕</button>
      <span v-if="recording && recordingLimit" class="rec-timer" data-testid="rec-timer">
        {{ recordingLimit - (recSeconds ?? 0) }}s
      </span>
      <label class="sr-only" for="query">输入指令</label>
      <input id="query" v-model="draft" maxlength="1000" placeholder="输入指令，或点击麦克风说话…" :disabled="busy"
             autocomplete="off" />
      <button type="submit" class="send" :disabled="busy || !draft.trim()">{{ busy ? '处理中' : '发送' }}</button>
    </form>
    <div class="feedback">
      <p v-if="notice" class="notice" role="alert" data-testid="notice">{{ notice }}</p>
      <button v-if="speaking" type="button" class="stop" data-testid="stop-speak" @click="emit('stop')">停止播报</button>
    </div>
  </section>
</template>
