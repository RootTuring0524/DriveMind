<script setup lang="ts">
import type { components } from '../../types/generated/contracts'

defineProps<{ state?: components['schemas']['VehicleState'] }>()
</script>

<template>
  <section class="card climate" aria-labelledby="climate">
    <h2 id="climate">主驾驶空调</h2>
    <div class="temperature" data-testid="temperature">{{ state?.driver_temperature_c ?? '—' }}<span v-if="state">°C</span></div>
    <dl class="state">
      <div><dt>副驾驶温度</dt><dd>{{ state ? state.passenger_temperature_c + '°C' : '—' }}</dd></div>
      <div><dt>风量</dt><dd>{{ state?.fan_level ?? '—' }}</dd></div>
    </dl>
  </section>
</template>
