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
  | { status: 'no_speech'; reason: string }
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

export async function postTurn(request: TurnRequest, token?: string, requestId?: string): Promise<Turn> {
  let response: Response
  try {
    response = await fetch('/api/v3/turn', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'X-Scenario-Token': token, 'X-Request-ID': requestId ?? crypto.randomUUID() } : {}),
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
    const noSpeech = response.headers.get('X-Speech-Reason') === 'no_speech'
    const reason = await speechReason(response)
    return noSpeech
      ? { status: 'no_speech', reason }
      : { status: 'unavailable', reason }
  }
  const data = await response.json()
  if (data?.status !== 'ok' || !data?.transcript) {
    return { status: 'unavailable', reason: '识别结果为空' }
  }
  return { status: 'ok', transcript: data.transcript }
}

async function speechReason(response: Response): Promise<string> {
  if (response.headers.get('X-Speech-Reason') === 'no_speech') {
    return '未识别到有效语音（请靠近麦克风，正常音量说 2–4 秒后重试）'
  }
  const labels: Record<string, string> = {
    not_configured: '云端语音未配置（需要 live 模式与凭证）',
    request_too_large: '录音超过 5MB 上限',
    unsupported_format: '录音格式不受支持',
    service_unavailable: '语音服务暂不可用',
    service_timeout: '语音服务超时',
    no_speech: '未识别到有效语音（请靠近麦克风，正常音量说 2–4 秒后重试）',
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

/* ---------------------------------------------------------------- F4 additions.
 All shapes come from the generated contracts; no hand-written payload types. */

type SessionId = string
type ScenarioRule = components['schemas']['ScenarioRule']
type ScenarioSnapshot = components['schemas']['ScenarioSnapshot']

async function postV4<T>(path: string, body: unknown, token: string, timeoutMs = 35000): Promise<T> {
  const response = await fetch(path, {
    method: 'POST', redirect: 'error', signal: AbortSignal.timeout(timeoutMs),
    headers: { 'Content-Type': 'application/json', 'X-Scenario-Token': token },
    body: JSON.stringify(body),
  })
  if (!response.ok) await parseError(response)
  return await response.json() as T
}

/** Deterministic NL → ScenarioRule preview. No authority until explicitly saved. */
export function previewRule(sessionId: SessionId, query: string, speaker: 'driver' | 'passenger', token: string) {
  return postV4<ScenarioRule>('/api/v4/rules/preview', { session_id: sessionId, query, speaker }, token)
}

export function saveRule(rule: ScenarioRule, token: string) {
  return postV4<ScenarioSnapshot>('/api/v4/rules', rule, token)
}

export type RuleChange = components['schemas']['RuleChange']

/** Versioned edit or delete of a registered rule (server checks task version). */
export function changeRule(command: RuleChange, token: string) {
  return postV4<ScenarioSnapshot>('/api/v4/rules/change', command, token)
}

export type TurnCancelResult = components['schemas']['TurnCancelReceipt']

/** Cooperative server-side cancel keyed by the original turn's X-Request-ID. */
export function cancelTurn(sessionId: SessionId, requestId: string, token: string) {
  return postV4<TurnCancelResult>('/api/v4/turns/cancel', { session_id: sessionId, request_id: requestId }, token)
}

export type NotificationOperation = 'read' | 'dismiss'

/** Acknowledge or dismiss a notification by its stable id (driver-authorised). */
export function markNotification(sessionId: SessionId, notificationId: string, operation: NotificationOperation, token: string) {
  return postV4<components['schemas']['Notification']>('/api/v4/notifications/read',
    { session_id: sessionId, notification_id: notificationId, operation }, token)
}

export type JourneyEditRequest = {
  session_id: SessionId
  plan_id: string
  request_id: string
  expected_cursor: number
  destination_query?: string | null
  arrive_by?: string | null
  required_stops?: string[] | null
  stops?: components['schemas']['JourneyStop'][] | null
}

/** Journey amendment intent; planning/revalidation stays server-side. */
export function changeJourney(edit: JourneyEditRequest, token: string) {
  return postV4<components['schemas']['CockpitSnapshot']>('/api/v4/journeys/change', edit, token)
}

export type Preferences = components['schemas']['Preferences']

export function getPreferences(sessionId: SessionId, speaker: 'driver' | 'passenger', token: string) {
  const path = `/api/v4/preferences?session_id=${encodeURIComponent(sessionId)}&speaker=${speaker}`
  const response = fetch(path, {
    cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3500),
    headers: { 'X-Scenario-Token': token },
  })
  return response.then(async r => {
    if (!r.ok) await parseError(r)
    return await r.json() as Preferences
  })
}

export function savePreferences(sessionId: SessionId, speaker: 'driver' | 'passenger',
                                operation: 'save' | 'clear', values: Preferences | null, token: string) {
  return postV4<Preferences>('/api/v4/preferences',
    { session_id: sessionId, speaker, operation, ...(operation === 'save' ? { values } : {}) }, token)
}

export type ProfileEnrollResult = components['schemas']['ProfileCapability']

/** Bind the simulated occupant of a fresh, empty session for local recovery. */
export function enrollProfile(sessionId: SessionId, speaker: 'driver' | 'passenger', token: string) {
  return postV4<ProfileEnrollResult>('/api/v4/profiles/enroll', { session_id: sessionId, speaker }, token)
}

/** Recovery capability is a secret: it lives only in this call body and user input. */
export function restoreProfile(recoveryKey: string) {
  const response = fetch('/api/v4/profiles/restore', {
    method: 'POST', redirect: 'error', signal: AbortSignal.timeout(35000),
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ recovery_key: recoveryKey }),
  })
  return response.then(async r => {
    if (!r.ok) await parseError(r)
    return await r.json() as CockpitAccess
  })
}

