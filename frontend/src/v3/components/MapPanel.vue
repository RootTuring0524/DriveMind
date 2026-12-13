<script setup lang="ts">
/** AMap JSAPI rendering for route and place entries of the current view plus the
 * independent journey layer (route/stops/charging). Only gcj02 geometry is drawn;
 * wgs84 entries are excluded (shown as a count) to avoid offset lies. When the real
 * map is unavailable, a clearly-labelled local sketch canvas keeps the persistent
 * journey visible — data always comes from the server, never invented client-side. */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { fetchMapConfig, type MapConfig } from '../services/api'
import { loadAmap, type AMapInstance, type AMapNamespace } from '../services/amap'
import type { components } from '../contracts'
import type { MapEntry } from './types'

type Journey = components['schemas']['JourneyPlan']

const props = defineProps<{
  entries: MapEntry[]
  wgs84Count: number
  selectedId?: string
  journey?: Journey | null
  journeyStale?: boolean
}>()
const emit = defineEmits<{ select: [refId: string] }>()

type Status = 'loading' | 'unconfigured' | 'error' | 'ready'

const sourceLabels = { mock: '模拟数据', real: '实时服务', cache: '缓存', simulator: '车辆仿真' } as const

const container = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const status = ref<Status>('loading')
const reason = ref('')

/** Journey route-bar summary: the selected candidate, else the first one. */
const barCandidate = computed(() => {
  const j = props.journey
  if (!j || j.candidates.length === 0) return null
  return j.candidates.find(c => c.route.id === j.selected_id) ?? j.candidates[0]
})
let map: AMapInstance | null = null
let namespace: AMapNamespace | null = null
let overlays: unknown[] = []
let markers: { refId: string; position: [number, number]; marker: { on?: (type: string, handler: () => void) => void } }[] = []
let sketchObserver: ResizeObserver | null = null

onMounted(async () => {
  // Redraw the sketch when the panel settles (grid layout can resize after mount).
  // Redraw only when the CSS width actually changes; the observer must not react
  // to our own attribute writes (that feedback loop previously snowballed the
  // canvas to 1.5M px and froze the page).
  sketchObserver = new ResizeObserver(entries => {
    for (const entry of entries) {
      const next = String(Math.round(entry.contentRect.width))
      if (canvas.value && canvas.value.dataset.lastW !== next) {
        canvas.value.dataset.lastW = next
        canvas.value.dataset.painted = ''
        renderSketch()
      }
    }
  })
  if (canvas.value) sketchObserver.observe(canvas.value)
  const config: MapConfig = await fetchMapConfig()
  if (!config.available) {
    status.value = 'unconfigured'
    reason.value = config.reason ?? '缺少地图 JS Key'
    renderSketch()
    return
  }
  try {
    namespace = await loadAmap(config.js_key!, config.security_service_url)
    map = new namespace.Map(container.value!, { viewMode: '2D', zoom: 11, center: [116.397428, 39.90923] })
    status.value = 'ready'
    render()
  } catch {
    status.value = 'error'
    reason.value = '地图脚本加载失败(网络不可达或 Key 无效)'
    renderSketch()
  }
})

onBeforeUnmount(() => {
  sketchObserver?.disconnect()
  sketchObserver = null
  map?.destroy()
  map = null
})

async function retry() {
  if (status.value === 'unconfigured') return
  status.value = 'loading'
  if (namespace) {
    // SDK loaded before; only the map instance failed. Rebuild it directly.
    try {
      map = new namespace.Map(container.value!, { viewMode: '2D', zoom: 11, center: [116.397428, 39.90923] })
      status.value = 'ready'
      render()
      return
    } catch { /* fall through to the failure path below. */ }
  }
  // A fresh full load also covers the case where the first script tag never arrived.
  try {
    namespace = await loadAmap((await fetchMapConfig()).js_key ?? '', undefined)
    map = new namespace.Map(container.value!, { viewMode: '2D', zoom: 11, center: [116.397428, 39.90923] })
    status.value = 'ready'
    render()
  } catch {
    status.value = 'error'
    reason.value = '地图重试仍失败(网络不可达或 Key 无效),可稍后再次重试'
    renderSketch()
  }
}

function clearOverlays() {
  if (map && overlays.length > 0) map.remove(overlays)
  overlays = []
  markers = []
}

