<script setup lang="ts">
/** Authoritative simulated vehicle state. Quick controls only send canonical queries
 * through the shared /api/v3/turn entry — no client-side state writes. */
import { computed } from 'vue'
import type { components } from '../contracts'

type Vehicle = components['schemas']['Vehicle']

const props = defineProps<{ vehicle: Vehicle | undefined }>()
const emit = defineEmits<{ send: [query: string] }>()

const climateLabels = { comfort: '舒适', fan: '通风', dry: '除湿' } as const
const temperature = computed(() => props.vehicle?.temperature_c)
const volume = computed(() => props.vehicle?.volume)

const volumeDown = () => {
  if (volume.value !== undefined && volume.value > 0) emit('send', `音量调到${volume.value - 10}`)
}
const volumeUp = () => {
  if (volume.value !== undefined && volume.value < 100) emit('send', `音量调到${volume.value + 10}`)
}
</script>

<template>
  <section class="panel" aria-labelledby="vehicle-heading">
    <div class="panel-heading">
      <h2 id="vehicle-heading">车辆状态</h2>
      <small v-if="vehicle" data-testid="vehicle-revision">仿真 · 版本 {{ vehicle.revision }}</small>
    </div>
    <dl class="state">
      <div><dt>主驾温度</dt><dd data-testid="temperature">{{ vehicle ? vehicle.temperature_c + '°C' : '—' }}</dd></div>
      <div><dt>音量</dt><dd data-testid="volume">{{ vehicle ? vehicle.volume + '%' : '—' }}</dd></div>
      <div><dt>空调模式</dt><dd data-testid="climate">{{ vehicle ? climateLabels[vehicle.climate] : '—' }}</dd></div>
      <div><dt>模拟音乐</dt><dd data-testid="playing">{{ vehicle ? (vehicle.playing ? '播放中' : '已暂停') : '—' }}</dd></div>
    </dl>
    <div v-if="vehicle" class="quick" aria-label="快捷车控">
      <div class="quick-row">
        <span class="quick-label">温度</span>
        <button type="button" aria-label="温度降低一度" @click="emit('send', '再低一度')">−1°C</button>
        <button type="button" aria-label="温度升高一度" @click="emit('send', '再高一度')">＋1°C</button>
      </div>
      <div class="quick-row">
        <span class="quick-label">音量</span>
        <button type="button" aria-label="音量降低" :disabled="volume === 0" @click="volumeDown">−10</button>
        <button type="button" aria-label="音量升高" :disabled="volume === 100" @click="volumeUp">＋10</button>
      </div>
      <div class="quick-row">
        <span class="quick-label">模式</span>
        <button type="button" :disabled="vehicle?.climate === 'dry'" @click="emit('send', '打开除湿')">除湿</button>
        <button type="button" :disabled="vehicle?.climate === 'fan'" @click="emit('send', '打开通风')">通风</button>
      </div>
      <div class="quick-row">
        <span class="quick-label">音乐</span>
        <button type="button" :disabled="vehicle?.playing" @click="emit('send', '播放音乐')">播放</button>
        <button type="button" :disabled="!vehicle?.playing" @click="emit('send', '暂停音乐')">暂停</button>
      </div>
      <p class="quick-note">快捷键通过同一对话入口执行，与语音、文字指令共享权威状态。</p>
    </div>
  </section>
</template>
