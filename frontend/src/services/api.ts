import type { components } from '../types/generated/contracts'

type Schema = components['schemas']

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options)
  if (!response.ok) {
    const error = await response.json().catch(() => null) as Schema['ErrorDetail'] | null
    throw new Error(error?.message ?? '后端请求失败。')
  }
  return await response.json() as T
}

export const getVehicle = () => request<Schema['VehicleState']>('/api/v1/vehicle/state')
export const getHealth = () => request<Record<string, string>>('/api/v1/health')
export const getTraces = (session: string) =>
  request<Schema['TraceEvent'][]>(`/api/v1/traces?session_id=${encodeURIComponent(session)}`)
export const sendChat = (body: Schema['AgentRequest']) => request<Schema['AgentResponse']>('/api/v1/chat', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})
