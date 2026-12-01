import { defineStore } from 'pinia'
import { ref } from 'vue'

import { getVehicle } from '../services/api'
import { connectVehicleEvents } from '../services/websocket'
import type { components } from '../types/generated/contracts'

export const useVehicle = defineStore('vehicle', () => {
  const state = ref<components['schemas']['VehicleState']>()
  const live = ref(false)
  const error = ref('')
  let receivedEvent = false

  function start(): () => void {
    void getVehicle().then(snapshot => {
      if (!receivedEvent) state.value = snapshot
    }).catch(() => {
      if (!receivedEvent) error.value = '暂时无法读取模拟车辆。'
    })
    return connectVehicleEvents(event => {
      receivedEvent = true
      state.value = event.state
      error.value = ''
    }, connected => { live.value = connected })
  }

  return { state, live, error, start }
})
