<script setup lang="ts">
import { ref, watchEffect } from 'vue'
import type { V2 } from './api'

const props = defineProps<{ route?: V2['Route-Output']; points: V2['Coordinates'][] }>()
const canvas = ref<HTMLCanvasElement>()
watchEffect(() => {
  const content = canvas.value?.getContext('2d')
  if (!content) return
  const geometry = props.route?.geometry
  const points = [...(geometry ?? []), ...props.points]
  const { width, height } = content.canvas
  content.clearRect(0, 0, width, height)
  if (!points.length) return
  const xs = points.map(point => point.longitude)
  const ys = points.map(point => point.latitude)
  const left = Math.min(...xs)
  const bottom = Math.min(...ys)
  const dx = Math.max(...xs) - left
  const dy = Math.max(...ys) - bottom
  const scale = Math.min((width - 100) / (dx || 0.000001), (height - 80) / (dy || 0.000001))
  function position(point: V2['Coordinates']): [number, number] {
    return [
      (width - dx * scale) / 2 + (point.longitude - left) * scale,
      (height + dy * scale) / 2 - (point.latitude - bottom) * scale,
    ]
  }
  if (geometry?.length) {
    content.beginPath()
    geometry.forEach((point, i) => {
      const [x, y] = position(point)
      if (i === 0) content.moveTo(x, y)
      else content.lineTo(x, y)
    })
    content.strokeStyle = '#3ef2bd'
    content.lineWidth = 5
    content.lineJoin = 'round'
    content.stroke()
  }
  const markers = geometry?.length ? [geometry[0], ...props.points, geometry[geometry.length - 1]] : props.points
  for (const point of markers) {
    content.beginPath()
    content.arc(...position(point), 7, 0, Math.PI * 2)
    content.fillStyle = '#e7fff5'
    content.fill()
  }
})
</script>

<template>
  <div class="s2-map-plot">
    <canvas v-if="route?.geometry?.length || points.length" ref="canvas" width="720" height="300"
      aria-label="服务端地图坐标示意"></canvas>
    <p v-else>{{ route ? '服务没有返回路线轨迹' : '等待地点或路线结果' }}</p>
  </div>
</template>
