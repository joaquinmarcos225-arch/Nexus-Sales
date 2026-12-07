import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'off',
    /** Evita descarga de Chromium en entornos donde `playwright install` cuelga */
    launchOptions: {
      channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || 'chrome',
    },
  },
  webServer: {
    command: 'node scripts/e2e-web-server.mjs',
    url: 'http://127.0.0.1:5173',
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
  },
})
