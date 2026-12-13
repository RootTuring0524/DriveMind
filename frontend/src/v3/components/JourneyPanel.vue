<script setup lang="ts">
/** Journey tab: the independent JourneyPlan from the cockpit snapshot. Ordinary turn
 * results never overwrite it; `journey_stale` marks an outdated baseline honestly.
 * Unknown charging facts stay "未知" — the UI never invents availability or prices. */
import { computed } from 'vue'
import type { components } from '../contracts'

type Journey = components['schemas']['JourneyPlan']
type Candidate = components['schemas']['JourneyCandidate']

const props = defineProps<{ journey: Journey | null | undefined; stale: boolean }>()

const selected = computed(() =>
  props.journey?.candidates.find(c => c.route.id === props.journey?.selected_id)
    ?? props.journey?.candidates[0] ?? null)

const candidateStatus: Record<string, string> = {
  verified: '已验证', conditional: '有条件成立', unknown: '信息不全', infeasible: '不可行',
}
const stopShort = (id: string | null | undefined) => id ? id.slice(0, 8) : '起/终点'

function time(iso: string | null | undefined): string {
  if (!iso) return '—'
  try { return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) } catch { return '—' }
}
function duration(s: number | null | undefined): string {
  if (s == null) return '—'
  const m = Math.round(s / 60)
  return m >= 60 ? `${Math.floor(m / 60)}小时${m % 60}分` : `${m} 分钟`
}
function distance(m: number | null | undefined): string {
  if (m == null) return '—'
  return m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`
}
</script>

<template>
  <div class="tabpage-inner" style="display:flex;flex-direction:column;gap:10px;min-height:0;flex:1">
    <p v-if="!journey" class="empty panel" style="padding:18px">
      暂无进行中的行程。通过对话规划路线后,持续行程会固定显示在这里,不会被后续对话覆盖。
    </p>
    <div v-else class="tscroll" data-testid="journey-panel">
      <div class="tcard">
        <div class="th"><b>持续行程 · {{ stopShort(journey.required_stops[0]) }} → …</b>
          <span class="tstate active" data-testid="journey-active">进行中</span></div>
        <small>出发 {{ time(journey.depart_at) }} · 到达期限 {{ time(journey.arrive_by) }} · 顺序 {{ journey.stop_order === 'fixed' ? '固定' : '灵活' }}</small>
        <small v-if="stale" data-testid="journey-stale" style="color:var(--warn)">
          <span class="dot degraded" aria-hidden="true"></span>车辆或遥测基线已变化,行程结果仅供参考,建议重新规划。
        </small>
      </div>

      <div class="tgroup">
        <h3>停靠点</h3>
        <div class="stops">
          <div v-for="(stop, i) in journey.stops" :key="stop.stop_id ?? stop.place_id ?? i"
               class="stop" :class="{ charging: stop.charging === 'available' }"
               :data-testid="i === 0 ? 'journey-stop' : undefined">
            <span class="n">{{ stop.charging === 'available' ? '⚡' : i + 1 }}</span>
            <span style="overflow-wrap:anywhere">{{ stop.place_id }}</span>
            <small>
              停留 {{ duration(stop.dwell_s) }}
              <template v-if="stop.arrive_by"> · 期限 {{ time(stop.arrive_by) }}</template>
              · 充电 {{ stop.charging === 'available' ? '可用' : stop.charging === 'unavailable' ? '不可用' : '未知' }}
            </small>
          </div>
        </div>
      </div>

      <div class="tgroup" v-if="journey.energy">
        <h3>能源估算 <small style="font-weight:400"><span class="dot est" aria-hidden="true"></span>全部为估算值</small></h3>
        <div class="tcard">
          <small data-testid="journey-energy">
            预计可用续航 {{ journey.energy.usable_range_km != null ? Math.round(journey.energy.usable_range_km) + ' km' : '未知' }}
            · 安全余量 {{ journey.energy.reserve_pct }}%
            · 初始 SOC {{ journey.energy.initial_soc_pct != null ? journey.energy.initial_soc_pct + '%' : '未知' }}
          </small>
          <small style="color:var(--ink-3)" v-if="journey.energy.assumptions.length">假设:{{ journey.energy.assumptions.join(';') }}</small>
        </div>
      </div>

      <div class="tgroup">
        <h3>候选路线 ({{ journey.candidates.length }})</h3>
        <div v-for="cand in journey.candidates" :key="cand.route.id" class="cand"
             :class="{ sel: cand.route.id === journey.selected_id }">
          <div class="ch"><b>{{ cand.route.label }}</b>
            <span class="tstate" :class="cand.status === 'verified' ? 'completed' : cand.status === 'infeasible' ? 'failed' : 'pending'">
              {{ candidateStatus[cand.status ?? 'unknown'] ?? cand.status }}</span></div>
          <small>{{ distance(cand.route.distance_m) }} · {{ duration(cand.route.duration_s) }}
            · 预计到达 SOC {{ cand.remaining_pct != null ? cand.remaining_pct + '%' : '未知' }}
            · 能耗 {{ cand.estimated_kwh != null ? cand.estimated_kwh + ' kWh' : '未知' }}</small>
          <small v-if="cand.violations.length" style="color:var(--danger)">硬约束未满足:{{ cand.violations.join(';') }}</small>
          <small v-if="cand.unknowns.length" style="color:var(--warn)">未知项:{{ cand.unknowns.join(';') }}</small>
          <small v-if="cand.explanation" style="color:var(--ink-3)">{{ cand.explanation }}</small>
        </div>
      </div>
      <p class="empty" style="font-size:12px">补能站实际可用性需行前复检;未知价格/桩数不会作为已确认依据。</p>
    </div>
  </div>
</template>
