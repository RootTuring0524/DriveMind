import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import type { components } from '../../src/types/generated/contracts'

type Schema = components['schemas']

async function fixture<T>(name: string): Promise<T> {
  const url = new URL(`../../../contracts/fixtures/${name}.json`, import.meta.url)
  return JSON.parse(await readFile(url, 'utf8')) as T
}

test('fixture only: partial outcomes, audit details and unknown tokens', async ({ page }) => {
  const response = await fixture<Schema['AgentResponse']>('agent_response_partial')
  const trace = await fixture<Schema['TraceEvent']>('trace_event')
  await page.route('**/api/v1/chat', route => route.fulfill({ json: response }))
  await page.route('**/api/v1/traces?*', route => route.fulfill({
    json: [{ ...trace, stage: 'model', tool_name: null, step_index: null, call_id: null, decision: null }, trace],
  }))
  await page.goto('/')
  await page.getByLabel('文字指令').fill('测试部分成功')
  await page.getByRole('button', { name: '发送指令' }).click()
  await expect(page.getByTestId('request-status')).toHaveText('部分成功')
  const steps = page.getByTestId('execution-step')
  await expect(steps).toHaveCount(3)
  await expect(steps.nth(0)).toContainText('结果版本 1')
  await expect(steps.nth(1)).toContainText('invalid_arguments')
  await expect(steps.nth(2)).toContainText('prior_step_failed')
  await expect(page.getByText('输入 token 未知 · 输出 token 未知')).toBeVisible()
})

test('fixture only: WebSocket beats initial GET and new connection accepts a lower version', async ({ page }) => {
  const event = await fixture<Schema['WebSocketEvent']>('websocket_event')
  let releaseGet!: () => void
  const afterFirstSnapshot = new Promise<void>(resolve => { releaseGet = resolve })
  await page.route('**/api/v1/vehicle/state', async route => {
    await afterFirstSnapshot
    await route.fulfill({ json: { ...event.state, driver_temperature_c: 17 } })
  })
  let closeConnection = () => {}
  let connections = 0
  await page.routeWebSocket('**/ws/events', socket => {
    connections += 1
    if (connections === 1) {
      closeConnection = () => { void socket.close() }
      socket.send(JSON.stringify({ ...event, state: { ...event.state, version: 4, driver_temperature_c: 26 } }))
    } else {
      socket.send(JSON.stringify({ ...event, state: { ...event.state, version: 0, driver_temperature_c: 22 } }))
    }
  })
  await page.goto('/')
  await expect(page.getByTestId('temperature')).toHaveText('26°C')
  const getResponse = page.waitForResponse('**/api/v1/vehicle/state')
  releaseGet()
  await getResponse
  await expect(page.getByTestId('temperature')).toHaveText('26°C')
  closeConnection()
  await expect(page.getByText('实时连接中断 · 状态可能已过期')).toBeVisible()
  await expect(page.getByTestId('temperature')).toHaveText('22°C')
  await expect(page.getByText('模拟状态版本 0')).toBeVisible()
  await expect(page.getByText('实时连接', { exact: true })).toBeVisible()
})
