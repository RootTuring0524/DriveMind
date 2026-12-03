import { expect, test, type Page } from '@playwright/test'
import type { V2 } from '../../src/v2/api'

async function send(page: Page, text: string) {
  await page.getByLabel('给座舱发送指令').fill(text)
  await page.getByRole('button', { name: '发送', exact: true }).click()
}

test('v2 real HTTP/runtime/WS: two tabs, relative audio-independent path and both layouts', async ({ browser }, info) => {
  const first = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  const second = await browser.newPage({ viewport: { width: 1280, height: 720 } })
  await Promise.all([first.goto('/v2'), second.goto('/v2')])
  for (const page of [first, second]) {
    await expect(page.getByText('车况实时同步')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width)
  }
  const initial = await (await first.request.get('/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  await send(first, '将主驾驶空调调到25度')
  await expect(second.getByTestId('s2-driver')).toHaveText('25°')
  await send(first, '再低两度')
  await expect(second.getByTestId('s2-driver')).toHaveText('23°')
  const updated = await (await first.request.get('/api/v2/vehicle/state')).json() as V2['VehicleSnapshot']
  expect(updated.version).toBe(initial.version + 2)
  await send(second, '再低两度')
  await expect(second.getByText('需要澄清', { exact: true })).toBeVisible()
  expect(await (await first.request.get('/api/v2/vehicle/state')).json()).toEqual(updated)
  await first.screenshot({ path: info.outputPath('cockpit-1440.png') })
  await second.screenshot({ path: info.outputPath('cockpit-1280.png') })
  await first.close()
  await second.close()
})

async function fixtureCatalogue(page: Page) {
  // A deterministic catalogue response is injected only into chat. Player control, asset and WS are real.
  await page.route('**/api/v2/chat', async route => {
    const chat = route.request().postDataJSON() as V2['ChatRequest-Input']
    const response = {
      ...chat, status: 'success', reply: '合成目录测试数据。', speech: null, error: null,
      execution: { plan: { steps: [{ call: { name: 'find_songs' } }] }, outcomes: [{
        call_id: 'fixture-call', status: 'succeeded', result: {
          kind: 'list', provenance: { source: 'fixture', provider: 'synthetic_music', observed_at: '2026-12-02T02:00:10Z' },
          items: [{ kind: 'song', entity_id: 'song_demo', name: '示例歌曲', artist: '示例艺人', playback_allowed: true }],
        },
      }] },
    }
    await route.fulfill({ json: response })
  })
}

test('v2 audio: search result fixture, real control endpoint, asset, player and server receipt', async ({ page }) => {
  await fixtureCatalogue(page)
  await page.goto('/v2')
  await expect(page.getByText('车况实时同步')).toBeVisible()
  await page.getByRole('button', { name: '搜索音乐' }).click()
  await expect(page.getByRole('region', { name: '执行结果' }).getByText('已完成', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '选曲' }).click()
  await expect(page.getByTestId('music-observed')).toHaveText('音频已加载')
  await page.getByRole('button', { name: '播放', exact: true }).click()
  await expect(page.getByTestId('music-observed')).toHaveText('正在播放')
  await page.getByRole('button', { name: '暂停', exact: true }).click()
  await expect(page.getByTestId('music-observed')).toHaveText('已暂停')
})

test('v2 mocked microphone denial permits text fallback', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('denied in fixture', 'NotAllowedError') }
  })
  await page.goto('/v2')
  await page.getByRole('button', { name: '录音', exact: true }).click()
  await expect(page.getByText('麦克风权限被拒绝，仍可使用文字。')).toBeVisible()
  await send(page, '查询当前车辆状态')
  await expect(page.getByText('已完成', { exact: true })).toBeVisible()
})

test('v2 music rebinds to real B after disconnect and treats the prior playing receipt as history', async ({ page }) => {
  await fixtureCatalogue(page)
  await page.addInitScript(() => {
    const sockets: WebSocket[] = []
    Reflect.set(window, 'musicSockets', sockets)
    const NativeSocket = window.WebSocket
    window.WebSocket = class extends NativeSocket {
      constructor(url: string | URL, protocols?: string | string[]) {
        super(url, protocols)
        if (!String(url).includes('/ws/v2/events')) return
        sockets.push(this)
        this.addEventListener('message', ({ data }) => {
          const event = JSON.parse(String(data))
          if (event.type === 'media_playback' && event.status === 'playing') Reflect.set(window, 'oldPlaying', data)
        })
      }
    }
  })
  await page.goto('/v2')
  await expect(page.getByText('车况实时同步')).toBeVisible()
  await page.getByRole('button', { name: '搜索音乐' }).click()
  const select = page.getByRole('button', { name: '选曲' })
  const observed = page.getByTestId('music-observed')
  await select.click()
  await expect(observed).toHaveText('音频已加载')
  await page.getByRole('button', { name: '播放', exact: true }).click()
  await expect(observed).toHaveText('正在播放')
  const oldPlaying = await page.evaluate(() => Reflect.get(window, 'oldPlaying') as string)
  expect(oldPlaying).toBeTruthy()

  await page.evaluate(() => (Reflect.get(window, 'musicSockets') as WebSocket[])[0].close(1000, 'test reconnect'))
  await expect(page.getByText('连接断开 · 状态可能过期')).toBeVisible()
  await expect(observed).toHaveText('历史曲目 · 请重新选择以播放')
  await expect(page.getByText('车况实时同步')).toBeVisible()
  expect(await page.evaluate(() => Reflect.get(window, 'musicSockets').length)).toBe(2)
  const replay = () => page.evaluate(data => {
    (Reflect.get(window, 'musicSockets') as WebSocket[])[1].dispatchEvent(new MessageEvent('message', { data }))
  }, oldPlaying)
  await replay()
  await expect(page.getByRole('button', { name: '播放', exact: true })).toBeDisabled()
  await select.click()
  await expect(observed).toHaveText('音频已加载')
  // A late receipt injected after the replacement track is loaded must still be rejected.
  await replay()
  await expect(observed).toHaveText('音频已加载')
  await page.getByRole('button', { name: '播放', exact: true }).click()
  await expect(observed).toHaveText('正在播放')
  await page.getByRole('button', { name: '暂停', exact: true }).click()
  await expect(observed).toHaveText('已暂停')
})
