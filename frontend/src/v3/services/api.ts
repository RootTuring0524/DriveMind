/** Product API client aligned with Codex S3 core contracts (core.md 21eb11d):
 * POST /api/v3/speech/transcribe (single multipart field `audio`, ≤5MiB) → {status:"ok", transcript};
 * POST /api/v3/speech/synthesize ({text} 1–300 chars) → audio bytes;
 * GET /api/v3/map/config → {status:"available"|"unavailable", provider, js_key, security_service_url}.
 * Failures are structured {status:"unavailable", reason}; missing endpoints degrade explicitly. */
import type { components } from '../contracts'

type Turn = components['schemas']['TurnResult']
type TurnRequest = components['schemas']['TurnRequest']

export interface HealthInfo {
  mode: Turn['mode'] | null
  reachable: boolean
  configured?: { model: boolean; map: boolean; location: boolean; speech: boolean }
}

export interface MapConfig {
  available: boolean
  js_key?: string
  /** AMap security proxy base served by the same origin, set as serviceHost before SDK load. */
  security_service_url?: string
  reason?: string
}

export type AsrOutcome =
  | { status: 'ok'; transcript: string }
  | { status: 'unavailable'; reason: string }
  | { status: 'missing'; reason: string }

export class RequestError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

export const AUDIO_LIMIT_BYTES = 5 * 1024 * 1024

async function parseError(response: Response): Promise<never> {
  let detail = `HTTP ${response.status}`
  try {
    const body = await response.json()
    if (typeof body?.detail === 'string') detail = body.detail
  } catch {
    // Keep the status-code message.
  }
  throw new RequestError(response.status, detail)
}

export async function fetchHealth(): Promise<HealthInfo> {
  try {
    const response = await fetch('/api/v3/health', {
      cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3500),
    })
    if (!response.ok) throw new Error()
    const body = await response.json()
    const mode = body.mode
    if (body.status !== 'ok' || (mode !== 'dev' && mode !== 'live' && mode !== 'contest')) throw new Error()
    return { mode, reachable: true, configured: body.configured }
  } catch {
    return { mode: null, reachable: false }
  }
}

export async function postTurn(request: TurnRequest, token?: string): Promise<Turn> {
  let response: Response
  try {
    response = await fetch('/api/v3/turn', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'X-Scenario-Token': token, 'X-Request-ID': crypto.randomUUID() } : {}),
      },
      body: JSON.stringify(request),
    })
  } catch {
    throw new RequestError(0, '服务未连接，请确认启动窗口中的后端进程。')
  }
  if (!response.ok) await parseError(response)
  return await response.json()
}

/** Cloud ASR per core contract. `missing` marks endpoints not deployed on this branch. */
export async function postAsr(audio: Blob): Promise<AsrOutcome> {
  let response: Response
  try {
    const body = new FormData()
    const ext = audio.type.includes('wav') ? 'wav' : audio.type.includes('mp4') ? 'm4a'
      : audio.type.includes('mpeg') ? 'mp3' : audio.type.includes('ogg') ? 'ogg' : 'webm'
    body.append('audio', audio, `input.${ext}`)
    response = await fetch('/api/v3/speech/transcribe', { method: 'POST', body })
  } catch {
    return { status: 'missing', reason: '网络不可达' }
  }
  if (response.status === 404 || response.status === 501) {
    return { status: 'missing', reason: '语音识别接口未部署' }
  }
  if (!response.ok) {
    const reason = await speechReason(response)
    return { status: 'unavailable', reason }
  }
  const data = await response.json()
  if (data?.status !== 'ok' || !data?.transcript) {
    return { status: 'unavailable', reason: '识别结果为空' }
  }
  return { status: 'ok', transcript: data.transcript }
}

async function speechReason(response: Response): Promise<string> {
  const labels: Record<string, string> = {
    not_configured: '云端语音未配置（需要 live 模式与凭证）',
    request_too_large: '录音超过 5MB 上限',
    unsupported_format: '录音格式不受支持',
    service_unavailable: '语音服务暂不可用',
    service_timeout: '语音服务超时',
    cross_origin: '跨域请求被拒绝',
  }
  try {
    const body = await response.json()
    if (body?.status === 'unavailable' && typeof body.reason === 'string') {
      return labels[body.reason] ?? body.reason
    }
  } catch {
    // Fall through to the generic label.
  }
  return labels.service_unavailable
}

/** Cloud TTS per core contract; abortSignal lets 停止播报 cancel the in-flight request. */
export async function postTts(text: string, abortSignal?: AbortSignal): Promise<Blob | null> {
  let response: Response
  try {
    response = await fetch('/api/v3/speech/synthesize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
      signal: abortSignal,
    })
  } catch {
    return null
  }
  if (!response.ok) return null
  if (!response.headers.get('content-type')?.startsWith('audio/')) return null
  return await response.blob()
}

export async function fetchMapConfig(): Promise<MapConfig> {
  try {
    const response = await fetch('/api/v3/map/config', { cache: 'no-store' })
    if (response.status === 404) return { available: false, reason: '地图配置接口未部署' }
    if (!response.ok) return { available: false, reason: `地图配置接口返回 ${response.status}` }
    const body = await response.json()
    if (body?.status !== 'available' || !body?.js_key) {
      return { available: false, reason: '服务端地图不可用（未配置 JS Key/安全码或当前模式未启用）' }
    }
    return {
      available: true,
      js_key: body.js_key,
      security_service_url: body.security_service_url ?? undefined,
    }
  } catch {
    return { available: false, reason: '地图配置接口不可达' }
  }
}

export type CockpitAccess = components['schemas']['CockpitAccess']
export type SnapshotUpdate = components['schemas']['SnapshotUpdate']
export type TurnDecision = components['schemas']['TurnDecision']

export async function openCockpit(): Promise<CockpitAccess> {
  const response = await fetch('/api/v4/cockpit/sessions', {
    method: 'POST', cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3500),
  })
  if (!response.ok) await parseError(response)
  return await response.json()
}

export async function readCockpit(sessionId: string, token: string, after?: number): Promise<SnapshotUpdate> {
  const path = `/api/v4/cockpit/sessions/${encodeURIComponent(sessionId)}/updates`
  const response = await fetch(after === undefined ? path : `${path}?after=${after}`, {
    cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3500),
    headers: { 'X-Scenario-Token': token },
  })
  if (!response.ok) await parseError(response)
  return await response.json()
}

export async function decideTurn(decision: TurnDecision, token?: string):
  Promise<components['schemas']['TurnDecisionReceipt']> {
  const response = await fetch('/api/v4/confirmations/decision', {
    method: 'POST', redirect: 'error', signal: AbortSignal.timeout(35000),
    headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Scenario-Token': token } : {}) },
    body: JSON.stringify(decision),
  })
  if (!response.ok) await parseError(response)
  return await response.json()
}

export type TaskCommand = components['schemas']['TaskCommand']

/** Scenario task decisions (pause/resume/cancel/confirm). The server version counter
 * makes stale commands 409; request_id gives end-to-end idempotency per the contract. */
export async function postTaskCommand(command: TaskCommand, token: string):
  Promise<components['schemas']['ScenarioSnapshot']> {
  const response = await fetch('/api/v4/commands', {
    method: 'POST', redirect: 'error', signal: AbortSignal.timeout(35000),
    headers: { 'Content-Type': 'application/json', 'X-Scenario-Token': token },
    body: JSON.stringify(command),
  })
  if (!response.ok) await parseError(response)
  return await response.json()
}
