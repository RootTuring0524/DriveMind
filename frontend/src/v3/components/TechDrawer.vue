<script setup lang="ts">
/** Technical detail drawer — judge/diagnostic view. Token usage, tool outcomes,
 * before/after operations, policies and provenance live here, completely separate
 * from the driver-facing cockpit (UI-09/UI-12). */
import { computed } from 'vue'
import type { components } from '../contracts'
import type { Exchange } from './types'

type Policy = components['schemas']['ActionPolicy']

const props = defineProps<{ turns: Exchange[]; policies: Policy[]; open: boolean }>()
defineEmits<{ close: [] }>()

const latest = computed(() => props.turns.at(-1))

const pathLabels = { fast: '快路径(零模型)', slow: '模型规划', fallback: '降级回复', ui: '界面选择' } as const
const statusLabels = { success: '成功', partial: '部分完成', failed: '失败', clarify: '待澄清' } as const

function beforeAfter(op: components['schemas']['Operation']): string {
  const diff: string[] = []
  for (const key of ['temperature_c', 'volume', 'climate', 'playing'] as const) {
    if (op.before[key] !== op.after[key]) diff.push(`${key}: ${String(op.before[key])} → ${String(op.after[key])}`)
  }
  return diff.length ? diff.join(' · ') : '无变化'
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="drawer-mask" @click="$emit('close')"></div>
    <aside v-if="open" class="drawer" data-testid="tech-drawer" aria-label="技术详情">
      <button type="button" class="close" data-testid="tech-drawer-close" @click="$emit('close')">✕</button>
      <h3>技术详情(诊断/评审视图)</h3>
      <p style="font-size:12.5px;color:var(--ink-2)">与座舱主界面完全隔离;数据来自服务端真实回执,无本地推断。</p>

      <template v-if="latest">
        <div class="trace-card" data-testid="tech-turn">
          <b>最近一轮 · {{ statusLabels[latest.answer.status] }} · {{ pathLabels[latest.answer.path] }}</b>
          <table>
            <tr><td>turn_id</td><td>{{ latest.answer.turn_id }}</td></tr>
            <tr><td>会话</td><td>{{ latest.answer.session_id }}</td></tr>
            <tr><td>端到端耗时</td><td>{{ latest.answer.latency_ms }} ms</td></tr>
            <tr v-if="latest.answer.error"><td>错误</td><td style="color:var(--warn)">{{ latest.answer.error }}</td></tr>
            <tr><td>模型调用 / tokens</td><td>{{ latest.answer.usage.llm_calls }} 次 · 输入 {{ latest.answer.usage.input_tokens ?? '—' }} / 输出 {{ latest.answer.usage.output_tokens ?? '—' }}</td></tr>
          </table>
        </div>

        <div class="trace-card" v-if="latest.answer.outcomes.length">
          <b>计划步骤({{ latest.answer.outcomes.length }})</b>
          <pre>{{ latest.answer.outcomes.map(o => `${o.step_id}: ${o.tool}(${JSON.stringify(o.arguments)})`).join('\n') }}</pre>
        </div>
        <div class="trace-card" v-if="latest.answer.actual_calls.length">
          <b>实际调用({{ latest.answer.actual_calls.length }})</b>
          <pre>{{ latest.answer.actual_calls.map(o => `${o.step_id}: ${o.tool}${o.result ? ' → ' + o.result.title : ''}`).join('\n') }}</pre>
        </div>
        <div class="trace-card" v-if="latest.answer.operations.length">
          <b>车辆写操作(前 → 后,可撤销依据)</b>
          <pre>{{ latest.answer.operations.map(op => `${op.tool} [${op.speaker === 'driver' ? '主驾' : '副驾'}] ${beforeAfter(op)}`).join('\n') }}</pre>
        </div>
      </template>
      <p v-else class="empty">暂无对话轮次数据。</p>

      <div class="trace-card" v-if="policies.length">
        <b>动作策略(服务端下发,共 {{ policies.length }} 条)</b>
        <table>
          <tr v-for="p in policies" :key="p.tool">
            <td>{{ p.tool }}</td>
            <td>{{ { read: '读取', simulated_write: '模拟写入' }[p.risk] }} ·
              {{ { read: '允许', explicit_request: '需明确请求' }[p.permission] }} ·
              场景:{{ { deny: '拒绝', confirm_parked: '驻车确认' }[p.scenario] }}</td>
          </tr>
        </table>
      </div>
    </aside>
  </Teleport>
</template>
