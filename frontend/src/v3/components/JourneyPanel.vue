<script setup lang="ts">
/** Journey tab: the independent JourneyPlan from the cockpit snapshot. Ordinary turn
 * results never overwrite it; `journey_stale` marks an outdated baseline honestly.
 * Amendments go through POST /api/v4/journeys/change as intents — re-planning and
 * validation stay server-side (DriveJourney). Unknown charging facts stay "未知". */
import { computed, ref } from 'vue'
import type { components } from '../contracts'

type Journey = components['schemas']['JourneyPlan']
type Candidate = components['schemas']['JourneyCandidate']
type JourneyEdit = components['schemas']['JourneyEdit'] | null | undefined

type PlaceItem = components['schemas']['PlaceItem']

const props = defineProps<{
  journey: Journey | null | undefined
  stale: boolean
  journeyEdit: JourneyEdit
  busy: boolean
  /** Server planning outcome: clarification candidates or failure explanation. */
  planOutcome: components['schemas']['JourneyPlanOutcome'] | null
}>()
const emit = defineEmits<{
  'change-journey': [edit: { destinationQuery?: string; arriveBy?: string | null }]
  'cancel-journey': []
  replan: []
  plan: [request: { destinationQuery: string; originQuery?: string; city?: string; departAt: string; arriveBy: string; stopQuery?: string; reservePct?: number }]
  'pick-candidate': [place: PlaceItem, base: { destinationQuery: string; departAt: string; arriveBy: string; originQuery?: string; city?: string }]
}>()

const destQuery = ref('')
const arriveBy = ref('')
const showChange = ref(false)
const showPlanForm = ref(false)
const planDest = ref('')
const planOrigin = ref('')
const planCity = ref('上海')
const planDepart = ref('')
const planArrive = ref('')
const planStop = ref('')
const planReserve = ref(15)

function submitPlan() {
  if (!planDest.value.trim() || !planDepart.value || !planArrive.value) return
  emit('plan', {
    destinationQuery: planDest.value.trim(),
    originQuery: planOrigin.value.trim() || undefined,
    city: planCity.value.trim() || undefined,
    departAt: new Date(planDepart.value).toISOString(),
    arriveBy: new Date(planArrive.value).toISOString(),
    stopQuery: planStop.value.trim() || undefined,
    reservePct: planReserve.value,
  })
}

