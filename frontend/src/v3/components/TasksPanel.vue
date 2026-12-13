<script setup lang="ts">
/** Tasks & scenarios centre (F4). Data comes from CockpitSnapshot.tasks and
 * .notifications. Every decision goes through the server: /api/v4/commands for task
 * lifecycle, /api/v4/rules/preview + /rules for creation, /api/v4/rules/change for
 * versioned replace/delete, /api/v4/notifications/read for acknowledgements. The UI
 * never grants authority, never fabricates IDs, and renders unknown condition or
 * action kinds honestly instead of guessing. */
import { computed, ref } from 'vue'
import type { components } from '../contracts'

type Task = components['schemas']['TaskRecord']
type Confirmation = components['schemas']['ActionConfirmation']
type Notification = components['schemas']['Notification']
type Condition = components['schemas']['ScenarioRule']['all_of'][number]
type RuleAction = components['schemas']['ScenarioRule']['action']

const props = defineProps<{ tasks: Task[]; notifications: Notification[]; busy: boolean
  previewError: string; preview: components['schemas']['ScenarioRule'] | null }>()
const emit = defineEmits<{
  command: [task: Task, decision: 'confirm' | 'reject' | 'pause' | 'resume' | 'cancel', confirmationId?: string]
  preview: [query: string]
  'preview-cancel': []
  save: [rule: components['schemas']['ScenarioRule']]
  replace: [task: Task, rule: components['schemas']['ScenarioRule']]
  delete: [task: Task]
  'notification-op': [notification: Notification, operation: 'read' | 'dismiss']
}>()

const AWAIT = new Set(['pending', 'active', 'triggered', 'running', 'paused'])
const stateLabels: Record<Task['state'], string> = {
  draft: '草稿', pending: '待确认', active: '已启用', triggered: '已触发', running: '执行中',
  completed: '已完成', failed: '失败', paused: '已暂停', cancelled: '已取消', expired: '已过期',
}
const WEATHER_TEXT: Record<string, string> = { rain: '下雨', snow: '下雪', clear: '晴', cloudy: '多云' }
const BUSINESS_TEXT: Record<string, string> = {
  active: '进行中', near_destination: '接近目的地', arrived: '已到达', available: '可用',
  unavailable: '不可用', charge_required: '需要补能', sufficient: '充足',
}
const SPEECH_CHANNEL: Record<string, string> = { input: '语音识别', output: '语音播报' }

/* ---------------- preview creation / versioned edit ---------------- */
const draftQuery = ref('')
const editing = ref<Task | null>(null)
const preview = computed(() => props.preview)
const previewError = computed(() => props.previewError)
const showHistory = ref(false)

function startEdit(task: Task) {
  editing.value = task
  draftQuery.value = ''
  emit('preview-cancel')
}
function cancelEdit() {
  editing.value = null
  draftQuery.value = ''
  emit('preview-cancel')
}

const awaiting = computed(() => props.tasks.filter(t => AWAIT.has(t.state)))
const history = computed(() => props.tasks.filter(t => !AWAIT.has(t.state)))
const activeNotifications = computed(() => props.notifications.filter(n => !n.dismissed_at && !n.read_at))
const pastNotifications = computed(() => props.notifications.filter(n => n.dismissed_at || n.read_at))

