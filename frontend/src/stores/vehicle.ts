import { defineStore } from 'pinia'
import { ref } from 'vue'
import { getVehicle } from '../services/api'
import { connectVehicleEvents } from '../services/websocket'
import type { components } from '../types/generated/contracts'

export const useVehicle = defineStore('vehicle', () => {
  const state = ref<components['schemas']['VehicleState']>()
  const live = ref(false)
  const error = ref('')

  function start(): () => void {
    let current = true
    let receivedEvent = false
    void getVehicle().then(snapshot => {
      if (current && !receivedEvent) state.value = snapshot
    }).catch(() => {
      if (current && !receivedEvent) error.value = '暂时无法读取模拟车辆。'
    })
    const disconnect = connectVehicleEvents(event => {
      if (!current) return
      receivedEvent = true
      state.value = event.state
      error.value = ''
    }, connected => {
      if (current) live.value = connected
    })
    return () => {
      current = false
      live.value = false
      disconnect()
    }
  }

  return { state, live, error, start }
})
