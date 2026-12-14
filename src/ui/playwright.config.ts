import { defineConfig } from '@playwright/test'
const python =
  process.env.MAP_PYTHON ||
  (process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python')
export default defineConfig({
  testDir: 'tests',
  workers: 1,
  timeout: process.env.CI ? 60000 : 35000,
  expect: { timeout: process.env.CI ? 15000 : 5000 },
  use: {
    baseURL: 'http://127.0.0.1:18768',
    viewport: { width: 1440, height: 930 },
    launchOptions: { args: ['--enable-unsafe-swiftshader'] },
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: '"' + python + '" -m mapanalyzer web --port 18768 --no-open',
    cwd: '..',
    url: 'http://127.0.0.1:18768/api/v1/health',
    env: { MAPANALYZER_TOKEN: 'local-playwright-test' },
  },
})
