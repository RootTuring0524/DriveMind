import { ref } from 'vue'
import { request, type ClientEvent, type ServerEvent, type V2 } from './api'

export function cockpitConnection(session: string, player: string, receive: (event: ServerEvent) => void,
                                  disconnect: () => void, ready: () => void, musicEnabled = true) {
  const vehicle = ref<V2['VehicleSnapshot']>()
  const status = ref<'connecting' | 'live' | 'stale'>('connecting')
  const history = ref('')
  const retired = new Set<string>()
  let socket: WebSocket | undefined
  let timer: number | undefined
  let ended = false
  let updated = -Infinity
  let historyRevision = 0

  function send(event: ClientEvent) {
    if (socket?.readyState !== WebSocket.OPEN) return false
    socket.send(JSON.stringify(event))
    return true
  }

  async function recover(previous: V2['VehicleSnapshot'], next: V2['VehicleSnapshot'], connection: WebSocket) {
    const revision = ++historyRevision
    if (previous.stream_id !== next.stream_id) {
      history.value = '服务已切换到新的状态流。'
      return
    }
    if (next.version <= previous.version) return
    const stillCurrent = () => socket === connection && !ended && historyRevision === revision
    try {
      const params = new URLSearchParams({
        stream_id: previous.stream_id, after_version: String(previous.version), limit: '30',
      })
      const page = await request<V2['VehicleHistory']>(`/vehicle/history?${params}`)
      if (!stillCurrent()) return
      history.value = page.operations.length
        ? `重连后已读取 ${page.operations.length} 条最近提交记录${page.next_after ? '（部分）' : ''}。` : ''
    } catch {
      if (stillCurrent()) history.value = '历史记录暂不可用，已采用当前服务端快照。'
    }
  }

  function start() {
    if (ended) return
    const url = new URL('/ws/v2/events', window.location.href)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    url.searchParams.set('session_id', session)
    const connection = new WebSocket(url)
    socket = connection
    let synchronized = false
    let requested = false
    const beforeReconnect = vehicle.value
    const subscribe = (state: V2['VehicleSnapshot']) => {
      requested = send({ type: 'vehicle_subscribe', after: { stream_id: state.stream_id, version: state.version } })
    }
    connection.onopen = () => {
      if (socket !== connection) return
      if (musicEnabled) send({ type: 'music_subscribe', session_id: session, player_id: player })
      if (beforeReconnect) subscribe(beforeReconnect)
    }
    connection.onmessage = ({ data }) => {
      if (socket !== connection || ended) return
      let event: ServerEvent
      try { event = JSON.parse(data) as ServerEvent } catch { return }
      if (event?.type !== 'vehicle_state') {
        receive(event)
        return
      }
      const previous = vehicle.value
      const current = event.state
      const timestamp = Date.parse(current?.timestamp)
      if (!current || typeof current.stream_id !== 'string' || !Number.isInteger(current.version)
          || current.version < 0 || !Number.isFinite(timestamp) || retired.has(current.stream_id)) return
      if (previous?.stream_id === current.stream_id && (current.version < previous.version || timestamp < updated)) return
      if (previous && previous.stream_id !== current.stream_id) {
        if ((event.reason !== 'reconnect' && (synchronized || event.reason !== 'initial')) || timestamp < updated) return
        retired.add(previous.stream_id)
        void recover(previous, current, connection)
      }
      updated = Math.max(updated, timestamp)
      vehicle.value = current
      if (!requested) {
        subscribe(current)
        return
      }
      // The server serially processes music_subscribe before replying to vehicle_subscribe.
      if (!synchronized && event.reason === 'reconnect') {
        synchronized = true
        status.value = 'live'
        if (beforeReconnect?.stream_id === current.stream_id) void recover(beforeReconnect, current, connection)
        ready()
      }
    }
    connection.onclose = () => {
      if (socket !== connection || ended) return
      socket = undefined
      historyRevision += 1
      status.value = 'stale'
      disconnect()
      timer = window.setTimeout(start, 1500)
    }
  }

  function stop() {
    ended = true
    window.clearTimeout(timer)
    socket?.close()
    disconnect()
  }

  return { vehicle, status, history, send, start, stop }
}
