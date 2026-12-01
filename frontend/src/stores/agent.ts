import { defineStore } from 'pinia'
import { ref } from 'vue'

import { getHealth, getTraces, sendChat } from '../services/api'
import type { components } from '../types/generated/contracts'

type Schema = components['schemas']

export const useAgent = defineStore('agent', () => {
  const session = crypto.randomUUID()
  const result = ref<Schema['AgentResponse']>()
  const traces = ref<Schema['TraceEvent'][]>([])
  const mode = ref('')
  const error = ref('')
  const traceError = ref('')
  const pending = ref(false)

  async function loadMode() {
    try {
      mode.value = (await getHealth()).model_mode
    } catch {
      mode.value = ''
    }
  }

  async function submit(message: string) {
    if (pending.value || !message.trim()) return
    pending.value = true
    error.value = ''
    traceError.value = ''
    try {
      result.value = await sendChat({ session_id: session, message, ui_context: { screen: 'cockpit' } })
      mode.value = result.value.model
      try {
        traces.value = await getTraces(session)
      } catch {
        traceError.value = '暂时无法读取执行记录。'
      }
    } catch (cause) {
      result.value = undefined
      error.value = cause instanceof Error ? cause.message : '指令发送失败。'
    } finally {
      pending.value = false
    }
  }

  return { result, traces, mode, error, traceError, pending, loadMode, submit }
})
