<script setup lang="ts">
import type { components } from './contracts'

defineProps<{ result: components['schemas']['ToolResult']; selected: boolean }>()
defineEmits<{ select: [] }>()

const source = { mock: '模拟数据', real: '实时服务', cache: '缓存', simulator: '车辆仿真' }
</script>

<template>
  <button class="result-card" type="button" :aria-pressed="selected" @click="$emit('select')">
    <span class="result-heading">
      <strong>{{ result.title }}</strong>
      <small>{{ source[result.source] }}</small>
    </span>
    <span>{{ result.text }}</span>
    <small v-if="result.degraded" class="notice">实时服务不可用，已切换到模拟数据</small>
  </button>
</template>
