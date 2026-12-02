<script setup lang="ts">
import { computed } from 'vue'
import { useAgent } from '../../stores/agent'
import { toolLabel } from '../../services/toolLabels'

const agent = useAgent()
const recent = computed(() => [...agent.traces].reverse())
const stageNames = { model: '模型', tool: '工具', request: '请求' }
</script>

<template>
  <section class="card history" aria-labelledby="history">
    <h2 id="history">执行记录</h2>
    <p v-if="agent.traceError" role="status">{{ agent.traceError }}</p>
    <p v-if="!recent.length">暂无执行记录</p>
    <ul v-else>
      <li v-for="(event, index) in recent" :key="event.timestamp + index">
        <div>
          {{ stageNames[event.stage] }}
          <span v-if="event.step_index != null"> · 第 {{ event.step_index + 1 }} 步</span>
          <span v-if="event.stage === 'tool'"> · {{ toolLabel(event.tool_name) }}</span>
          <small class="trace-id">请求 {{ event.request_id }}<template v-if="event.call_id"> · 调用 {{ event.call_id }}</template></small>
          <small v-if="event.error_code">{{ event.error_code }} · </small>
          <small v-if="event.stage === 'model'">输入 token {{ event.prompt_tokens ?? '未知' }} · 输出 token {{ event.completion_tokens ?? '未知' }}</small>
        </div>
        <span>{{ event.decision ?? (event.success ? '成功' : '失败') }}</span>
        <time>{{ event.duration_ms.toFixed(1) }} ms</time>
      </li>
    </ul>
  </section>
</template>
