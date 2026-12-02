<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import ChatPanel from '../components/agent/ChatPanel.vue'
import TraceTimeline from '../components/agent/TraceTimeline.vue'
import ClimateControl from '../components/cockpit/ClimateControl.vue'
import VehicleStatus from '../components/cockpit/VehicleStatus.vue'
import { useAgent } from '../stores/agent'
import { useVehicle } from '../stores/vehicle'

const vehicle = useVehicle()
const agent = useAgent()
let stop = () => {}

onMounted(() => {
  stop = vehicle.start()
  void agent.loadMode()
})
onUnmounted(() => stop())
</script>

<template>
  <div class="shell">
    <header class="bar">
      <div class="brand"><span class="mark" aria-hidden="true">D</span> DriveMind</div>
      <span class="connection" :class="{ live: vehicle.live }" role="status">
        {{ vehicle.live ? '实时连接' : vehicle.state ? '实时连接中断 · 状态可能已过期' : '实时连接尚未建立 · 状态不可用' }}
      </span>
    </header>
    <main>
      <div class="title-row">
        <h1>座舱控制台</h1>
        <span class="mode">{{ agent.mode === 'mock' ? 'Mock 模式' : agent.mode === 'openai_compatible' ? '兼容模型' : '模型模式不可用' }}</span>
      </div>
      <div class="dashboard">
        <ClimateControl :state="vehicle.state" />
        <VehicleStatus :state="vehicle.state" :error="vehicle.error" />
        <ChatPanel />
        <TraceTimeline />
      </div>
    </main>
  </div>
</template>