function render() {
  if (!map || !namespace) return
  clearOverlays()
  let routeIndex = 0
  for (const entry of props.entries) {
    if (entry.kind === 'route' && entry.path && entry.path.length > 1) {
      const line = new namespace.Polyline({
        path: entry.path, strokeColor: routeIndex === 0 ? '#4fc3f7' : '#ba68c8',
        strokeWeight: 6, strokeOpacity: 0.9, showCursor: true, lineJoin: 'round',
      })
      routeIndex += 1
      overlays.push(line)
    } else if (entry.kind !== 'route') {
      const marker = new namespace.Marker({
        position: [entry.longitude, entry.latitude],
        title: `${entry.label}(${sourceLabels[entry.source]})`,
      }) as { on?: (type: string, handler: () => void) => void }
      marker.on?.('click', () => emit('select', entry.refId))
      overlays.push(marker)
      markers.push({ refId: entry.refId, position: [entry.longitude, entry.latitude], marker })
    }
  }
  renderJourneyOverlays()
  if (overlays.length > 0) map.add(overlays)
  map.setFitView?.(overlays)
}

function renderJourneyOverlays() {
  if (!map || !namespace || !props.journey) return
  const selected = props.journey.candidates.find(c => c.route.id === props.journey?.selected_id)
    ?? props.journey.candidates[0]
  if (selected?.route.geometry.crs === 'gcj02' && selected.route.geometry.points.length >= 2) {
    overlays.push(new namespace.Polyline({
      path: selected.route.geometry.points.map(p => [p.longitude, p.latitude] as [number, number]),
      strokeColor: '#35d0a5', strokeWeight: 8, strokeOpacity: 0.95, showCursor: true, lineJoin: 'round',
    }))
  }
  for (const stop of props.journey.stops) {
    if (stop.location.point.crs !== 'gcj02') continue
    const marker = new namespace.Marker({
      position: [stop.location.point.longitude, stop.location.point.latitude],
      title: `${stop.place_id}(停靠点 · 充电${stop.charging === 'available' ? '可用' : stop.charging === 'unavailable' ? '不可用' : '未知'})`,
    }) as { on?: (type: string, handler: () => void) => void }
    marker.on?.('click', () => emit('select', `journey:${stop.stop_id ?? stop.place_id}`))
    overlays.push(marker)
    markers.push({ refId: `journey:${stop.stop_id ?? stop.place_id}`, position: [stop.location.point.longitude, stop.location.point.latitude], marker })
  }
}

watch(() => props.entries, render, { deep: false })
watch(() => props.journey, render)
watch(() => [props.journey, props.entries, status.value], () => {
  const el = canvas.value
  if (!el) return
  const next = String(Math.round(el.clientWidth))
  if (el.dataset.lastW !== next) { el.dataset.lastW = next; el.dataset.painted = '' }
  renderSketch()
})

watch(() => props.selectedId, selected => {
  if (!selected) return
  const target = markers.find(entry => entry.refId === selected)
  if (target && map) map.panTo?.(target.position)
})

/** Local sketch: straight-line projection of journey route + stops when AMap is
 * unavailable. Labelled as non-realtime so it can never pass as live mapping. */
function renderSketch() {
  const el = canvas.value
  if (!el || status.value === 'ready' || el.clientWidth === 0) return
  // Skip when the backing store already matches (ResizeObserver echoes attribute writes).
  const targetW = Math.round(el.clientWidth * (window.devicePixelRatio || 1))
  const targetH = Math.round(el.clientHeight * (window.devicePixelRatio || 1))
  if (el.width === targetW && el.height === targetH && el.dataset.painted === '1') return
  el.dataset.painted = '1'
  const points: [number, number][] = []
  const labels: { x: number; y: number; text: string }[] = []
  const selected = props.journey?.candidates.find(c => c.route.id === props.journey?.selected_id)
    ?? props.journey?.candidates[0]
  if (selected?.route.geometry.crs === 'gcj02' && selected.route.geometry.points.length >= 2) {
    points.push(...selected.route.geometry.points.slice(0, 64).map(p => [p.longitude, p.latitude] as [number, number]))
  }
  for (const stop of props.journey?.stops ?? []) {
    if (stop.location.point.crs === 'gcj02') points.push([stop.location.point.longitude, stop.location.point.latitude])
  }
  const w = el.clientWidth, h = el.clientHeight
  if (!w || !h) return
  const dpr = window.devicePixelRatio || 1
  el.width = targetW; el.height = targetH
  const g = el.getContext('2d')
  if (!g) return
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.fillStyle = '#0d141d'; g.fillRect(0, 0, w, h)
  g.strokeStyle = '#16202b'; g.lineWidth = 1
  for (let x = 0; x < w; x += 48) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke() }
  for (let y = 0; y < h; y += 48) { g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke() }
  if (points.length >= 2) {
    const lons = points.map(p => p[0]), lats = points.map(p => p[1])
    const minLon = Math.min(...lons), maxLon = Math.max(...lons)
    const minLat = Math.min(...lats), maxLat = Math.max(...lats)
    const spanLon = Math.max(maxLon - minLon, 1e-4), spanLat = Math.max(maxLat - minLat, 1e-4)
    const px = (p: [number, number]) => [24 + ((p[0] - minLon) / spanLon) * (w - 48), h - 32 - ((p[1] - minLat) / spanLat) * (h - 64)] as [number, number]
    g.strokeStyle = '#35d0a5'; g.lineWidth = 3.5; g.beginPath()
    points.forEach((p, i) => { const [x, y] = px(p); i === 0 ? g.moveTo(x, y) : g.lineTo(x, y) })
    g.stroke()
    const [sx, sy] = px(points[0]); const [ex, ey] = px(points[points.length - 1])
    g.fillStyle = '#4c9eff'; g.beginPath(); g.arc(sx, sy, 6, 0, 7); g.fill()
    g.fillStyle = '#f5a65b'; g.beginPath(); g.arc(ex, ey, 6, 0, 7); g.fill()
    labels.push({ x: sx + 10, y: sy + 4, text: '起点' }, { x: ex + 10, y: ey + 4, text: '终点' })
  }
  g.fillStyle = '#5c6f80'; g.font = '11px sans-serif'
  g.fillText('本地示意 · 非实时地图(数据来自服务端,未经地图渲染)', 14, h - 14)
  for (const l of labels) g.fillText(l.text, l.x, l.y)
}
</script>

