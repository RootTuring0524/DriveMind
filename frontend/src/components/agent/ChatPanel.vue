<script setup lang="ts">
import { ref } from 'vue'
import { useAgent } from '../../stores/agent'
import ExecutionPlan from './ExecutionPlan.vue'

const agent = useAgent()
const message = ref('')

async function send() {
  if (agent.pending || !message.value.trim()) return
  const text = message.value.trim()
  message.value = ''
  await agent.submit(text)
}

function newSession() {
  agent.newSession()
  message.value = ''
}
</script>

<template>
  <section class="card assistant" aria-labelledby="assistant">
    <h2 id="assistant">座舱助手</h2>
    <form @submit.prevent="send">
      <label for="message">文字指令</label>
      <textarea id="message" v-model="message" rows="3" maxlength="2000" placeholder="将主驾驶空调调到26度"></textarea>
      <div class="actions">
        <button type="submit" :disabled="agent.pending || !message.trim()">{{ agent.pending ? '执行中…' : '发送指令' }}</button>
        <button type="button" :disabled="agent.pending" @click="newSession">新会话</button>
      </div>
    </form>
    <ol v-if="agent.turns.length" class="turns" aria-label="会话记录">
      <li v-for="(turn, index) in agent.turns" :key="turn.response?.request_id ?? index">
        <p>{{ turn.message }}</p>
        <p v-if="turn.error" class="response failure" role="status">{{ turn.error }}</p>
        <ExecutionPlan v-if="turn.response" :response="turn.response" />
      </li>
    </ol>
  </section>
</template>