export type ProfileHistory = components['schemas']['ProfileHistory']

export function profileHistory(sessionId: SessionId, token: string) {
  const path = `/api/v4/profiles/${encodeURIComponent(sessionId)}/history`
  const response = fetch(path, {
    cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(35000),
    headers: { 'X-Scenario-Token': token },
  })
  return response.then(async r => {
    if (!r.ok) await parseError(r)
    return await r.json() as ProfileHistory
  })
}

/** Revoke the recovery capability and close the bound session (204). */
export async function revokeProfile(sessionId: SessionId, token: string): Promise<void> {
  const response = await fetch(`/api/v4/profiles/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE', redirect: 'error', signal: AbortSignal.timeout(35000),
    headers: { 'X-Scenario-Token': token },
  })
  if (!response.ok && response.status !== 204) await parseError(response)
}

/** Close the current cockpit session and authorisation (204); archives stay recoverable. */
export async function closeCockpitSession(sessionId: SessionId, token: string): Promise<void> {
  const response = await fetch(`/api/v4/cockpit/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE', redirect: 'error', signal: AbortSignal.timeout(35000),
    headers: { 'X-Scenario-Token': token },
  })
  if (!response.ok && response.status !== 204) await parseError(response)
}

export type PlannerStatus = components['schemas']['PlannerStatus']

export function fetchPlanner(sessionId: SessionId, token: string) {
  const path = `/api/v4/cockpit/sessions/${encodeURIComponent(sessionId)}/planner`
  const response = fetch(path, {
    cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3500),
    headers: { 'X-Scenario-Token': token },
  })
  return response.then(async r => {
    if (!r.ok) await parseError(r)
    return await r.json() as PlannerStatus
  })
}

/* ---------------------------------------------------------------- F4 closeout final.
 Journey planning/amendment and the dev/contest-only simulation console. All shapes
 come from the generated contracts (DSH PR #51 backend). */

export type JourneyPlanRequest = components['schemas']['JourneyPlanRequest']
export type JourneyPlanOutcome = components['schemas']['JourneyPlanOutcome']

/** Natural-language or structured journey planning; the server publishes via
 * ScenarioHub.set_journey when evidence supports it. */
export function planJourney(request: JourneyPlanRequest, token: string) {
  return postV4<JourneyPlanOutcome>('/api/v4/journeys/plan', request, token, 45000)
}

/** One-click recompute of the current plan (server-side revalidation). */
export function replanJourney(sessionId: SessionId, planId: string, expectedCursor: number, token: string) {
  return postV4<components['schemas']['CockpitSnapshot']>('/api/v4/journeys/replan',
    { session_id: sessionId, plan_id: planId, request_id: crypto.randomUUID(), expected_cursor: expectedCursor }, token)
}

/** Real journey cancellation; late publishes for the same plan_id are rejected
 * server-side (journey_cancelled) and can never revive the UI plan. */
export function cancelJourney(sessionId: SessionId, planId: string, token: string) {
  return postV4<components['schemas']['CockpitSnapshot']>('/api/v4/journeys/cancel',
    { session_id: sessionId, plan_id: planId, request_id: crypto.randomUUID() }, token)
}

export type SimulationOutcome = components['schemas']['SimulationOutcome']

/** dev/contest only: advance the simulated vehicle (live rejects with 403). */
export function simulateDrive(sessionId: SessionId, body: { distance_km?: number; duration_s?: number; park?: boolean }, token: string) {
  return postV4<SimulationOutcome>('/api/v4/simulation/drive',
    { session_id: sessionId, ...body }, token)
}

/** dev/contest only: inject or clear a simulated fault (returns manual reference). */
export function simulateFault(sessionId: SessionId, action: 'inject' | 'clear', code: string, token: string) {
  return postV4<SimulationOutcome>('/api/v4/simulation/fault',
    { session_id: sessionId, action, code }, token)
}
