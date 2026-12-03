import type { Result, V2 } from './api'
import { hostDetails } from './host'

type Position = [number, number]
type Overlay = object
type MapEvent = 'complete' | 'error'
type AmapMap = {
  add(overlays: Overlay[]): void
  remove(overlays: Overlay[]): void
  setFitView(overlays: Overlay[], immediately: boolean, padding: number[], maxZoom: number): void
  on(event: MapEvent, listener: () => void): void
  off(event: MapEvent, listener: () => void): void
  destroy(): void
}
type AmapApi = {
  Map: new (host: HTMLElement, options: { viewMode: '2D'; zoom: number }) => AmapMap
  Marker: new (options: { position: Position; title: string }) => Overlay
  Polyline: new (options: { path: Position[]; strokeColor: string; strokeWeight: number }) => Overlay
}
type Browser = Window & { AMap?: AmapApi; _AMapSecurityConfig?: { serviceHost: string } }

export type MapMarker = {
  location: V2['Coordinates']
  label: string
  source: V2['Provenance-Output']['source']
}
export type MapMode = 'dev' | 'contest' | 'live'
export type MapConfig = { key: string; hosts: string[]; serviceHost: string }

export function mapMode(): MapMode {
  const mode = hostDetails()?.mode ?? import.meta.env.VITE_DRIVEMIND_MODE
  return !mode || mode === 'dev' ? 'dev' : mode === 'contest' ? 'contest' : 'live'
}

export function isDisplayableTravel(result: Result) {
  if (mapMode() !== 'live') return true
  if (result.kind === 'route' || result.kind === 'place') return result.provenance.source === 'live'
  if (result.kind === 'route_options') return result.routes.every(route => route.provenance.source === 'live')
  if (result.kind === 'place_resolution') {
    return result.provenance.source === 'live' && result.candidates.every(place => place.provenance.source === 'live')
  }
  if (result.kind === 'list') return result.items.every(item => item.kind !== 'place' || item.provenance.source === 'live')
  return true
}

export function mapData(mode: MapMode, route: V2['Route-Output'] | undefined, points: MapMarker[]) {
  const source = mode === 'live' ? 'live' : 'fixture'
  const vehicleRoute = route?.provenance.source === source ? route : undefined
  const markers = points.filter(point => point.source === source && coordinate(point.location) !== null)
  const geometry = vehicleRoute?.geometry?.map(coordinate) ?? []
  // A missing waypoint would change the path. Reject the entire geometry in that case.
  const path = geometry.length > 1 && geometry.every(point => point !== null) ? geometry as Position[] : []
  return { route: vehicleRoute, markers, path }
}

function coordinate(point: V2['Coordinates']): Position | null {
  if (!point || point.crs !== 'GCJ-02' || !Number.isFinite(point.longitude) || !Number.isFinite(point.latitude)
      || Math.abs(point.longitude) > 180 || Math.abs(point.latitude) > 90) return null
  return [point.longitude, point.latitude]
}

export function checkMapConfig(config: MapConfig, location: Location) {
  if (!config.key.trim() || !config.serviceHost.trim() || !config.hosts.length) return '未配置高德地图。'
  if (!config.hosts.includes(location.hostname.toLowerCase())) return '当前域名未获高德地图授权。'
  let service: URL
  try { service = new URL(config.serviceHost, location.origin) } catch { return '高德安全代理地址无效。' }
  if (service.origin !== location.origin || service.username || service.password || service.search || service.hash
      || !/^\/[\w/-]*_AMapService\/?$/.test(service.pathname)) return '需要同源高德安全代理。'
  if (location.protocol !== 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)) {
    return '高德地图需要 HTTPS。'
  }
  return service.href.replace(/\/$/, '')
}

let loaded: { key: string; host: string; pending: Promise<AmapApi> } | undefined
function load(config: MapConfig, host: string): Promise<AmapApi> {
  if (loaded) {
    if (loaded.key !== config.key || loaded.host !== host) return Promise.reject(new Error('高德地图配置已变化，请刷新。'))
    return loaded.pending
  }
  const browser = window as Browser
  browser._AMapSecurityConfig = { serviceHost: host }
  const script = document.createElement('script')
  const url = new URL('https://webapi.amap.com/maps')
  url.searchParams.set('v', '2.0')
  url.searchParams.set('key', config.key)
  script.src = url.href
  script.async = true
  const pending = new Promise<AmapApi>((resolve, reject) => {
    function finish(ok: boolean) {
      window.clearTimeout(timer)
      script.onload = script.onerror = null
      if (ok && browser.AMap?.Map && browser.AMap.Marker && browser.AMap.Polyline) resolve(browser.AMap)
      else {
        script.remove()
        loaded = undefined
        reject(new Error('高德地图加载失败。'))
      }
    }
    const timer = window.setTimeout(() => finish(false), 8000)
    script.onload = () => finish(true)
    script.onerror = () => finish(false)
    document.head.append(script)
  })
  loaded = { key: config.key, host, pending }
  return pending
}

export async function openAmap(host: HTMLElement, config: MapConfig, signal: AbortSignal) {
  const service = checkMapConfig(config, window.location)
  if (!service.startsWith(window.location.origin + '/')) throw new Error(service)
  const sdk = await load(config, service)
  signal.throwIfAborted()
  const map = new sdk.Map(host, { viewMode: '2D', zoom: 12 })
  let overlays: Overlay[] = []
  try {
    await new Promise<void>((resolve, reject) => {
      function finish(error?: Error) {
        window.clearTimeout(timer)
        map.off('complete', ready)
        map.off('error', failed)
        signal.removeEventListener('abort', aborted)
        if (error) reject(error)
        else resolve()
      }
      const ready = () => finish()
      const failed = () => finish(new Error('高德底图不可用。'))
      const aborted = () => finish(new Error('地图已卸载。'))
      const timer = window.setTimeout(failed, 8000)
      map.on('complete', ready)
      map.on('error', failed)
      signal.addEventListener('abort', aborted, { once: true })
    })
  } catch (cause) {
    map.destroy()
    throw cause
  }
  if (signal.aborted) {
    map.destroy()
    signal.throwIfAborted()
  }
  signal.addEventListener('abort', () => map.destroy(), { once: true })
  return (data: ReturnType<typeof mapData>) => {
    map.remove(overlays)
    const points = [...data.markers]
    if (data.route) points.push(
      { location: data.route.origin, label: '起点', source: 'live' },
      { location: data.route.destination, label: '终点', source: 'live' },
    )
    overlays = points.flatMap(({ location, label }) => {
      const position = coordinate(location)
      return position ? [new sdk.Marker({ position, title: label })] : []
    })
    if (data.path.length) overlays.push(new sdk.Polyline({ path: data.path, strokeColor: '#007c66', strokeWeight: 6 }))
    if (overlays.length) {
      map.add(overlays)
      map.setFitView(overlays, false, [56, 56, 56, 56], 17)
    }
  }
}
