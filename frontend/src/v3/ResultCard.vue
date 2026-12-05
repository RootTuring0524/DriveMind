<script setup lang="ts">
import type { components } from './contracts'

defineProps<{ cardId: string; result: components['schemas']['ToolResult']; selectedId?: string }>()
defineEmits<{ select: [id: string] }>()

const source = { mock: '模拟数据', real: '实时服务', cache: '缓存', simulator: '车辆仿真' }
</script>

<template>
  <article v-if="result.data" class="result-card">
    <span class="result-heading"><strong>{{ result.title }}</strong><small>{{ source[result.source] }}</small></span>
    <span>{{ result.text }}</span>
    <small v-if="result.degraded" class="notice">实时服务不可用，已切换到模拟数据</small>
    <button v-for="item in result.data.items" :key="item.id" type="button"
            :aria-pressed="selectedId === `${cardId}.${item.id}`" @click="$emit('select', `${cardId}.${item.id}`)">
      {{ item.label }} · {{ source[item.source] }}
    </button>
  </article>
  <button v-else class="result-card" type="button" :aria-pressed="selectedId === cardId"
          @click="$emit('select', cardId)">
    <span class="result-heading">
      <strong>{{ result.title }}</strong>
      <small>{{ source[result.source] }}</small>
    </span>
    <span>{{ result.text }}</span>
    <small v-if="result.degraded" class="notice">实时服务不可用，已切换到模拟数据</small>
  </button>
</template>