<template>
  <section class="panel map-panel" aria-labelledby="map-heading">
    <div class="map-head">
      <h2 id="map-heading" style="color:var(--ink)">地图</h2>
      <span v-if="status === 'ready'" class="chip ok" data-testid="map-live">高德地图 · 真实渲染</span>
      <span v-if="status !== 'ready'" class="chip amber"><span class="dot degraded" aria-hidden="true"></span>本地示意 · 非实时地图</span>
      <span v-if="journey" class="chip info" data-testid="map-journey">持续行程图层</span>
      <span v-if="journeyStale" class="chip warn" data-testid="map-journey-stale">行程基线已过期</span>
    </div>
    <canvas v-show="status !== 'ready'" ref="canvas" class="sketch-canvas" data-testid="map-sketch" aria-hidden="true"></canvas>
    <div v-show="status === 'ready'" ref="container" class="map-canvas" data-testid="map-canvas"></div>
    <div class="map-tools">
      <button v-if="status !== 'loading' && status !== 'unconfigured'" type="button" class="tool-btn"
              title="重新加载地图" data-testid="map-retry" @click="retry">↻</button>
    </div>
    <p v-if="status === 'loading'" class="empty map-msg">正在加载地图…</p>
    <p v-else-if="status === 'unconfigured'" class="empty map-msg" data-testid="map-unconfigured">
      地图未配置:{{ reason }}。路线与地点仍以卡片展示,行程以本地示意呈现。
    </p>
    <p v-else-if="status === 'error'" class="empty map-msg" data-testid="map-error">
      地图暂不可用:{{ reason }}。可点击右上角 ↻ 重试;行程以本地示意呈现。
    </p>
    <p v-if="status === 'ready' && wgs84Count > 0" class="notice map-msg" data-testid="map-wgs84">
      {{ wgs84Count }} 个条目为 WGS84 坐标,为避免偏移未在地图绘制。
    </p>
    <div v-if="barCandidate" id="route-bar" data-testid="journey-bar">
      <div class="rb-item">
        <b>{{ barCandidate.route.distance_m >= 1000 ? (barCandidate.route.distance_m / 1000).toFixed(1) + ' km' : Math.round(barCandidate.route.distance_m) + ' m' }}</b>
        <small>总里程{{ barCandidate.route.source === 'real' ? ' · 实时服务' : ' · 模拟' }}</small>
      </div>
      <div class="rb-item"><b>{{ Math.round(barCandidate.route.duration_s / 60) }} 分钟</b><small>预计用时</small></div>
      <div class="rb-item">
        <b style="color:var(--info)">{{ barCandidate.remaining_pct != null ? barCandidate.remaining_pct + '%' : '未知' }}</b>
        <small><span class="dot est" aria-hidden="true"></span>到达 SOC 估算</small>
      </div>
      <div class="grow"></div>
      <span class="chip">⚡ 补能 {{ journey?.stops.filter(s => s.charge).length ?? 0 }} 站</span>
    </div>
  </section>
</template>
