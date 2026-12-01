<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

import { useAgent } from '../stores/agent'
import { useVehicle } from '../stores/vehicle'

const vehicle = useVehicle()
const agent = useAgent()
const message = ref('')
const temperature = computed(() => vehicle.state?.driver_temperature_c)
const recent = computed(() => agent.traces.slice(-9).reverse())
const stageNames = { model: '模型', tool: '工具', request: '请求' }
let stop = () => {}

onMounted(() => {
  stop = vehicle.start()
  void agent.loadMode()
})
onUnmounted(() => stop())

async function send() {
  await agent.submit(message.value)
}
</script>

<template>
  <div class="shell">
    <header class="bar">
      <div class="brand"><span class="mark" aria-hidden="true">D</span> DriveMind</div>
      <span class="connection" :class="{ live: vehicle.live }">
        {{ vehicle.live ? '实时连接' : '实时连接中断或尚未建立' }}
      </span>
    </header>
    <main>
      <div class="title-row">
        <h1>座舱控制台</h1>
        <span v-if="agent.mode" class="mode">{{ agent.mode === 'mock' ? 'Mock 模式' : '兼容模型' }}</span>
      </div>
      <div class="dashboard">
        <section class="card climate" aria-labelledby="climate">
          <h2 id="climate">主驾驶空调</h2>
          <div class="temperature" data-testid="temperature">{{ temperature ?? '—' }}<span>°C</span></div>
          <p v-if="vehicle.error" role="status">{{ vehicle.error }}</p>
          <div class="range" aria-hidden="true"><div :style="{ '--temperature': (temperature === undefined ? 0 : (temperature - 16) / 14 * 100) + '%' }"></div></div>
          <div class="limits" aria-hidden="true"><span>16°C</span><span>30°C</span></div>
          <dl class="state">
            <div><dt>车速</dt><dd>{{ vehicle.state ? vehicle.state.speed_kph + ' km/h' : '—' }}</dd></div>
            <div><dt>挡位</dt><dd>{{ vehicle.state?.gear ?? '—' }}</dd></div>
            <div><dt>电量</dt><dd>{{ vehicle.state ? vehicle.state.battery_percent + '%' : '—' }}</dd></div>
            <div><dt>媒体</dt><dd>{{ vehicle.state ? (vehicle.state.media_playing ? '播放中' : '已暂停') : '—' }}</dd></div>
          </dl>
          <p v-if="vehicle.state" class="revision">模拟状态版本 {{ vehicle.state.version }}</p>
        </section>
        <section class="card assistant" aria-labelledby="assistant">
          <h2 id="assistant">座舱助手</h2>
          <form @submit.prevent="send">
            <label for="message">文字指令</label>
            <textarea id="message" v-model="message" rows="3" maxlength="2000" placeholder="将主驾驶空调调到26度"></textarea>
            <button type="submit" :disabled="agent.pending || !message.trim()">{{ agent.pending ? '执行中…' : '发送指令' }}</button>
          </form>
          <p v-if="agent.error" class="response failure" role="status">{{ agent.error }}</p>
          <p v-else-if="agent.result" class="response" :class="{ failure: !agent.result.success }" role="status">
            {{ agent.result.message }}
          </p>
        </section>
        <section class="card history" aria-labelledby="history">
          <h2 id="history">执行记录</h2>
          <p v-if="agent.traceError" role="status">{{ agent.traceError }}</p>
          <p v-if="!recent.length">暂无执行记录</p>
          <ul v-else>
            <li v-for="(event, index) in recent" :key="event.timestamp + index">
              <span>{{ stageNames[event.stage] }} <small>{{ event.tool_name ?? '' }}</small></span>
              <span>{{ event.decision ?? (event.success ? '成功' : '失败') }}</span>
              <time>{{ event.duration_ms.toFixed(1) }} ms</time>
            </li>
          </ul>
        </section>
      </div>
    </main>
  </div>
</template>
