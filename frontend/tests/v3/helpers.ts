/** Shared test fixtures. These stand-ins exist ONLY to exercise UI rendering and
 * client degradation paths for endpoints owned by Codex/DSH that are not implemented
 * on this branch yet. They are never presented as product or real-service evidence. */
import type { Page, Route } from '@playwright/test'
import type { components } from '../../src/v3/contracts'

type TurnResult = components['schemas']['TurnResult']
export type ToolResult = components['schemas']['ToolResult']

/** Shapes recorded by test hooks: stand-in AMap script and getUserMedia tracker. */
declare global {
  interface Window {
    __amap?: {
      maps: number
      polylines: { path?: unknown[]; strokeColor?: string; on?: (type: string, handler: () => void) => void }[]
      markers: { title?: string; position?: [number, number] }[]
      fitViews: number
      polylineClicks?: { type: string; handler: () => void; refId?: string }[]
    }
    __micTracks?: MediaStreamTrack[]
  }
}

export function makeTurn(overrides: Partial<TurnResult> = {}): TurnResult {
  const turnId = crypto.randomUUID()
  return {
    turn_id: turnId,
    session_id: crypto.randomUUID(),
    mode: 'dev',
    path: 'slow',
    status: 'success',
    reply: '好的。',
    speech: '好的。',
    vehicle: { revision: 1, temperature_c: 22, volume: 30, climate: 'comfort', playing: false },
    outcomes: [],
    actual_calls: [],
    operations: [],
    usage: { llm_calls: 1, input_tokens: 120, output_tokens: 18, model_attempts: 1 },
    latency_ms: 42,
    ...overrides,
  }
}

/** Serves a stand-in turn result; the provider is re-evaluated per request so tests
 * can switch responses mid-test. Captured request payloads go into `capture`. */
export function routeTurn(page: Page, provider: () => TurnResult, capture: unknown[] = []): void {
  void page.route('**/api/v3/turn', async (route: Route) => {
    capture.push(route.request().postDataJSON())
    await route.fulfill({ json: provider() })
  })
}

export function routeAmapStub(page: Page): void {
  void page.route('**/api/v3/map/config', route =>
    route.fulfill({ json: { status: 'available', provider: 'amap', js_key: 'stand-in-js-key', security_service_url: '/_AMapService' } }))
  void page.route('**/_AMapService/**', route => route.fulfill({ json: { status: '1' } }))
  void page.route('**/webapi.amap.com/maps**', route => route.fulfill({
    contentType: 'application/javascript',
    body: `
      window.__amap = { maps: 0, polylines: [], markers: [], fitViews: 0, polylineClicks: [] };
      class StubMap {
        constructor(container, options) { window.__amap.maps += 1; this.container = container; }
        add(overlays) { for (const overlay of [].concat(overlays)) {
          if (overlay.__polyline) window.__amap.polylines.push(overlay);
          else window.__amap.markers.push(overlay); } }
        remove(overlays) { for (const overlay of [].concat(overlays || [])) {
          if (overlay.__polyline) window.__amap.polylines = window.__amap.polylines.filter(item => item !== overlay);
          else window.__amap.markers = window.__amap.markers.filter(item => item !== overlay); } }
        destroy() {}
        setFitView() { window.__amap.fitViews += 1; }
        panTo() {}
      }
      class StubPolyline { constructor(options) { Object.assign(this, options); this.__polyline = true; }
        on(type, handler) { window.__amap.polylineClicks.push({ type, handler, refId: this.__refId }); } }
      class StubMarker {
        constructor(options) { Object.assign(this, options); }
        on(type, handler) { (window.__amap.clicks ||= []).push(type); }
      }
      window.AMap = { Map: StubMap, Polyline: StubPolyline, Marker: StubMarker };
    `,
  }))
}

export function routeCard(cards: Record<string, ToolResult>): { view: TurnResult['view'] } {
  return { view: { view_id: crypto.randomUUID(), revision: 7, cards } }
}
