import { defineConfig, devices } from '@playwright/test'

const { BASE_URL = 'http://localhost:5173', HOST_RULES, CI } = process.env
// The free server is slow and may have to wake up first.
const local = BASE_URL.includes('localhost')

/**
 * The tests drive the real application: web app, API, database and model.
 *
 * In Docker, HOST_RULES sends the public addresses (localhost:5173, localhost:8100) to the
 * containers, so that the browser keeps the origins that CORS and secure contexts expect.
 * BASE_URL=https://... with `--grep @smoke` checks a deployed site with a few analyses only.
 */
export default defineConfig({
  testDir: './tests',
  // One analysis runs at a time on the server: more browsers would only wait for each other.
  workers: 2,
  fullyParallel: true,
  forbidOnly: Boolean(CI),
  retries: 0, // a test that passes the second time hides a fault
  timeout: local ? 120_000 : 360_000,
  expect: { timeout: local ? 10_000 : 30_000 },
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'test-results/report' }]],
  outputDir: 'test-results/output',
  use: {
    baseURL: BASE_URL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    timezoneId: 'Europe/Paris',
    launchOptions: { args: HOST_RULES ? [`--host-resolver-rules=${HOST_RULES}`] : [] },
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1360, height: 900 }, locale: 'en-GB' },
      testIgnore: 'phone.spec.ts',
    },
    { name: 'phone', use: { ...devices['Pixel 7'], locale: 'fr-FR' }, testMatch: ['pages.spec.ts', 'phone.spec.ts'] },
  ],
})
