<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'
import { mapData, mapMode, openAmap, type MapMarker } from './amap'
import type { V2 } from './api'
import { hostDetails } from './host'

const props = defineProps<{ route?: V2['Route-Output']; points: MapMarker[] }>()
const mode = mapMode()
const map = ref<HTMLElement>()
const notice = ref('')
const data = computed(() => mapData(mode, props.route, props.points))
const hasLiveData = computed(() => mode === 'live' && !!(data.value.route || data.value.markers.length))
let draw: Awaited<ReturnType<typeof openAmap>> | undefined

watchEffect(onCleanup => {
  const host = map.value
  if (!host || !hasLiveData.value) return
  const controller = new AbortController()
  notice.value = '正在加载高德地图…'
  onCleanup(() => {
    controller.abort()
    draw = undefined
  })
  const formal = hostDetails()
  void openAmap(host, formal ? {
    key: formal.mapKey, hosts: [window.location.hostname], serviceHost: "/_AMapService",
  } : {
    key: import.meta.env.VITE_AMAP_JS_KEY || '',
    hosts: (import.meta.env.VITE_AMAP_ALLOWED_HOSTS || '').split(',').map((host: string) => host.trim().toLowerCase()).filter(Boolean),
    serviceHost: import.meta.env.VITE_AMAP_SECURITY_SERVICE_HOST || '',
  }, controller.signal).then(render => {
    if (controller.signal.aborted) return
    draw = render
    draw(data.value)
    notice.value = ''
  }).catch(cause => {
    if (!controller.signal.aborted) notice.value = cause instanceof Error ? cause.message : '高德地图不可用。'
  })
})
watchEffect(() => { const next = data.value; draw?.(next) })
const canvas = ref<HTMLCanvasElement>()
watchEffect(() => {
  const content = canvas.value?.getContext('2d')
  if (!content) return
  const geometry = data.value.path.map(([longitude, latitude]) => ({ longitude, latitude, crs: 'GCJ-02' as const }))
  const locations = data.value.markers.map(point => point.location)
  const points = [...geometry, ...locations]
  const { width, height } = content.canvas
  content.clearRect(0, 0, width, height)
  if (!points.length) return
  const xs = points.map(point => point.longitude)
  const ys = points.map(point => point.latitude)
  const left = Math.min(...xs)
  const bottom = Math.min(...ys)
  const dx = Math.max(...xs) - left
  const dy = Math.max(...ys) - bottom
  const scale = Math.min((width - 100) / (dx || 0.000001), (height - 80) / (dy || 0.000001))
  function position(point: V2['Coordinates']): [number, number] {
    return [
      (width - dx * scale) / 2 + (point.longitude - left) * scale,
      (height + dy * scale) / 2 - (point.latitude - bottom) * scale,
    ]
  }
  if (geometry?.length) {
    content.beginPath()
    geometry.forEach((point, i) => {
      const [x, y] = position(point)
      if (i === 0) content.moveTo(x, y)
      else content.lineTo(x, y)
    })
    content.strokeStyle = '#3ef2bd'
    content.lineWidth = 5
    content.lineJoin = 'round'
    content.stroke()
  }
  const markers = geometry?.length ? [geometry[0], ...locations, geometry[geometry.length - 1]] : locations
  for (const point of markers) {
    content.beginPath()
    content.arc(...position(point), 7, 0, Math.PI * 2)
    content.fillStyle = '#e7fff5'
    content.fill()
  }
})
</script>

<template>
  <div class="s2-map-plot">
    <template v-if="mode === 'live'">
      <div v-if="hasLiveData" ref="map" class="s2-amap" aria-label="高德地图"></div>
      <p v-if="!hasLiveData">等待真实地点或路线结果。</p>
      <p v-else-if="notice" role="status">{{ notice }}</p>
      <p v-else-if="data.route && !data.path.length">服务没有返回路线轨迹。</p>
    </template>
    <template v-else>
      <canvas v-if="data.path.length || data.markers.length" ref="canvas" width="720" height="300"
        aria-label="固定 Mock 坐标示意"></canvas>
      <p v-else>{{ route ? '服务没有返回可用的示意轨迹' : '等待地点或路线结果' }}</p>
      <small>固定 Mock · 坐标示意</small>
    </template>
  </div>
</template>
