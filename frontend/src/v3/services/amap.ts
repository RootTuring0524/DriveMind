/** AMap JSAPI loader per core contract: before loading the SDK with js_key, the
 * same-origin security proxy is registered as serviceHost. Renders only gcj02 entries;
 * wgs84 items stay in cards and never land on the map (no silent coordinate offset). */

declare global {
  interface Window {
    _AMapSecurityConfig?: { serviceHost?: string; securityJsCode?: string }
    AMap?: Record<string, unknown>
  }
}

const SCRIPT_URL = 'https://webapi.amap.com/maps?v=2.0'
const LOAD_TIMEOUT_MS = 12000

export interface AMapPolyline {
  on?(type: string, handler: () => void): void
  setOptions?(options: Record<string, unknown>): void
}

export interface AMapNamespace {
  Map: new (container: HTMLElement, options?: Record<string, unknown>) => AMapInstance
  Marker: new (options?: Record<string, unknown>) => unknown
  Polyline: new (options?: Record<string, unknown>) => AMapPolyline
}

export interface AMapInstance {
  add(overlays: unknown | unknown[]): void
  remove(overlays: unknown | unknown[]): void
  destroy(): void
  setFitView?(overlays?: unknown[]): void
  panTo?(position: [number, number]): void
}

let loader: Promise<AMapNamespace> | null = null

export function resetAmapLoader(): void {
  loader = null
}

export function loadAmap(jsKey: string, securityServiceUrl?: string): Promise<AMapNamespace> {
  if (loader) return loader
  loader = new Promise((resolve, reject) => {
    if (window.AMap) {
      resolve(window.AMap as unknown as AMapNamespace)
      return
    }
    if (securityServiceUrl) {
      window._AMapSecurityConfig = { serviceHost: new URL(securityServiceUrl, window.location.origin).href }
    }
    const script = document.createElement('script')
    script.src = `${SCRIPT_URL}&key=${encodeURIComponent(jsKey)}`
    script.async = true
    const deadline = Date.now() + LOAD_TIMEOUT_MS
    const stopPolling = () => window.clearInterval(poll)
    const poll = window.setInterval(() => {
      if (window.AMap) {
        stopPolling()
        resolve(window.AMap as unknown as AMapNamespace)
      } else if (Date.now() > deadline) {
        stopPolling()
        script.remove()
        loader = null
        reject(new Error('amap-load-timeout'))
      }
    }, 200)
    // The load event resolves immediately; the poll is only a fallback for cached
    // globals, so overlays never race a 200ms tick.
    script.onload = () => {
      if (window.AMap) {
        stopPolling()
        resolve(window.AMap as unknown as AMapNamespace)
      }
    }
    script.onerror = () => {
      stopPolling()
      script.remove()
      loader = null
      reject(new Error('amap-load-failed'))
    }
    document.head.append(script)
  })
  return loader
}
