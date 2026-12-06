import { defineConfig, devices } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const origin = 'http://127.0.0.1:18773'
const emptyCredentials = {
  DEEPSEEK_API_KEY: '', DEEPSEEK_MODEL: '', AMAP_WEB_KEY: '', AMAP_JS_KEY: '',
  AMAP_JS_SECURITY_CODE: '', DASHSCOPE_API_KEY: '',
}

function server(mode: 'dev' | 'live' | 'contest', port: number, peer?: number) {
  return {
    command: `"${python}" -m uvicorn drivemind.api:create_app --factory --host 127.0.0.1 --port ${port} --no-access-log`,
    cwd: root,
    env: {
      ...emptyCredentials, DRIVEMIND_MODE: mode, DRIVEMIND_LEDGER: `.drivemind/playwright-${mode}.jsonl`,
      ...(peer && {
        DRIVEMIND_DUAL_ID: 'a953bc2195b34c22a6e80393985edd17',
        DRIVEMIND_DUAL_PORT: String(port), DRIVEMIND_DUAL_PEER_PORT: String(peer),
      }),
    },
    url: `http://127.0.0.1:${port}/api/v3/health`,
  }
}

export default defineConfig({
  testDir: 'tests/v3',
  reporter: 'list',
  workers: 1,
  use: {
    ...devices['Desktop Chrome'],
    baseURL: origin,
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
      // Fake microphone stream so recorder flows are testable headless.
      args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
    },
    contextOptions: { permissions: ['microphone'] },
  },
  webServer: [server('dev', 18773), server('live', 18774, 18775), server('contest', 18775, 18774)],
})
