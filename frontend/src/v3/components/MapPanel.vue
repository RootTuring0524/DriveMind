<script setup lang="ts">
/** AMap JSAPI rendering for route and place entries of the current view. Only gcj02
 * entries are drawn; wgs84 entries are excluded (shown as a count) to avoid offset lies.
 * Degraded states are explicit: unconfigured, load failure, offline. */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { fetchMapConfig, type MapConfig } from '../services/api'
import { loadAmap, type AMapInstance, type AMapNamespace } from '../services/amap'
import type { MapEntry } from './types'

const props = defineProps<{ entries: MapEntry[]; wgs84Count: number; selectedId?: string }>()
const emit = defineEmits<{ select: [refId: string] }>()

type Status = 'loading' | 'unconfigured' | 'error' | 'ready'

const sourceLabels = { mock: '模拟数据', real: '实时服务', cache: '缓存', simulator: '车辆仿真' } as const

const container = ref<HTMLElement>()
const status = ref<Status>('loading')
const reason = ref('')
let map: AMapInstance | null = null
let namespace: AMapNamespace | null = null
let overlays: unknown[] = []
let markers: { refId: string; position: [number, number]; marker: { on?: (type: string, handler: () => void) => void } }[] = []

onMounted(async () => {
  const config: MapConfig = await fetchMapConfig()
  if (!config.available) {
    status.value = 'unconfigured'
    reason.value = config.reason ?? '缺少地图 JS Key'
    return
  }
  try {
    namespace = await loadAmap(config.js_key!, config.security_service_url)
    map = new namespace.Map(container.value!, { viewMode: '2D', zoom: 11, center: [116.397428, 39.90923] })
    status.value = 'ready'
    render()
  } catch {
    status.value = 'error'
    reason.value = '地图脚本加载失败（网络不可达或 Key 无效）'
  }
})

onBeforeUnmount(() => {
  map?.destroy()
  map = null
})

function clearOverlays() {
  if (map && overlays.length > 0) map.remove(overlays)
  overlays = []
  markers = []
}

function render() {
  if (!map || !namespace) return
  clearOverlays()
  const routeColors = ['#4fc3f7', '#ba68c8', '#ffd54f']
  let routeIndex = 0
  for (const entry of props.entries) {
    if (entry.kind === 'route' && entry.path && entry.path.length > 1) {
      const line = new namespace.Polyline({
        path: entry.path, strokeColor: routeColors[routeIndex % routeColors.length],
        strokeWeight: 6, strokeOpacity: 0.9, showCursor: true, lineJoin: 'round',
      })
      routeIndex += 1
      overlays.push(line)
    } else if (entry.kind !== 'route') {
      const marker = new namespace.Marker({
        position: [entry.longitude, entry.latitude],
        title: `${entry.label}（${sourceLabels[entry.source]}）`,
      }) as { on?: (type: string, handler: () => void) => void }
      marker.on?.('click', () => emit('select', entry.refId))
      overlays.push(marker)
      markers.push({ refId: entry.refId, position: [entry.longitude, entry.latitude], marker })
    }
  }
  if (overlays.length > 0) map.add(overlays)
  map.setFitView?.(overlays)
}

watch(() => props.entries, render, { deep: false })

watch(() => props.selectedId, selected => {
  if (!selected) return
  const target = markers.find(entry => entry.refId === selected)
  if (target && map) map.panTo?.(target.position)
})
</script>

<template>
  <section class="panel map-panel" aria-labelledby="map-heading">
    <div class="panel-heading">
      <h2 id="map-heading">地图</h2>
      <small v-if="status === 'ready'" data-testid="map-live">高德地图 · 真实渲染</small>
    </div>
    <div v-show="status === 'ready'" ref="container" class="map-canvas" data-testid="map-canvas" />
    <p v-if="status === 'loading'" class="empty">正在加载地图…</p>
    <p v-else-if="status === 'unconfigured'" class="empty" data-testid="map-unconfigured">
      地图未配置：{{ reason }}。路线与地点仍以卡片展示。
    </p>
    <p v-else-if="status === 'error'" class="empty" data-testid="map-error">
      地图暂不可用：{{ reason }}。路线与地点仍以卡片展示。
    </p>
    <p v-if="status === 'ready' && wgs84Count > 0" class="notice" data-testid="map-wgs84">
      {{ wgs84Count }} 个条目为 WGS84 坐标，为避免偏移未在地图绘制。
    </p>
    <p v-if="status === 'ready' && entries.length === 0" class="empty">出现路线或地点结果时在这里显示。</p>
  </section>
</template>
