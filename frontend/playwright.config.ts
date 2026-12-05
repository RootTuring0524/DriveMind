import { defineConfig, devices } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const origin = 'http://127.0.0.1:18773'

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
  webServer: {
    command: `"${python}" -m uvicorn drivemind.api:create_app --factory --host 127.0.0.1 --port 18773 --no-access-log`,
    cwd: root,
    env: { DRIVEMIND_MODE: 'dev', DRIVEMIND_LEDGER: '.drivemind/playwright.jsonl' },
    url: `${origin}/api/v3/health`,
  },
})
