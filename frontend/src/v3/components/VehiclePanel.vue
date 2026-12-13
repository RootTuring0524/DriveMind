<script setup lang="ts">
/** Vehicle & energy centre. Authoritative state comes from the V4 cockpit snapshot:
 * Vehicle (writable via the shared turn entry) plus read-only VehicleTelemetry
 * observations. Quick controls send canonical zero-LLM queries through /api/v3/turn —
 * no client-side state writes. CabinControls fields the backend has not registered
 * tools for render as read-only "待接入" facts, never as dead buttons. */
import { computed } from 'vue'
import type { components } from '../contracts'

type Vehicle = components['schemas']['Vehicle']
type Telemetry = components['schemas']['VehicleTelemetry']
type Energy = components['schemas']['EnergyEstimate']

const props = defineProps<{
  vehicle: Vehicle | undefined
  telemetry: Telemetry | null | undefined
  energy: Energy | null | undefined
  driving: boolean
  pending?: string | null
}>()
const emit = defineEmits<{ send: [query: string] }>()

const climateLabels = { comfort: '舒适', fan: '通风', dry: '除湿' } as const
const temperature = computed(() => props.vehicle?.temperature_c)
const volume = computed(() => props.vehicle?.volume)
const cabin = computed(() => props.vehicle?.cabin ?? undefined)
const soc = computed(() => props.telemetry?.soc_pct ?? null)
const motion = computed(() => props.telemetry?.motion ?? null)
const speed = computed(() => props.telemetry?.speed_kmh ?? null)
const consumption = computed(() => props.telemetry?.consumption_kwh_per_100km ?? null)
const capacity = computed(() => props.telemetry?.capacity_kwh ?? null)
const rangeKm = computed(() => props.energy?.usable_range_km ?? null)
const rangeAssumed = computed(() => props.energy != null)

const inFlight = computed(() => props.pending ?? '')

function control(query: string, _marker?: string) {
  if (!query) return
  emit('send', query)
}

/** Volume bounds are clamped client-side so edge taps never send out-of-range
 * queries (the old panel could ask for −5% at volume 5 and surface a 422). */
const volumeDown = () => {
  if (volume.value === undefined || volume.value <= 0) return
  control(`音量调到${Math.max(0, volume.value - 10)}`, 'volume-down')
}
const volumeUp = () => {
  if (volume.value === undefined || volume.value >= 100) return
  control(`音量调到${Math.min(100, volume.value + 10)}`, 'volume-up')
}

const socLabel = computed(() => soc.value == null ? '未知' : `${Math.round(soc.value)}`)
const motionLabel = computed(() => {
  if (motion.value === 'driving') return '模拟行驶'
  if (motion.value === 'parked') return '驻车'
  return '状态未知'
})
</script>

