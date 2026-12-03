import { readFile } from 'node:fs/promises'
import { expect, test, type WebSocketRoute } from '@playwright/test'
import type { ClientEvent, V2 } from '../../src/v2/api'

test('vehicle stream resets in-place, drops retired and superseded events, and resyncs after disconnect', async ({ page }) => {
  const base = await (await page.request.get('/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  const first = { ...base, version: 3, driver_temperature_c: 25 }
  const reset = { ...first, stream_id: crypto.randomUUID(), version: 0, driver_temperature_c: 18 }
  const reconnected = { ...reset, version: 2, driver_temperature_c: 20 }
  const sockets: WebSocketRoute[] = []
  const outgoing: ClientEvent[][] = []
  function vehicle(socket: WebSocketRoute, state: V2['VehicleSnapshot'], reason: V2['VehicleEvent']['reason']) {
    const timestamp = new Date().toISOString()
    socket.send(JSON.stringify({ type: 'vehicle_state', reason, timestamp, state: { ...state, timestamp } }))
  }
  await page.routeWebSocket('**/ws/v2/events?*', socket => {
    const frames: ClientEvent[] = []
    outgoing.push(frames)
    const initial = sockets.length ? reconnected : first
    sockets.push(socket)
    socket.onMessage(raw => {
      const message = JSON.parse(String(raw)) as ClientEvent
      frames.push(message)
      if (message.type === 'vehicle_subscribe') vehicle(socket, initial, 'reconnect')
    })
    vehicle(socket, initial, 'initial')
  })
  await page.goto('/v2')
  await expect(page.getByText('车况实时同步')).toBeVisible()
  await expect(page.getByTestId('s2-driver')).toHaveText('25°')
  expect(outgoing[0].map(event => event.type)).toEqual(['music_subscribe', 'vehicle_subscribe'])

  vehicle(sockets[0], { ...reset, version: 1, driver_temperature_c: 28 }, 'update')
  // A subsequent valid update proves these earlier frames were processed.
  vehicle(sockets[0], { ...first, version: 4, driver_temperature_c: 24 }, 'update')
  await expect(page.getByTestId('s2-driver')).toHaveText('24°')
  vehicle(sockets[0], reset, 'reconnect')
  await expect(page.getByTestId('s2-driver')).toHaveText('18°')
  await expect(page.getByText('服务已切换到新的状态流。')).toBeVisible()
  vehicle(sockets[0], { ...first, version: 42, driver_temperature_c: 29 }, 'reconnect')
  vehicle(sockets[0], { ...reset, version: 1, driver_temperature_c: 19 }, 'update')
  await expect(page.getByTestId('s2-driver')).toHaveText('19°')
  await sockets[0].close({ code: 1012 })
  await expect(page.getByText('连接断开 · 状态可能过期')).toBeVisible()
  await expect(page.getByText('车况实时同步')).toBeVisible()
  await expect(page.getByTestId('s2-driver')).toHaveText('20°')
  expect(outgoing[1]).toMatchObject([
    { type: 'music_subscribe' },
    { type: 'vehicle_subscribe', after: { stream_id: reset.stream_id, version: 1 } },
  ])
  vehicle(sockets[1], first, 'reconnect')
  vehicle(sockets[1], { ...reset, version: 3, driver_temperature_c: 21 }, 'update')
  await expect(page.getByTestId('s2-driver')).toHaveText('21°')
})

test('AMap uses official script and security config, renders verified geometry, and releases its map', async ({ page }) => {
  await page.route('https://webapi.amap.com/maps?**', async route => {
    const url = new URL(route.request().url())
    expect(url.searchParams.get('key')).toBe('js-key-fixture')
    expect(url.searchParams.get('v')).toBe('2.0')
    await route.fulfill({ contentType: 'application/javascript', body: `
      const state = window.mapFixture = { host: window._AMapSecurityConfig.serviceHost };
      window.AMap = {
        Map: class {
          add(overlays) { state.overlays = overlays }
          remove() {}
          setFitView(overlays) { state.fitted = overlays.length }
          on(name, callback) { if (name === 'complete') setTimeout(callback, 0) }
          off() {}
          destroy() { state.destroyed = true }
        },
        Marker: class { constructor(options) { this.position = options.position; this.title = options.title } },
        Polyline: class { constructor(options) { this.path = options.path } },
      }
    ` })
  })
  await page.goto('/v2')
  const data = await page.evaluate(async () => {
    const path = '/src/v2/amap.ts'
    const { checkMapConfig, mapData, openAmap } = await import(path) as typeof import('../../src/v2/amap')
    const config = { key: 'js-key-fixture', hosts: [location.hostname], serviceHost: '/_AMapService' }
    const host = document.createElement('div')
    document.body.append(host)
    const controller = new AbortController()
    const start = { longitude: 116.3, latitude: 39.9, crs: 'GCJ-02' } as const
    const end = { longitude: 116.4, latitude: 39.95, crs: 'GCJ-02' } as const
    const route = { origin: start, destination: end, geometry: [start, end], provenance: { source: 'live' } } as V2['Route-Output']
    const render = await openAmap(host, config, controller.signal)
    const point = { label: '真实 POI 替身', location: end, source: 'live' } as const
    render(mapData('live', route, [point, { ...point, source: 'fixture' }]))
    controller.abort()
    return {
      vendor: Reflect.get(window, 'mapFixture'),
      missing: checkMapConfig({ ...config, key: '' }, location),
      restricted: checkMapConfig({ ...config, hosts: ['other.example'] }, location),
      unsafe: checkMapConfig({ ...config, serviceHost: 'https://other.example/_AMapService' }, location),
      invalidGeometry: mapData('live', { ...route, geometry: [start, { ...end, latitude: 100 }] }, []).path,
      fixture: mapData('live', { ...route, provenance: { ...route.provenance, source: 'fixture' } }, []).path,
    }
  })
  expect(data.vendor).toEqual({
    host: new URL('/_AMapService', page.url()).href,
    fitted: 4,
    overlays: [
      { title: '真实 POI 替身', position: [116.4, 39.95] },
      { title: '起点', position: [116.3, 39.9] },
      { title: '终点', position: [116.4, 39.95] },
      { path: [[116.3, 39.9], [116.4, 39.95]] },
    ],
    destroyed: true,
  })
  expect(data).toMatchObject({
    missing: '未配置高德地图。', restricted: '当前域名未获高德地图授权。', unsafe: '需要同源高德安全代理。',
    invalidGeometry: [], fixture: [],
  })
})

test('AMap SDK load failure remains visible to the live adapter', async ({ page }) => {
  await page.route('https://webapi.amap.com/maps?**', route => route.abort())
  await page.goto('/v2')
  const message = await page.evaluate(async () => {
    const path = '/src/v2/amap.ts'
    const { openAmap } = await import(path) as typeof import('../../src/v2/amap')
    try {
      await openAmap(document.createElement('div'), {
        key: 'fixture', hosts: [location.hostname], serviceHost: '/_AMapService',
      }, new AbortController().signal)
    } catch (error) { return (error as Error).message }
  })
  expect(message).toBe('高德地图加载失败。')
})

test('cloud speech plays real synthetic MP3, reports native events, and never falls back after failure or interruption', async ({ page }) => {
  const audio = await readFile(new URL('../fixtures/cloud-tts-tone.mp3', import.meta.url))
  const session = crypto.randomUUID()
  const success = crypto.randomUUID()
  const failure = crypto.randomUUID()
  const interrupted = crypto.randomUUID()
  let requestArrived: () => void = () => {}
  let releaseRequest: () => void = () => {}
  const loading = new Promise<void>(resolve => { requestArrived = resolve })
  const release = new Promise<void>(resolve => { releaseRequest = resolve })
  await page.route('**/api/v2/speech/playback/*/audio?*', async route => {
    const url = new URL(route.request().url())
    expect(url.searchParams.get('session_id')).toBe(session)
    expect(route.request().method()).toBe('GET')
    if (url.pathname.includes(failure)) {
      await route.fulfill({ status: 404 })
    } else {
      if (url.pathname.includes(interrupted)) {
        requestArrived()
        await release
      }
      await route.fulfill({ contentType: 'audio/mpeg', body: audio })
    }
  })
  const controls: unknown[] = []
  await page.route('**/api/v2/speech/playback/control', route => {
    controls.push(route.request().postDataJSON())
    return route.fulfill({ status: 204 })
  })
  await page.goto('/v2')
  await page.evaluate(async ({ session, success, failure, interrupted }) => {
    const path = '/src/services/speech.ts'
    const { voiceSession } = await import(path) as typeof import('../../src/services/speech')
    const receipts: ClientEvent[] = []
    Reflect.set(window, 'reviewReceipts', receipts)
    window.speechSynthesis.speak = () => { throw new Error('must not use local TTS') }
    const voice = voiceSession(session, event => { receipts.push(event); return true }, () => {}, undefined, 'cloud')
    for (const [label, id] of [['cloud-success', success], ['cloud-failure', failure], ['cloud-interrupted', interrupted]]) {
      const button = document.createElement('button')
      button.textContent = label
      button.onclick = () => voice.speak({ playback_id: id, spoken_text: '测试' })
      document.body.prepend(button)
    }
    const stop = document.createElement('button')
    stop.textContent = 'cloud-stop'
    stop.onclick = () => voice.stopSpeaking('interrupt')
    document.body.prepend(stop)
  }, { session, success, failure, interrupted })
  const receipts = () => page.evaluate(() => Reflect.get(window, 'reviewReceipts') as V2['PlaybackReceipt-Input'][])
  await page.getByRole('button', { name: 'cloud-success' }).click()
  await expect.poll(receipts).toMatchObject([
    { playback_id: success, status: 'started', sequence: 0 },
    { playback_id: success, status: 'completed', sequence: 1 },
  ])
  await page.getByRole('button', { name: 'cloud-failure' }).click()
  await expect.poll(receipts).toContainEqual(expect.objectContaining({ playback_id: failure, sequence: 0, status: 'error' }))
  await page.getByRole('button', { name: 'cloud-interrupted' }).click()
  await loading
  await page.getByRole('button', { name: 'cloud-stop' }).click()
  releaseRequest()
  await expect.poll(() => controls).toEqual([{ session_id: session, playback_id: interrupted, action: 'interrupt' }])
  expect((await receipts()).filter(receipt => receipt.playback_id === interrupted)).toMatchObject([
    { playback_id: interrupted, sequence: 0, status: 'interrupted' },
  ])
})
