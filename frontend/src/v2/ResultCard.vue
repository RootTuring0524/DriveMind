<script setup lang="ts">
import { computed } from 'vue'
import { isDisplayableTravel } from './amap'
import type { Result, V2 } from './api'

const props = defineProps<{ result: Result }>()
defineEmits<{ select: [song: V2['Song-Output']] }>()
const provenance = computed(() => {
  const result = props.result
  if ('provenance' in result) return result.provenance
  if (result.kind === 'route_options') return result.routes[0]?.provenance
  if (result.kind === 'music_dispatch') return result.track.provenance
  if (result.kind === 'music_state') return result.state.current_track?.provenance
})
const source = { fixture: '固定 Mock', live: '实时服务', local: '授权本地', simulator: '车辆仿真' }
const weather = { clear: '晴', cloudy: '多云', rain: '雨', snow: '雪', fog: '雾', unknown: '未知' }
</script>

<template>
  <article class="s2-result">
    <strong v-if="!isDisplayableTravel(result)">实时地点或路线不可用。</strong>
    <template v-else-if="result.kind === 'weather'">
      <strong>{{ result.name }} · {{ weather[result.condition] }} · {{ result.temperature_c }}°C</strong>
    </template>
    <template v-else-if="result.kind === 'list'">
      <strong v-if="!result.items.length">没有找到匹配结果</strong>
      <div v-for="item in result.items" :key="item.entity_id" class="s2-result-item">
        <span>{{ item.name }}
          <small v-if="item.kind === 'song'"> · {{ item.artist }}</small>
          <small v-if="item.kind === 'place' && item.driving_m != null"> · 驾车 {{ item.driving_m }} m</small>
          <small v-else-if="item.kind === 'place' && item.straight_line_m != null"> · 直线 {{ item.straight_line_m }} m</small>
        </span>
        <button v-if="item.kind === 'song' && item.playback_allowed" type="button" @click="$emit('select', item)">选曲</button>
      </div>
    </template>
    <template v-else-if="result.kind === 'place_resolution'">
      <strong>{{ result.status === 'not_found' ? '未找到地点' : result.status === 'ambiguous' ? '请选择地点' : '地点已解析' }}</strong>
      <p v-for="item in result.candidates" :key="item.entity_id">{{ item.name }} · {{ item.formatted_address }}</p>
    </template>
    <template v-else-if="result.kind === 'route_options'">
      <p v-for="route in result.routes" :key="route.entity_id">
        {{ route.name }} · {{ (route.distance_m / 1000).toFixed(2) }} km · {{ Math.ceil(route.duration_s / 60) }} 分钟
        <small v-if="!route.geometry"> · 无轨迹</small>
      </p>
    </template>
    <template v-else-if="result.kind === 'route'">
      <strong>{{ result.name }} · {{ (result.distance_m / 1000).toFixed(2) }} km</strong>
    </template>
    <template v-else-if="result.kind === 'music_dispatch'">
      <strong>{{ result.track.name }} · 等待实际回执</strong>
    </template>
    <template v-else-if="result.kind === 'music_state'">
      <strong>{{ result.state.current_track?.name ?? '无当前曲目' }} · 服务端历史记录</strong>
    </template>
    <template v-else-if="result.kind === 'vehicle'">
      <strong>车辆状态 · 版本 {{ result.state.version }}</strong>
    </template>
    <template v-else-if="'name' in result">
      <strong>{{ result.name }}</strong>
      <button v-if="result.kind === 'song' && result.playback_allowed" type="button" @click="$emit('select', result)">选曲</button>
    </template>
    <strong v-else-if="result.kind === 'simulation'">仿真回执 · {{ result.operation }}</strong>
    <small v-if="isDisplayableTravel(result) && provenance" class="s2-source">
      {{ source[provenance.source] }} · {{ provenance.provider }} ·
      <time :datetime="provenance.observed_at">{{ new Date(provenance.observed_at).toLocaleString() }}</time>
      <span v-if="provenance.cache_age_ms != null"> · 缓存 {{ Math.round(provenance.cache_age_ms / 1000) }} 秒</span>
    </small>
  </article>
</template>