<template>
  <section class="panel vehicle-panel" aria-labelledby="vehicle-heading">
    <div class="panel-heading">
      <h2 id="vehicle-heading">车辆 · 能源</h2>
      <small v-if="vehicle" data-testid="vehicle-revision">车辆仿真 · 版本 {{ vehicle.revision }}</small>
    </div>

    <div class="vehicle-hero">
      <div class="soc-ring" :style="{ '--p': soc == null ? 0 : Math.max(0, Math.min(100, soc)) }"
           data-testid="soc-ring" role="img"
           :aria-label="`电量 ${socLabel} percent`">
        <div class="val"><b data-testid="soc">{{ socLabel }}</b><span>% SOC{{ soc == null ? '' : ' · 估算' }}</span></div>
      </div>
      <div class="hero-stats">
        <div class="big">
          <template v-if="rangeKm != null">{{ Math.round(rangeKm) }}<small>km · 估算</small></template>
          <template v-else><small><span class="dot unknown" aria-hidden="true"></span>续航未知</small></template>
        </div>
        <div class="sub">能耗 {{ consumption != null ? consumption : '未知' }} <span style="color:var(--ink-3)">kWh/100km</span></div>
        <div class="sub">电池 {{ capacity != null ? capacity + ' kWh' : '容量未知' }}</div>
        <div class="sub" data-testid="motion"><span class="dot sim" aria-hidden="true"></span>{{ motionLabel }}<template v-if="motion === 'driving' && speed != null"> · {{ speed }} km/h</template></div>
        <div class="sub" style="font-size:12px;color:var(--ink-3)"><span class="dot sim" aria-hidden="true"></span>模拟数据,非真实车辆</div>
      </div>
    </div>

    <div class="ctrl-block">
      <div class="ctrl-row">
        <span class="lbl">空调</span>
        <div class="zone-box">
          <span><small>主驾</small><b data-testid="temperature">{{ vehicle ? temperature + '°C' : '—' }}</b></span>
          <span style="display:flex;gap:4px">
            <button type="button" class="tbtn" aria-label="温度降低一度" :class="{ pend: inFlight === 'temp' }"
                    :disabled="inFlight === 'temp'" @click="control('再低一度', 'temp')">−</button>
            <button type="button" class="tbtn" aria-label="温度升高一度" :class="{ pend: inFlight === 'temp' }"
                    :disabled="inFlight === 'temp'" @click="control('再高一度', 'temp')">＋</button>
          </span>
        </div>
        <div v-if="cabin?.passenger_temperature_c != null" class="zone-box collapse-on-drive">
          <span><small>副驾(未接入控制)</small><b>{{ cabin.passenger_temperature_c }}°C</b></span>
        </div>
      </div>
      <div class="ctrl-row collapse-on-drive">
        <span class="lbl">音量</span>
        <div class="seg" role="img" :aria-label="`音量 ${volume ?? 0} percent`">
          <i v-for="i in 10" :key="i" :class="{ on: volume != null && volume >= i * 10 }"></i>
        </div>
        <button type="button" class="pill-btn" data-testid="volume" :aria-label="`音量 ${volume ?? '—'} percent`"
                style="min-width:56px;text-align:center">{{ vehicle ? volume + '%' : '—' }}</button>
        <button type="button" class="tbtn" aria-label="音量降低" :disabled="volume === undefined || volume <= 0"
                @click="volumeDown">−</button>
        <button type="button" class="tbtn" aria-label="音量升高" :disabled="volume === undefined || volume >= 100"
                @click="volumeUp">＋</button>
      </div>
      <div class="ctrl-row">
        <span class="lbl">模式</span>
        <button type="button" class="pill-btn" data-testid="climate"
                :class="{ on: vehicle?.climate === 'comfort' }" disabled>{{ vehicle ? climateLabels[vehicle.climate] : '—' }}</button>
        <button type="button" class="pill-btn" :disabled="!vehicle || vehicle.climate === 'dry'"
                :class="{ pend: inFlight === 'climate' }" @click="control('打开除湿', 'climate')">除湿</button>
        <button type="button" class="pill-btn" :disabled="!vehicle || vehicle.climate === 'fan'"
                :class="{ pend: inFlight === 'climate' }" @click="control('打开通风', 'climate')">通风</button>
      </div>
      <div class="ctrl-row">
        <span class="lbl">音乐</span>
        <button type="button" class="pill-btn" data-testid="playing" :class="{ on: vehicle?.playing }" disabled>
          {{ vehicle ? (vehicle.playing ? '播放中' : '已暂停') : '—' }}</button>
        <button type="button" class="pill-btn" :disabled="!vehicle || vehicle.playing"
                :class="{ pend: inFlight === 'media' }" @click="control('播放音乐', 'media')">播放</button>
        <button type="button" class="pill-btn" :disabled="!vehicle || !vehicle.playing"
                :class="{ pend: inFlight === 'media' }" @click="control('暂停音乐', 'media')">暂停</button>
      </div>
      <p class="quick-note" style="font-size:12px;color:var(--ink-3);margin:0">快捷键通过同一对话入口执行,与语音、文字指令共享权威状态。</p>

      <div v-if="cabin && Object.values(cabin).some(v => v != null)" class="cabin-block collapse-on-drive">
        <small style="color:var(--ink-3);font-size:12px"><span class="dot unknown" aria-hidden="true"></span>分区控制(契约已接入,业务工具待注册——只读展示)</small>
        <div class="cabin-grid">
          <span v-if="cabin.climate_on != null" class="cabin-cell">空调开关<b>{{ cabin.climate_on ? '开' : '关' }}</b></span>
          <span v-if="cabin.fan_pct != null" class="cabin-cell">风量<b>{{ cabin.fan_pct }}%</b></span>
          <span v-if="cabin.circulation != null" class="cabin-cell">循环<b>{{ { fresh: '外循环', recirculate: '内循环', auto: '自动' }[cabin.circulation] }}</b></span>
          <span v-if="cabin.driver_heat_level != null" class="cabin-cell">主驾加热<b>{{ cabin.driver_heat_level }} 级</b></span>
          <span v-if="cabin.passenger_heat_level != null" class="cabin-cell">副驾加热<b>{{ cabin.passenger_heat_level }} 级</b></span>
          <span v-if="cabin.driver_vent_level != null" class="cabin-cell">主驾通风<b>{{ cabin.driver_vent_level }} 级</b></span>
          <span v-if="cabin.driver_window_pct != null" class="cabin-cell">主驾车窗<b>{{ cabin.driver_window_pct }}%</b></span>
          <span v-if="cabin.ambient_light_pct != null" class="cabin-cell">氛围灯<b>{{ cabin.ambient_light_pct }}%</b></span>
        </div>
      </div>
      <div v-if="driving" class="lock-note">🔒 模拟行驶中:分区控制与详细清单已折叠(驻车后可见)</div>
    </div>
  </section>
</template>
