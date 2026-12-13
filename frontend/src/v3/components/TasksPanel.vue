<script setup lang="ts">
/** Tasks & scenarios centre. Data comes from CockpitSnapshot.tasks (TaskRecord);
 * every decision goes through POST /api/v4/commands with the server task version and
 * request id — the UI never grants or executes anything itself. */
import { computed } from 'vue'
import type { components } from '../contracts'

type Task = components['schemas']['TaskRecord']
type Confirmation = components['schemas']['ActionConfirmation']

const props = defineProps<{ tasks: Task[]; busy: boolean }>()
const emit = defineEmits<{
  command: [task: Task, decision: 'confirm' | 'reject' | 'pause' | 'resume' | 'cancel', confirmationId?: string]
}>()

const AWAIT = new Set(['pending', 'active', 'triggered', 'running', 'paused'])
const stateLabels: Record<Task['state'], string> = {
  draft: '草稿', pending: '待确认', active: '已启用', triggered: '已触发', running: '执行中',
  completed: '已完成', failed: '失败', paused: '已暂停', cancelled: '已取消', expired: '已过期',
}

const awaiting = computed(() => props.tasks.filter(t => AWAIT.has(t.state)))
const history = computed(() => props.tasks.filter(t => !AWAIT.has(t.state)))

function conditionSummary(task: Task): string {
  const parts: string[] = []
  for (const cond of task.rule.all_of) {
    if (cond.kind === 'soc_below') parts.push(`电量 < ${cond.threshold_pct}%`)
    else if (cond.kind === 'motion') parts.push(cond.equals === 'driving' ? '行驶中' : '驻车')
    else {
      const s = new Date(cond.start), e = new Date(cond.end)
      parts.push(`${s.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}–${e.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`)
    }
  }
  return parts.length ? parts.join(' 且 ') : '无条件'
}

function actionSummary(task: Task): string {
  const action = task.rule.action
  if (action.kind === 'set_temperature') return `主驾温度设为 ${action.value_c}°C`
  return `主驾温度调整 ${action.delta_c > 0 ? '+' : ''}${action.delta_c}°C`
}

function timeShort(iso: string | null | undefined): string {
  if (!iso) return '—'
  try { return new Date(iso).toLocaleString([], { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) } catch { return '—' }
}

/** A pending task exposes its server-issued ActionConfirmation for the decision. */
function taskConfirmation(task: Task): Confirmation | null {
  return task.state === 'pending' ? (task.confirmation ?? null) : null
}
</script>

<template>
  <div class="tscroll" data-testid="tasks-panel">
    <p v-if="tasks.length === 0" class="empty panel" style="padding:18px">
      暂无场景与任务。用对话创建(如"下雨就开除湿"或"十分钟后再提醒我"),场景与持续任务会集中在这里管理。
    </p>

    <div v-if="awaiting.length" class="tgroup">
      <h3>进行中 / 待确认 ({{ awaiting.length }})</h3>
      <div v-for="task in awaiting" :key="task.task_id" class="tcard" :data-state="task.state">
        <div class="th">
          <b>{{ actionSummary(task) }}</b>
          <span class="tstate" :class="task.state" :data-testid="task.state === 'pending' ? 'task-pending' : 'task-state'">{{ stateLabels[task.state] }}</span>
        </div>
        <small>条件:{{ conditionSummary(task) }} · 每次触发需确认 · 更新于 {{ timeShort(task.updated_at) }}</small>
        <small v-if="task.reason" style="color:var(--ink-3)">说明:{{ task.reason }}</small>
        <small v-if="task.notification" :data-testid="'task-notification'" style="color:var(--warn)"><span class="dot degraded" aria-hidden="true"></span>{{ task.notification.text }}</small>
        <div class="rops" v-if="taskConfirmation(task)">
          <button type="button" class="pill-btn" :disabled="busy"
                  :data-testid="'task-confirm'" @click="emit('command', task, 'confirm', taskConfirmation(task)!.confirmation_id)">确认执行</button>
          <button type="button" class="pill-btn" :disabled="busy"
                  data-testid="task-reject" @click="emit('command', task, 'reject')">拒绝</button>
        </div>
        <div class="rops" v-else-if="task.state === 'active'">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-pause" @click="emit('command', task, 'pause')">暂停</button>
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-cancel" @click="emit('command', task, 'cancel')">取消</button>
        </div>
        <div class="rops" v-else-if="task.state === 'paused'">
          <button type="button" class="pill-btn" :disabled="busy" data-testid="task-resume" @click="emit('command', task, 'resume')">恢复</button>
          <button type="button" class="pill-btn" :disabled="busy" @click="emit('command', task, 'cancel')">取消</button>
        </div>
      </div>
    </div>

    <div v-if="history.length" class="tgroup collapse-on-drive">
      <h3>历史 ({{ history.length }})</h3>
      <div v-for="task in history" :key="task.task_id" class="tcard">
        <div class="th"><b>{{ actionSummary(task) }}</b>
          <span class="tstate" :class="task.state">{{ stateLabels[task.state] }}</span></div>
        <small>{{ conditionSummary(task) }} · {{ timeShort(task.updated_at) }}<template v-if="task.reason"> · {{ task.reason }}</template></small>
      </div>
    </div>
  </div>
</template>
