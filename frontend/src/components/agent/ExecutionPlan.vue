<script setup lang="ts">
import { computed } from 'vue'
import { toolLabel } from '../../services/toolLabels'
import type { components } from '../../types/generated/contracts'

type Schema = components['schemas']
const props = defineProps<{ response: Schema['AgentResponse'] }>()
const statusLabels = { success: '全部成功', partial: '部分成功', failed: '执行失败', clarify: '需要澄清' }
const stepLabels = { succeeded: '成功', failed: '失败', skipped: '已跳过' }
const steps = computed<Schema['ToolOutcome'][]>(() => {
  const result = props.response.tool_result
  if (props.response.outcomes?.length) return props.response.outcomes
  return result ? [{
    call_id: result.call_id,
    tool_name: result.name,
    status: result.success ? 'succeeded' : 'failed',
    result,
    error: result.error,
  }] : []
})
</script>

<template>
  <p class="response" :class="{ failure: !response.success }" role="status">{{ response.message }}</p>
  <strong v-if="response.status" data-testid="request-status">{{ statusLabels[response.status] }}</strong>
  <p v-if="response.error && !steps.some(step => step.error)" class="failure">{{ response.error.code }} · {{ response.error.message }}</p>
  <ol v-if="steps.length" class="steps" aria-label="执行步骤">
    <li v-for="step in steps" :key="step.call_id" data-testid="execution-step" :data-status="step.status">
      {{ toolLabel(step.tool_name) }} · {{ stepLabels[step.status] }}
      <small v-if="step.result"> · 决策 {{ step.result.decision.decision }}（{{ step.result.decision.code }}） · 判定版本 {{ step.result.decision.state_version }}</small>
      <small v-if="step.result?.state"> · 结果版本 {{ step.result.state.version }}</small>
      <p v-if="step.error" class="failure">{{ step.error.code }} · {{ step.error.message }}</p>
    </li>
  </ol>
</template>
