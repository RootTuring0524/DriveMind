import { defineStore } from 'pinia'
import { ref } from 'vue'
import { getHealth, getTraces, sendChat } from '../services/api'
import type { components } from '../types/generated/contracts'

type Schema = components['schemas']
type Turn = { message: string; response?: Schema['AgentResponse']; error?: string }
const historyLimit = 20

export const useAgent = defineStore('agent', () => {
  let session = crypto.randomUUID()
  const turns = ref<Turn[]>([])
  const traces = ref<Schema['TraceEvent'][]>([])
  const mode = ref('')
  const traceError = ref('')
  const pending = ref(false)

  async function loadMode() {
    try {
      mode.value = (await getHealth()).model_mode
    } catch {
      mode.value = ''
    }
  }

  function newSession() {
    if (pending.value) return
    session = crypto.randomUUID()
    turns.value = []
    traces.value = []
    traceError.value = ''
  }

  async function submit(message: string) {
    if (pending.value || !message.trim()) return
    pending.value = true
    traceError.value = ''
    let turn: Turn
    try {
      const response = await sendChat({ session_id: session, message, ui_context: { screen: 'cockpit' } })
      turn = { message, response }
      mode.value = response.model
    } catch (cause) {
      turn = { message, error: cause instanceof Error ? cause.message : '指令发送失败。' }
    }
    turns.value = [...turns.value, turn].slice(-historyLimit)
    try {
      if (turn.response) {
        const retained = new Set(turns.value.map(item => item.response?.request_id))
        traces.value = (await getTraces(session)).filter(event => retained.has(event.request_id))
      }
    } catch {
      traceError.value = '暂时无法读取执行记录。'
    } finally {
      pending.value = false
    }
  }

  return { turns, traces, mode, traceError, pending, loadMode, newSession, submit }
})
