import type { components } from '../types/generated/contracts-v2'

export type V2 = components['schemas']
export type ServerEvent = V2['VehicleEvent'] | V2['UIEvent'] | V2['MediaEvent-Output'] | V2['SpeechEvent-Output']
export type ClientEvent = V2['VehicleSubscribe-Input'] | V2['MusicSubscribe'] | V2['MusicPlayerReceipt-Input'] | V2['PlaybackReceipt-Input']
export type Result = V2['ToolSucceeded-Output']['result']

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v2' + path, { cache: 'no-store', ...options })
  if (!response.ok) {
    const error = await response.json().catch(() => null) as V2['ErrorDetail'] | null
    throw new Error(error?.message ?? `服务请求失败（${response.status}）`)
  }
  return response.status === 204 ? undefined as T : await response.json() as T
}

export function post<T>(path: string, payload: unknown, signal?: AbortSignal) {
  return request<T>(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal,
  })
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : '操作失败，请稍后重试。'
}
