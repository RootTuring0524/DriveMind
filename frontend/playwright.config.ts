import { defineConfig, devices } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const backend = 'http://127.0.0.1:18765'
const frontend = 'http://127.0.0.1:15173'
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE

export default defineConfig({
  testDir: 'tests/integration',
  reporter: 'list',
  workers: 1,
  use: {
    ...devices['Desktop Chrome'],
    baseURL: frontend,
    launchOptions: { executablePath },
  },
  webServer: [
    {
      command: `"${python}" -m uvicorn --app-dir tests/e2e step02_browser_host:create_test_host --factory --host 127.0.0.1 --port 18767`,
      cwd: root,
      url: 'http://127.0.0.1:18767/api/v2/host',
    },
    {
      command: `"${python}" -m uvicorn evaluation_adapter.workbench:create_workbench --factory --host 127.0.0.1 --port 18765`,
      cwd: root,
      env: {
        MODEL_ADAPTER: 'mock', MODEL_NAME: 'drivemind-mock',
        DRIVEMIND_V2_MODE: 'dev', DRIVEMIND_V2_DOMAIN_PROFILE: 'step2_extension',
        SPEECH_OPENAI_API_KEY: '',
      },
      url: `${backend}/api/v1/health`,
    },
    {
      command: 'npm run dev -- --port 15173',
      env: { VITE_BACKEND_URL: backend },
      url: frontend,
    },
  ],
})
