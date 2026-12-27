import { defineConfig, devices } from '@playwright/test'

// Started by scripts/journeys, which gives a fresh app with sample data.
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  // Only so that scripts/journeys can share the tests out over several apps.
  fullyParallel: true,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: 'line',
  outputDir: 'test-results',
  use: {
    baseURL: process.env.APP_URL,
    locale: 'en-CA',
    timezoneId: 'America/Vancouver',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop', use: devices['Desktop Chrome'] },
    { name: 'phone', use: devices['Pixel 7'] },
  ],
})
