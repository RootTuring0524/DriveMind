<script setup lang="ts">
/** Structured result cards. Everything is rendered from typed tool-result fields —
 * the card never dumps raw JSON, per M4. Entries carry `步骤ID.业务ID` reference ids.
 * Plain-text cards stay clickable so they can be referenced as selected targets. */
import { computed } from 'vue'
import type { components } from '../contracts'

type ToolResult = components['schemas']['ToolResult']
type BusinessItem = NonNullable<ToolResult['data']>['items'][number]
type PlaceItem = Extract<BusinessItem, { kind: 'dining' | 'poi' }>
type RouteItem = Extract<BusinessItem, { kind: 'route' }>
type SeatItem = Extract<BusinessItem, { kind: 'seat' }>

const props = defineProps<{ cardId: string; result: ToolResult; selectedId?: string }>()
defineEmits<{ select: [id: string] }>()

const source = { mock: '模拟数据', real: '实时服务', cache: '缓存', simulator: '车辆仿真' } as const
const degraded = {
  mock: '实时服务不可用，已切换到模拟数据', cache: '实时服务不可用，显示缓存结果',
  simulator: '部分服务不可用，显示模拟车辆状态', real: '部分实时数据不可用',
} as const
const weatherIcons = { rain: '🌧', clear: '☀️', cloudy: '⛅', snow: '❄️', unknown: '🌤' } as const

const weather = computed(() => (props.result.weather ? `${weatherIcons[props.result.weather]} ` : ''))
const items = computed<BusinessItem[]>(() => props.result.data?.items ?? [])

const referenceId = (item: BusinessItem) => `${props.cardId}.${item.id}`

function distanceLabel(meters: number): string {
  return meters >= 1000 ? `${(meters / 1000).toFixed(1)} km` : `${Math.round(meters)} m`
}

function durationLabel(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  return minutes >= 60 ? `${Math.floor(minutes / 60)}小时${minutes % 60}分` : `${minutes} 分钟`
}

function metricLabel(key: string, value: string | number | boolean | null): string {
  if (key === 'price_cny') return typeof value === 'number' ? `¥${value}` : String(value)
  if (key === 'distance_m') return typeof value === 'number' ? distanceLabel(value) : String(value)
  if (key === 'rating') return typeof value === 'number' ? `评分 ${value}` : String(value)
  if (typeof value === 'boolean') return value ? '是' : '否'
  return String(value)
}

const KNOWN_METRICS = ['price_cny', 'rating', 'distance_m']
const ROUTE_INTERNAL = new Set([
  'route_index', 'route_count', 'selected', 'recommended', 'fastest', 'shortest',
  'fewest_tolls', 'tolls_cny', 'toll_distance_m', 'traffic_lights', 'roads',
  'provider_strategy', 'no_highway', 'no_highway_inferred', 'distance_kind',
  'duration_kind', 'traffic_known',
  'catalog_version', 'origin', 'destination', 'origin_source', 'destination_source',
  'origin_simulated', 'destination_simulated', 'domain',
])
/** Attribute keys arrive from tools; present them in the driver's language and keep
 * unknown keys verbatim rather than guessing. */
const ATTRIBUTE_LABELS: Record<string, string> = {
  domain: '类别', city: '城市', cuisine: '菜系', open_hours: '营业时间', tags: '标签',
  open_time: '营业时间', close_time: '结束时间', peak_price: '高峰价', empty_count: '空位',
  charging_power_kw: '充电功率', piles_available: '可用桩数', station: '站点',
}
function extraAttributes(item: BusinessItem): [string, string][] {
  const attributes = item.attributes ?? {}
  return Object.entries(attributes)
    .filter(([key, value]) => value !== null && value !== undefined
      && !KNOWN_METRICS.includes(key) && !(item.kind === 'route' && ROUTE_INTERNAL.has(key)))
    .map(([key, value]) => [ATTRIBUTE_LABELS[key] ?? key, metricLabel(key, value)])
}

