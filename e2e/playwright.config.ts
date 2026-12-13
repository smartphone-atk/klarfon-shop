import { defineConfig, devices } from '@playwright/test'

// Runs against the Compose stack started with infra/docker-compose.e2e.yml.
export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  retries: 0,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.SHOP_URL ?? 'http://localhost:3000',
    locale: 'de-DE',
    trace: 'retain-on-failure',
    // Local sandbox: reuse a preinstalled Chromium when given.
    launchOptions: process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {},
  },
  projects: [{ name: 'mobile', use: { ...devices['Pixel 7'] } }],
})
