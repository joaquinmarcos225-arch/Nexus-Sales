import { defineConfig } from '@playwright/test'

/** Config mínima para depurar el runner (sin webServer). */
export default defineConfig({
  testDir: './e2e',
  testMatch: 'smoke-mock-api.spec.js',
  timeout: 60_000,
  use: {
    baseURL: 'http://127.0.0.1:5173',
    launchOptions: {
      channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || 'chrome',
    },
  },
})