function routeBadges(item: RouteItem): string[] {
  const attributes = item.attributes ?? {}
  const badges: string[] = []
  if (attributes.recommended === true) badges.push('推荐')
  if (attributes.fastest === true) badges.push('最快')
  if (attributes.shortest === true) badges.push('最短')
  if (attributes.fewest_tolls === true) badges.push('少收费')
  if (attributes.no_highway === true) badges.push('不走高速·推断')
  return badges.length ? badges : ['备选']
}

function routeToll(item: RouteItem): string {
  const tolls = item.attributes?.tolls_cny
  return typeof tolls === 'number' ? `收费 ¥${tolls}` : '收费未知'
}

function placeSummary(item: PlaceItem): string {
  const attributes = item.attributes ?? {}
  const parts: string[] = []
  const price = attributes.price_cny
  if (typeof price === 'number') parts.push(`¥${price}`)
  const rating = attributes.rating
  if (typeof rating === 'number') parts.push(`评分 ${rating}`)
  const distance = attributes.distance_m
  if (typeof distance === 'number') parts.push(distanceLabel(distance))
  return parts.join(' · ')
}
</script>

<template>
  <!-- Structured card: the entries themselves are the selectable references. -->
  <article v-if="items.length > 0" class="result-card">
    <span class="result-heading">
      <strong>{{ result.title }}</strong>
      <small>{{ source[result.source] }}</small>
    </span>
    <span>{{ weather + result.text }}</span>
    <small v-if="result.degraded" class="notice">{{ degraded[result.source] }}</small>
    <button v-for="item in items" :key="item.id" type="button"
            :class="['result-item', { 'route-option': item.kind === 'route', selected: selectedId === referenceId(item) }]"
            :data-testid="item.kind === 'route' ? 'route-item' : 'result-item'"
            :data-route-index="item.kind === 'route' ? item.attributes?.route_index : undefined"
            :data-selected="item.kind === 'route' ? item.attributes?.selected === true : undefined"
            :aria-pressed="selectedId === referenceId(item)" @click="$emit('select', referenceId(item))">
      <span class="item-line">
        <strong class="item-label">{{ item.label }}</strong>
        <small class="item-source">{{ source[item.source] }}</small>
      </span>
      <span v-if="item.kind === 'route'" class="item-line item-detail">
        {{ distanceLabel((item as RouteItem).distance_m) }} · {{ durationLabel((item as RouteItem).duration_s) }}
        <span class="route-fee">{{ routeToll(item as RouteItem) }}</span>
        <small v-if="(item as RouteItem).geometry.crs === 'wgs84'">WGS84 坐标，未在地图绘制</small>
      </span>
      <span v-if="item.kind === 'route'" class="route-badges">
        <span v-for="badge in routeBadges(item as RouteItem)" :key="badge" class="route-badge">{{ badge }}</span>
      </span>
      <span v-else-if="item.kind === 'seat'" class="item-line item-detail">
        {{ (item as SeatItem).row }}排 {{ (item as SeatItem).number }}座 ·
        <span :class="['seat-state', { unavailable: !(item as SeatItem).available }]">
          {{ (item as SeatItem).available ? '可选' : '已占用' }}
        </span>
      </span>
      <span v-else-if="item.kind === 'dining' || item.kind === 'poi'" class="item-line item-detail">
        {{ (item as PlaceItem).address }} {{ placeSummary(item as PlaceItem) }}
      </span>
      <span v-for="[key, value] in extraAttributes(item)" :key="key" class="item-line item-detail">
        {{ key }} {{ value }}
      </span>
    </button>
  </article>
  <!-- Plain-text card: one selectable step-level reference. -->
  <button v-else class="result-card" type="button" :aria-pressed="selectedId === cardId"
          @click="$emit('select', cardId)">
    <span class="result-heading">
      <strong>{{ result.title }}</strong>
      <small>{{ source[result.source] }}</small>
    </span>
    <span>{{ weather + result.text }}</span>
    <small v-if="result.degraded" class="notice">{{ degraded[result.source] }}</small>
  </button>
</template>
