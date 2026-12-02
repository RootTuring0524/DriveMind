import { ref } from 'vue'
import { request, type ClientEvent, type ServerEvent, type V2 } from './api'

export function cockpitConnection(session: string, player: string, receive: (event: ServerEvent) => void,
                                  disconnect: () => void) {
  const vehicle = ref<V2['VehicleSnapshot']>()
  const status = ref<'connecting' | 'live' | 'stale'>('connecting')
  const history = ref('')
  let socket: WebSocket | undefined
  let timer: number | undefined
  let ended = false
  let established = false

  function send(event: ClientEvent) {
    if (socket?.readyState !== WebSocket.OPEN) return false
    socket.send(JSON.stringify(event))
    return true
  }

  async function recover(previous: V2['VehicleSnapshot'], next: V2['VehicleSnapshot'], connection: WebSocket) {
    if (previous.stream_id !== next.stream_id) {
      history.value = '服务已切换到新的状态流。'
      return
    }
    if (next.version <= previous.version) return
    try {
      const params = new URLSearchParams({
        stream_id: previous.stream_id, after_version: String(previous.version), limit: '30',
      })
      const page = await request<V2['VehicleHistory']>(`/vehicle/history?${params}`)
      if (socket !== connection) return
      history.value = page.operations.length
        ? `重连后已读取 ${page.operations.length} 条最近提交记录${page.next_after ? '（部分）' : ''}。` : ''
    } catch {
      if (socket === connection) history.value = '历史记录暂不可用，已采用当前服务端快照。'
    }
  }

  function start() {
    if (ended) return
    const url = new URL('/ws/v2/events', window.location.href)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    url.searchParams.set('session_id', session)
    const connection = new WebSocket(url)
    socket = connection
    established = false
    connection.onopen = () => {
      if (socket !== connection) return
      send({ type: 'music_subscribe', session_id: session, player_id: player })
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
      if (!current || !Number.isInteger(current.version)) return
      if (previous?.stream_id === current.stream_id && current.version < previous.version) return
      if (established && previous?.stream_id !== current.stream_id) return
      if (!established && previous) void recover(previous, current, connection)
      established = true
      vehicle.value = current
      status.value = 'live'
    }
    connection.onclose = () => {
      if (socket !== connection || ended) return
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