/* ---------------- typed condition rendering ---------------- */
function hm(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '无效时间'
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
function shortId(id: string | null | undefined): string {
  return id ? id.slice(0, 8) : '未知ID'
}
function conditionText(cond: Condition): string {
  switch (cond.kind) {
    case 'soc_below': return `电量低于 ${cond.threshold_pct}%`
    case 'energy_reserve_below': return `能源余量低于 ${cond.threshold_pct}%`
    case 'motion': return cond.equals === 'driving' ? '模拟行驶中' : '驻车'
    case 'time_window': return `${hm(cond.start)}–${hm(cond.end)} 时间窗`
    case 'weather_observed': return `${cond.city}${WEATHER_TEXT[cond.equals] ?? cond.equals}`
    case 'journey_ready': return `行程 ${shortId(cond.plan_id)} 就绪`
    case 'route_reachability': return `行程 ${shortId(cond.plan_id)} 路线${({ verified: '已验证可达成', infeasible: '不可达', charging_required: '需补能后可达' } as Record<string, string>)[cond.equals] ?? cond.equals}`
    case 'task_completed': return `任务 ${shortId(cond.task_id)} 已完成`
    case 'task_failed': return `任务 ${shortId(cond.task_id)} 已失败`
    case 'speech_health': return `${SPEECH_CHANNEL[cond.channel] ?? cond.channel}${cond.equals === 'ready' ? '正常' : cond.equals === 'degraded' ? '降级' : cond.equals === 'unavailable' ? '不可用' : cond.equals}`
    case 'business_fact': return `出行事实:${({ navigation: '导航', parking: '停车', energy: '能源' } as Record<string, string>)[cond.domain] ?? cond.domain} ${BUSINESS_TEXT[cond.equals] ?? cond.equals}`
    default: return `未知条件类型 ${JSON.stringify(cond).slice(0, 60)}`
  }
}

function actionSummary(action: RuleAction): string {
  switch (action.kind) {
    case 'set_temperature': return `主驾温度设为 ${action.value_c}°C`
    case 'adjust_temperature': return `主驾温度调整 ${action.delta_c > 0 ? '+' : ''}${action.delta_c}°C`
    case 'remind': return `提醒:${action.text}${action.repeat ? '(每次满足都提醒)' : ''} · 优先级 ${action.priority === 'low' ? '低' : '普通'}`
    case 'steps': return `多步骤(${action.steps.length} 步):${action.steps.map(s => s.tool).join(' → ')}`
    case 'follow_on': return `后续任务:满足 ${action.all_of.length} 个条件后创建`
    default: return `未知动作类型 ${JSON.stringify(action).slice(0, 60)}`
  }
}

function detailText(task: Task): string {
  const parts = [`条件:${task.rule.all_of.length ? task.rule.all_of.map(conditionText).join(' 且 ') : '无条件'}`,
    `动作:${actionSummary(task.rule.action)}`]
  if (task.rule.cooldown_s) parts.push(`冷却 ${task.rule.cooldown_s}s`)
  return parts.join(' · ')
}

function taskConfirmation(task: Task): Confirmation | null {
  return task.state === 'pending' ? (task.confirmation ?? null) : null
}

function confirmActionLabel(task: Task): string {
  const conf = taskConfirmation(task)
  if (!conf) return '确认执行'
  const action = conf.action
  if (action.kind === 'set_temperature') return `确认:主驾温度 ${action.value_c}°C`
  if (action.kind === 'steps') return `确认:执行 ${action.steps.length} 步`
  return '确认执行'
}
</script>

<template>
  <div class="tscroll" data-testid="tasks-panel">
    <!-- 场景创建 / 版本化替换 -->
    <div class="tcard" data-testid="rule-draft">
      <div class="th"><b>{{ editing ? '版本化编辑:替换任务 ' + shortId(editing.task_id) : '自然语言创建场景' }}</b>
        <button v-if="editing" type="button" class="pill-btn" @click="cancelEdit">退出编辑</button></div>
      <small>例如:创建场景:每当电量低于20%就提醒我找充电桩 · 下雨的话提醒我关车窗 · 每当接近目的地就提醒我找停车</small>
      <div class="ctrl-row">
        <input v-model="draftQuery" style="flex:1;background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)"
               :placeholder="editing ? '输入替换后的场景描述…' : '描述场景条件与动作…'"
               data-testid="rule-input" @keyup.enter="emit('preview', draftQuery)">
        <button type="button" class="pill-btn" :disabled="busy || !draftQuery.trim()" data-testid="rule-preview"
                @click="emit('preview', draftQuery)">{{ editing ? '生成替换预览' : '生成预览' }}</button>
      </div>
      <div v-if="preview" class="cand sel" data-testid="rule-preview-card">
        <div class="ch"><b>预览(尚未生效)</b><span class="tstate pending">待确认</span></div>
        <small>条件:{{ preview.all_of.length ? preview.all_of.map(conditionText).join(' 且 ') : '无条件' }}</small>
        <small>动作:{{ actionSummary(preview.action) }}</small>
        <small>有效期至 {{ hm(preview.expires_at) }} · 冷却 {{ preview.cooldown_s }}s · 授权 {{ preview.authorization === 'confirm_each' ? '每次触发需确认' : preview.authorization }}</small>
        <div class="rops">
          <button type="button" class="primary" :disabled="busy" data-testid="rule-save"
                  @click="editing ? emit('replace', editing, preview) : emit('save', preview)">
            {{ editing ? '保存为新版本' : '确认保存' }}</button>
          <button type="button" class="ghost" :disabled="busy" @click="emit('preview-cancel')">放弃</button>
        </div>
      </div>
      <small v-if="previewError" style="color:var(--warn)" data-testid="rule-preview-error">{{ previewError }}</small>
    </div>

    <!-- 主动提醒 -->
    <div v-if="activeNotifications.length" class="tgroup">
      <h3>主动提醒 ({{ activeNotifications.length }})</h3>
      <div v-for="notif in activeNotifications" :key="notif.notification_id" class="tcard" :data-testid="'notification-item'">
        <div class="th"><b style="font-weight:500"><span class="dot" :class="notif.priority === 'urgent' ? 'real' : 'sim'" aria-hidden="true"></span>{{ notif.text }}</b>
          <span class="tstate" :class="notif.priority === 'urgent' ? 'pending' : 'active'">{{ notif.priority === 'urgent' ? '紧急' : notif.priority === 'normal' ? '提醒' : '低优先' }}</span></div>
        <small>任务 {{ shortId(notif.task_id) }} · 有效至 {{ hm(notif.expires_at) }}</small>
        <div class="rops">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="notification-read"
                  @click="emit('notification-op', notif, 'read')">标为已读</button>
          <button type="button" class="pill-btn" :disabled="busy" data-testid="notification-dismiss"
                  @click="emit('notification-op', notif, 'dismiss')">忽略</button>
        </div>
      </div>
    </div>

    <!-- 待确认 / 进行中 -->
    <div v-if="awaiting.length" class="tgroup">
      <h3>进行中 / 待确认 ({{ awaiting.length }})</h3>
      <div v-for="task in awaiting" :key="task.task_id" class="tcard" :data-state="task.state">
        <div class="th">
          <b>{{ actionSummary(task.rule.action) }}</b>
          <span class="tstate" :class="task.state" :data-testid="task.state === 'pending' ? 'task-pending' : 'task-state'">{{ stateLabels[task.state] }}</span>
        </div>
        <small :data-testid="'task-detail'">{{ detailText(task) }}</small>
        <small>版本 v{{ task.version }} · 更新于 {{ hm(task.updated_at) }} · 授权:每次触发需确认</small>
        <small v-if="task.reason" style="color:var(--ink-3)">说明:{{ task.reason }}</small>
        <small v-if="task.latched" style="color:var(--warn)"><span class="dot degraded" aria-hidden="true"></span>条件已满足并保持(冷却或待处置)</small>
        <small v-if="task.recovery" style="color:var(--info)" data-testid="task-recovery">
          <span class="dot est" aria-hidden="true"></span>恢复自会话 {{ shortId(task.recovery.source_session) }}({{ task.recovery.previous_state }}) · 要求:{{ task.recovery.requirements.map(r => ({ resume: '手动恢复', fresh_facts: '需要新观测', confirm_write: '写入需重新确认' }[r])).join(' + ') }}
        </small>
        <small v-if="task.notification" style="color:var(--warn)"><span class="dot degraded" aria-hidden="true"></span>{{ task.notification.text }}</small>
        <div class="rops" v-if="taskConfirmation(task)">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-confirm"
                  @click="emit('command', task, 'confirm', taskConfirmation(task)!.confirmation_id)">{{ confirmActionLabel(task) }}</button>
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-reject"
                  @click="emit('command', task, 'reject', taskConfirmation(task)!.confirmation_id)">拒绝</button>
        </div>
        <div class="rops" v-else-if="task.state === 'active'">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-pause" @click="emit('command', task, 'pause')">暂停</button>
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-cancel" @click="emit('command', task, 'cancel')">取消</button>
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-edit" @click="startEdit(task)">编辑</button>
        </div>
        <div class="rops" v-else-if="task.state === 'paused'">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-resume" @click="emit('command', task, 'resume')">恢复</button>
          <button type="button" class="pill-btn" :disabled="busy" @click="emit('command', task, 'cancel')">取消</button>
          <button type="button" class="pill-btn" :disabled="busy" @click="startEdit(task)">编辑</button>
        </div>
        <div class="rops" v-else-if="task.state === 'running' || task.state === 'triggered'">
          <button type="button" class="pill-btn" :disabled="busy" @click="emit('command', task, 'cancel')">取消</button>
        </div>
      </div>
    </div>
    <p v-if="!awaiting.length && !activeNotifications.length && !history.length" class="empty panel" style="padding:18px">
      暂无场景与任务。用上方输入创建,例如"每当电量低于20%就提醒我找充电桩"。
    </p>

    <!-- 历史 -->
    <div v-if="history.length" class="tgroup">
      <h3>历史 ({{ history.length }}) <button type="button" class="pill-btn" @click="showHistory = !showHistory">{{ showHistory ? '收起' : '展开' }}</button></h3>
      <template v-if="showHistory">
        <div v-for="task in history" :key="task.task_id" class="tcard">
          <div class="th"><b>{{ actionSummary(task.rule.action) }}</b>
            <span class="tstate" :class="task.state">{{ stateLabels[task.state] }}</span></div>
          <small>{{ detailText(task) }} · 版本 v{{ task.version }} · {{ hm(task.updated_at) }}<template v-if="task.reason"> · {{ task.reason }}</template></small>
          <div class="rops">
            <button type="button" class="pill-btn" :disabled="busy" @click="startEdit(task)">以此为基替换</button>
            <button type="button" class="pill-btn" :disabled="busy" data-testid="task-delete" @click="emit('delete', task)">删除记录</button>
          </div>
        </div>
      </template>
    </div>

    <!-- 通知历史 -->
    <div v-if="pastNotifications.length" class="tgroup collapse-on-drive">
      <h3>提醒历史 ({{ pastNotifications.length }})</h3>
      <div v-for="notif in pastNotifications" :key="notif.notification_id" class="tcard">
        <div class="th"><b style="font-weight:400">{{ notif.text }}</b>
          <span class="tstate done">{{ notif.dismissed_at ? '已忽略' : '已读' }}</span></div>
        <small>任务 {{ shortId(notif.task_id) }} · 有效至 {{ hm(notif.expires_at) }}</small>
      </div>
    </div>
  </div>
</template>
