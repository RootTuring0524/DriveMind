<script setup lang="ts">
import type { components } from '../../types/generated/contracts'

defineProps<{ state?: components['schemas']['VehicleState']; error: string }>()
</script>

<template>
  <section class="card" aria-labelledby="vehicle-status">
    <h2 id="vehicle-status">车辆状态</h2>
    <p v-if="error" role="status">{{ error }}</p>
    <dl class="state">
      <div><dt>车速</dt><dd>{{ state ? state.speed_kph + ' km/h' : '—' }}</dd></div>
      <div><dt>挡位</dt><dd>{{ state?.gear ?? '—' }}</dd></div>
      <div><dt>电量</dt><dd>{{ state ? state.battery_percent + '%' : '—' }}</dd></div>
      <div><dt>座椅加热</dt><dd>{{ state?.driver_seat_heating_level ?? '—' }}</dd></div>
      <div><dt>氛围灯</dt><dd>{{ state ? (state.ambient_light_on ? '开启' : '关闭') : '—' }}</dd></div>
      <div><dt>媒体</dt><dd data-testid="media-state">{{ state ? (state.media_playing ? '播放中' : '已暂停') : '—' }}</dd></div>
      <div><dt>媒体音量</dt><dd>{{ state?.media_volume ?? '—' }}</dd></div>
    </dl>
    <p v-if="state" class="revision">模拟状态版本 {{ state.version }}</p>
  </section>
</template>
