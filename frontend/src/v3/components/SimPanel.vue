<script setup lang="ts">
/** dev/contest simulation console (telemetry & faults). Everything here drives the
 * SERVER's simulation endpoints — never client-side state writes. Hidden entirely
 * in live mode, and never presented as real vehicle control. */
import { ref } from 'vue'
import type { components } from '../contracts'

type Anomaly = components['schemas']['SimulationAnomaly']

const props = defineProps<{ busy: boolean; live: boolean; anomalies: Anomaly[] }>()
const emit = defineEmits<{
  drive: [opts: { distance_km: number; duration_s: number; park: boolean }]
  fault: [action: 'inject' | 'clear', code: string]
}>()

const distance = ref(30)
const minutes = ref(30)
const faultCode = ref('tire_pressure_low')
const FAULT_OPTIONS = [
  { code: 'tire_pressure_low', label: '胎压低压' },
  { code: 'battery_temperature_high', label: '电池温度高' },
]
</script>

<template>
  <div v-if="!live" class="tcard" data-testid="sim-panel" style="margin-top:4px">
    <div class="th"><b>模拟演示(dev)</b><span class="tstate done">仿真数据</span></div>
    <div class="rops" style="flex-wrap:wrap">
      <button type="button" class="pill-btn" :disabled="busy" data-testid="sim-drive"
              @click="emit('drive', { distance_km: distance, duration_s: minutes * 60, park: false })">
        模拟驾驶 {{ distance }}km</button>
      <button type="button" class="pill-btn" :disabled="busy" data-testid="sim-park"
              @click="emit('drive', { distance_km: 0, duration_s: 0, park: true })">模拟驻车</button>
      <span class="ctrl-row" style="flex:none">
        <input v-model.number="distance" type="number" min="1" max="400" aria-label="模拟距离公里"
               style="width:64px;background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:4px 6px;color:var(--ink)">
        <input v-model.number="minutes" type="number" min="1" max="480" aria-label="模拟时长分钟"
               style="width:64px;background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:4px 6px;color:var(--ink)">
      </span>
    </div>
    <div class="rops" style="flex-wrap:wrap">
      <select v-model="faultCode" data-testid="sim-fault-code" aria-label="异常类型"
              style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:4px 6px;color:var(--ink)">
        <option v-for="opt in FAULT_OPTIONS" :key="opt.code" :value="opt.code">{{ opt.label }}</option>
      </select>
      <button type="button" class="pill-btn" :disabled="busy" data-testid="sim-fault-inject"
              @click="emit('fault', 'inject', faultCode)">注入异常</button>
      <button type="button" class="pill-btn" :disabled="busy" data-testid="sim-fault-clear"
              @click="emit('fault', 'clear', faultCode)">清除异常</button>
    </div>
    <div v-if="anomalies.length" class="tgroup" style="margin-top:4px" data-testid="sim-anomalies">
      <h3>当前模拟异常</h3>
      <div v-for="a in anomalies" :key="a.code" class="tcard">
        <div class="th"><b style="font-weight:500">{{ a.title }}</b>
          <span class="tstate" :class="a.severity === 'urgent' ? 'pending' : 'active'">{{ a.severity === 'urgent' ? '紧急' : '提示' }}</span></div>
        <small>{{ a.message }}</small>
        <small v-if="a.manual_title" style="color:var(--info)"><span class="dot est" aria-hidden="true"></span>手册:{{ a.manual_title }}</small>
      </div>
    </div>
    <small style="color:var(--ink-3)">仅 dev/contest 可用;全部为服务端模拟数据(live 拒绝),不代表真实车控。</small>
  </div>
</template>
