import type { components } from '../types/generated/contracts'

type VehicleEvent = components['schemas']['WebSocketEvent']

export function connectVehicleEvents(
  onSnapshot: (event: VehicleEvent) => void,
  onConnection: (connected: boolean) => void,
): () => void {
  let socket: WebSocket
  let retry: number | undefined
  let stopped = false

  function connect() {
    const url = new URL('/ws/events', window.location.href)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    socket = new WebSocket(url)
    socket.onmessage = ({ data }) => {
      try {
        const event: VehicleEvent = JSON.parse(data)
        if (event.type === 'vehicle_state' && Number.isInteger(event.state?.version)) {
          onSnapshot(event)
          onConnection(true)
        }
      } catch {
        socket.close()
      }
    }
    socket.onclose = () => {
      onConnection(false)
      if (!stopped) retry = window.setTimeout(connect, 1500)
    }
  }

  connect()
  return () => {
    stopped = true
    window.clearTimeout(retry)
    socket.close()
  }
}
