<script setup lang="ts">
/** Vehicle & energy centre. Authoritative state comes from the V4 cockpit snapshot:
 * Vehicle (writable via the shared turn entry) plus read-only VehicleTelemetry.
 * Every control — core four fields and DSH cabin tools — goes through the same
 * product entry /api/v3/turn with a canonical phrase; capability gates come from the
 * server-issued ActionPolicy list, and the server's reply (including a rejection)
 * is surfaced verbatim. No client-side state writes, no fake buttons. */
import { computed } from 'vue'
import type { components } from '../contracts'

type Vehicle = components['schemas']['Vehicle']
type Telemetry = components['schemas']['VehicleTelemetry']
type Energy = components['schemas']['EnergyEstimate']
type Policy = components['schemas']['ActionPolicy']

const props = defineProps<{
  vehicle: Vehicle | undefined
  telemetry: Telemetry | null | undefined
  energy: Energy | null | undefined
  driving: boolean
  pending?: string | null
  policies?: Policy[]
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

const hasPolicy = (tool: string) => (props.policies ?? []).some(p => p.tool === tool)
const canClimate = computed(() => hasPolicy('cabin_climate_set'))
const canSeats = computed(() => hasPolicy('seat_comfort_set'))
const canWindows = computed(() => hasPolicy('window_control_set'))
const canAmbient = computed(() => hasPolicy('ambient_light_set'))

function control(query: string, _marker?: string) {
  if (!query) return
  emit('send', query)
}

/* Cabin current values: server cabin wins; when the field has never been set the
 * control still operates (the server owns the truth) but the display marks 未知. */
const cab = computed(() => props.vehicle?.cabin ?? {})
const cabinVal = (key: keyof components['schemas']['CabinControls']): number | string | null =>
  (cab.value[key] ?? null) as number | string | null
const passengerTemp = computed(() => cabinVal('passenger_temperature_c') as number | null)
const fanPct = computed(() => cabinVal('fan_pct') as number | null)
const circulation = computed(() => cabinVal('circulation') as string | null)
const seat = (name: 'driver_heat_level' | 'passenger_heat_level' | 'driver_vent_level' | 'passenger_vent_level') =>
  cabinVal(name) as number | null
const win = (name: 'driver_window_pct' | 'passenger_window_pct' | 'rear_left_window_pct' | 'rear_right_window_pct') =>
  cabinVal(name) as number | null
const ambientPct = computed(() => cabinVal('ambient_light_pct') as number | null)
const ambientColor = computed(() => cabinVal('ambient_color') as string | null)

const busyLike = computed(() => props.pending === 'busy')
const UNKNOWN = '未知'
const WINDOW_FIELDS = [
  { key: 'driver_window_pct', label: '主驾' },
  { key: 'passenger_window_pct', label: '副驾' },
  { key: 'rear_left_window_pct', label: '左后' },
  { key: 'rear_right_window_pct', label: '右后' },
] as const
const UNKNOWN_HINT = '当前值未知:相对调节无法计算,请先设定绝对值'
/* Relative controls carry NO fabricated fallback (frozen contract: unknown is never
 * guessed). Buttons stay disabled while the current value is unknown; once known,
 * the action phrases the SERVER's own relative semantics ("调高/调低"), and the
 * latest trusted vehicle state is resolved server-side — never client-side. */
const rel = (value: number | null, dir: 1 | -1, up: string, down: string) =>
  value == null ? { disabled: true, phrase: '', title: UNKNOWN_HINT }
                : { disabled: false, phrase: dir === 1 ? up : down, title: '' }
const sendPassengerTempRelative = (dir: 1 | -1) => {
  const action = rel(passengerTemp.value, dir, '副驾温度调高1度', '副驾温度调低1度')
  if (!action.disabled) control(action.phrase)
}
const sendFanRelative = (dir: 1 | -1) => {
  const action = rel(fanPct.value, dir, '风量调高10%', '风量调低10%')
  if (!action.disabled) control(action.phrase)
}
/* Seat/window/ambient have no server-side relative contract yet: with a known
 * current value the buttons issue an EXPLICIT absolute set (a clear user intent the
 * server validates); with an unknown value they are disabled — never guessed. */
const sendSeat = (kind: '加热' | '通风', who: 'driver' | 'passenger', delta: 1 | -1) => {
  const key = who === 'driver' ? (kind === '加热' ? 'driver_heat_level' : 'driver_vent_level')
                               : (kind === '加热' ? 'passenger_heat_level' : 'passenger_vent_level')
  const current = seat(key)
  if (current == null) return
  const target = Math.max(0, Math.min(3, current + delta))
  control(`${who === 'driver' ? '主驾' : '副驾'}座椅${kind}调到${target}档`)
}
const sendWindow = (label: string, delta: 1 | -1) => {
  const key = WINDOW_FIELDS.find(w => w.label === label)!.key
  const current = win(key)
  if (current == null) return
  const target = Math.max(0, Math.min(100, current + delta))
  control(`${label}车窗开到${target}%`)
}
const sendAmbient = (delta: 1 | -1) => {
  if (ambientPct.value == null) return
  const target = Math.max(0, Math.min(100, ambientPct.value + delta))
  control(`氛围灯调到${target}%`)
}

const AMBIENT_PRESETS = [
  { label: '暖橙', hex: '#FF8C42', phrase: '氛围灯颜色调为橙色' },
  { label: '青绿', hex: '#35D0A5', phrase: '氛围灯颜色调为青绿色' },
  { label: '冰蓝', hex: '#4C9EFF', phrase: '氛围灯颜色调为蓝色' },
  { label: '暖白', hex: '#F4F8FB', phrase: '氛围灯颜色调为白色' },
]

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

      <div class="cabin-block collapse-on-drive" data-testid="cabin-controls">
        <small style="color:var(--ink-3);font-size:12px"><span class="dot sim" aria-hidden="true"></span>分区控制(能力由服务端策略下发;未设置显示"未知")</small>
        <div class="cabin-group"><span class="chead">空调</span>
          <div class="cabin-grid">
            <span class="cabin-cell"><span class="name">开关</span><b>{{ cabinVal('climate_on') == null ? '未知' : cabinVal('climate_on') ? '开' : '关' }}</b>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike" aria-label="打开空调" @click="control('打开空调')">开</button>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike" aria-label="关闭空调" @click="control('关闭空调')">关</button></span>
            <span class="cabin-cell"><span class="name">风量</span><b>{{ fanPct == null ? '未知' : fanPct + '%' }}</b>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike || fanPct == null"
              :title="fanPct == null ? UNKNOWN_HINT : ''" aria-label="风量降低" @click="sendFanRelative(-1)">−</button>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike || fanPct == null"
              :title="fanPct == null ? UNKNOWN_HINT : ''" aria-label="风量升高" @click="sendFanRelative(1)">＋</button></span>
            <span class="cabin-cell"><span class="name">循环</span><b>{{ { fresh: '外', recirculate: '内', auto: '自动' }[circulation ?? ''] ?? '未知' }}</b>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike" aria-label="切换外循环" @click="control('切换到外循环')">外</button>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike" aria-label="切换内循环" @click="control('切换到内循环')">内</button></span>
            <span class="cabin-cell"><span class="name">副驾温度</span><b>{{ passengerTemp == null ? '未知' : passengerTemp + '°C' }}</b>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike || passengerTemp == null"
              :title="passengerTemp == null ? UNKNOWN_HINT : ''" aria-label="副驾温度降低一度" @click="sendPassengerTempRelative(-1)">−</button>
              <button type="button" class="cbtn" :disabled="!canClimate || busyLike || passengerTemp == null"
              :title="passengerTemp == null ? UNKNOWN_HINT : ''" aria-label="副驾温度升高一度" @click="sendPassengerTempRelative(1)">＋</button></span>
          </div></div>
        <div class="cabin-group"><span class="chead">主驾</span>
          <div class="cabin-grid">
            <span class="cabin-cell"><span class="name">加热</span><b>{{ seat('driver_heat_level') == null ? '未知' : seat('driver_heat_level') + '档' }}</b>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('driver_heat_level') == null"
                  :title="seat('driver_heat_level') == null ? UNKNOWN_HINT : ''" aria-label="主驾加热降低" @click="sendSeat('加热', 'driver', -1)">−</button>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('driver_heat_level') == null"
                  :title="seat('driver_heat_level') == null ? UNKNOWN_HINT : ''" aria-label="主驾加热升高" @click="sendSeat('加热', 'driver', 1)">＋</button></span>
            <span class="cabin-cell"><span class="name">通风</span><b>{{ seat('driver_vent_level') == null ? '未知' : seat('driver_vent_level') + '档' }}</b>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('driver_vent_level') == null"
                  :title="seat('driver_vent_level') == null ? UNKNOWN_HINT : ''" aria-label="主驾通风降低" @click="sendSeat('通风', 'driver', -1)">−</button>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('driver_vent_level') == null"
                  :title="seat('driver_vent_level') == null ? UNKNOWN_HINT : ''" aria-label="主驾通风升高" @click="sendSeat('通风', 'driver', 1)">＋</button></span>
          </div></div>
        <div class="cabin-group"><span class="chead">副驾</span>
          <div class="cabin-grid">
            <span class="cabin-cell"><span class="name">加热</span><b>{{ seat('passenger_heat_level') == null ? '未知' : seat('passenger_heat_level') + '档' }}</b>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('passenger_heat_level') == null"
                  :title="seat('passenger_heat_level') == null ? UNKNOWN_HINT : ''" aria-label="副驾加热降低" @click="sendSeat('加热', 'passenger', -1)">−</button>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('passenger_heat_level') == null"
                  :title="seat('passenger_heat_level') == null ? UNKNOWN_HINT : ''" aria-label="副驾加热升高" @click="sendSeat('加热', 'passenger', 1)">＋</button></span>
            <span class="cabin-cell"><span class="name">通风</span><b>{{ seat('passenger_vent_level') == null ? '未知' : seat('passenger_vent_level') + '档' }}</b>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('passenger_vent_level') == null"
                  :title="seat('passenger_vent_level') == null ? UNKNOWN_HINT : ''" aria-label="副驾通风降低" @click="sendSeat('通风', 'passenger', -1)">−</button>
              <button type="button" class="cbtn" :disabled="!canSeats || busyLike || seat('passenger_vent_level') == null"
                  :title="seat('passenger_vent_level') == null ? UNKNOWN_HINT : ''" aria-label="副驾通风升高" @click="sendSeat('通风', 'passenger', 1)">＋</button></span>
          </div></div>
        <div class="cabin-group"><span class="chead">车窗</span>
          <div class="cabin-grid">
            <span v-for="w in WINDOW_FIELDS" :key="w.key" class="cabin-cell">
              <span class="name">{{ w.label }}</span><b>{{ win(w.key) == null ? '未知' : win(w.key) + '%' }}</b>
              <button type="button" class="cbtn" :disabled="!canWindows || busyLike || win(w.key) == null"
                      :title="win(w.key) == null ? UNKNOWN_HINT : ''" :aria-label="w.label + '车窗降低'" @click="sendWindow(w.label, -1)">−</button>
              <button type="button" class="cbtn" :disabled="!canWindows || busyLike || win(w.key) == null"
                      :title="win(w.key) == null ? UNKNOWN_HINT : ''" :aria-label="w.label + '车窗升高'" @click="sendWindow(w.label, 1)">＋</button>
            </span>
          </div></div>
        <div class="cabin-group"><span class="chead">氛围灯</span>
          <div class="cabin-grid">
            <span class="cabin-cell"><span class="name">亮度</span><b>{{ ambientPct == null ? '未知' : ambientPct + '%' }}</b>
              <button type="button" class="cbtn" :disabled="!canAmbient || busyLike || ambientPct == null"
              :title="ambientPct == null ? UNKNOWN_HINT : ''" aria-label="氛围灯变暗" @click="sendAmbient(-1)">−</button>
              <button type="button" class="cbtn" :disabled="!canAmbient || busyLike || ambientPct == null"
              :title="ambientPct == null ? UNKNOWN_HINT : ''" aria-label="氛围灯变亮" @click="sendAmbient(1)">＋</button></span>
            <span class="cabin-cell"><span class="name">颜色</span><b>{{ ambientColor ?? '未知' }}</b></span>
            <span class="cabin-cell" style="grid-column: 1 / -1; justify-content: flex-start; gap: 6px">
              <button v-for="preset in AMBIENT_PRESETS" :key="preset.hex" type="button" class="pill-btn" :disabled="!canAmbient || busyLike"
                      :title="preset.hex" @click="control(preset.phrase)">{{ preset.label }}</button>
            </span>
          </div></div>
        <small style="color:var(--ink-3);font-size:11.5px" data-testid="cabin-routing-note">
          <span class="dot unknown" aria-hidden="true"></span>指令经同一对话入口提交;服务端按能力、驻车与乘员权限裁决,拒绝时如实显示原因。
        </small>
      </div>
      <div v-if="driving" class="lock-note">🔒 模拟行驶中:分区控制与详细清单已折叠(驻车后可见)</div>
    </div>
  </section>
</template>