/** Same-name candidates: the user picks explicitly; nothing is auto-selected. */
function pickCandidate(place: PlaceItem) {
  emit('pick-candidate', place, {
    destinationQuery: place.label,
    departAt: planDepart.value ? new Date(planDepart.value).toISOString() : new Date(Date.now() + 3600_000).toISOString(),
    arriveBy: planArrive.value ? new Date(planArrive.value).toISOString() : new Date(Date.now() + 7200_000).toISOString(),
    originQuery: planOrigin.value.trim() || undefined,
    city: planCity.value.trim() || undefined,
  })
}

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
    <div v-if="!journey" class="panel" style="display:grid;gap:8px" data-testid="journey-planner">
      <div class="panel-heading"><h2 style="font-size:14px">规划行程</h2>
        <button type="button" class="pill-btn" data-testid="journey-plan-toggle" @click="showPlanForm = !showPlanForm">{{ showPlanForm ? '收起' : '填写规划' }}</button></div>
      <small style="color:var(--ink-3)">也可直接对助手说"导航到云杉公园"。同名地点会列出候选由你选择;缺少可信路线/能源依据时如实提示,不编造。</small>
      <div v-if="showPlanForm" style="display:grid;gap:6px" data-testid="journey-plan-form">
        <input v-model="planDest" data-testid="journey-plan-dest" placeholder="目的地(必填,如:云杉公园)"
               style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
          <input v-model="planOrigin" placeholder="出发地(可选)" style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
          <input v-model="planCity" placeholder="城市" style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
          <input v-model="planDepart" data-testid="journey-plan-depart" type="datetime-local" aria-label="出发时间"
                 style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
          <input v-model="planArrive" data-testid="journey-plan-arrive" type="datetime-local" aria-label="到达期限"
                 style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
        </div>
        <div style="display:grid;grid-template-columns:1fr 88px;gap:6px">
          <input v-model="planStop" placeholder="途经点(可选)" style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
          <input v-model.number="planReserve" type="number" min="5" max="40" aria-label="安全余量百分比"
                 style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
        </div>
        <button type="button" class="primary" style="justify-self:start;background:var(--brand);color:#09261e;border-color:var(--brand);font-weight:600;padding:7px 16px"
                :disabled="busy || !planDest.trim() || !planDepart || !planArrive" data-testid="journey-plan-submit"
                @click="submitPlan">规划路线</button>
      </div>
      <div v-if="planOutcome && planOutcome.status === 'needs_clarification'" class="cand sel" data-testid="journey-candidates">
        <div class="ch"><b>同名地点,请选择</b><span class="tstate pending">待消歧</span></div>
        <button v-for="cand in planOutcome.candidates" :key="cand.id" type="button" class="pill-btn"
                style="justify-self:start" @click="pickCandidate(cand)">{{ cand.label }} · {{ cand.address }}</button>
      </div>
      <small v-if="planOutcome && planOutcome.status !== 'planned' && planOutcome.status !== 'needs_clarification'"
             style="color:var(--warn)" data-testid="journey-plan-explanation">
        <span class="dot degraded" aria-hidden="true"></span>{{ planOutcome.status === 'unknown' ? '无法取得可信路线/能源依据' : planOutcome.status }}:{{ planOutcome.explanation }}
        <template v-if="planOutcome.unknowns.length"> · 未知项:{{ planOutcome.unknowns.join(';') }}</template>
      </small>
    </div>
    <div v-else class="tscroll" data-testid="journey-panel">
      <div class="tcard">
        <div class="th"><b>持续行程 · {{ stopShort(journey.required_stops[0]) }} → …</b>
          <span class="tstate active" data-testid="journey-active">进行中</span></div>
        <small>出发 {{ time(journey.depart_at) }} · 到达期限 {{ time(journey.arrive_by) }} · 顺序 {{ journey.stop_order === 'fixed' ? '固定' : '灵活' }}</small>
        <small v-if="stale" data-testid="journey-stale" style="color:var(--warn)">
          <span class="dot degraded" aria-hidden="true"></span>车辆或遥测基线已变化,行程结果仅供参考,建议重新规划。
        </small>
        <small v-if="journeyEdit" data-testid="journey-edit" style="color:var(--info)">
          <span class="dot est" aria-hidden="true"></span>修改已记录,等待路线与能源条件重新核验(请求 {{ stopShort(journeyEdit.request_id) }})。
        </small>
        <div class="rops" style="margin-top:4px">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="journey-change-toggle" @click="showChange = !showChange">修改目的地/时间</button>
          <button type="button" class="pill-btn" :disabled="busy" data-testid="journey-replan"
                  title="按当前路线与能源证据重新核验" @click="emit('replan')">重新计算</button>
          <button type="button" class="pill-btn" style="color:var(--danger);border-color:#5A2A2E" :disabled="busy"
                  data-testid="journey-cancel" @click="emit('cancel-journey')">取消行程</button>
        </div>
        <div v-if="showChange" style="display:grid;gap:6px;margin-top:6px" data-testid="journey-change-form">
          <input v-model="destQuery" data-testid="journey-dest-input" placeholder="新目的地(如:上海虹桥站)"
                 style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
          <input v-model="arriveBy" data-testid="journey-arrive-input" type="datetime-local"
                 style="background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
          <div class="rops">
            <button type="button" class="primary" :disabled="busy || (!destQuery.trim() && !arriveBy)" data-testid="journey-change-submit"
                    @click="emit('change-journey', { destinationQuery: destQuery.trim() || undefined, arriveBy: arriveBy || null }); showChange = false">提交修改</button>
            <button type="button" class="ghost" @click="showChange = false">放弃</button>
          </div>
          <small style="color:var(--ink-3)">修改意图由服务端核验路线与能源条件后重新发布,不立即生效。</small>
        </div>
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
