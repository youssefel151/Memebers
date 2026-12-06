const { defineConfig, devices } = require('@playwright/test');

const port = Number(process.env.ORIONEX_E2E_PORT || 8765);
if (!Number.isInteger(port) || port < 1024 || port > 65535) {
  throw new Error('ORIONEX_E2E_PORT must be an integer from 1024 through 65535.');
}
const baseURL = `http://127.0.0.1:${port}`;

module.exports = defineConfig({
  testDir: './e2e/specs',
  workers: 1,
  forbidOnly: true,
  outputDir: './test-results',
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ['json', { outputFile: process.env.ORIONEX_E2E_JSON || '.e2e/results.json' }],
  ],
  use: {
    baseURL,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
  webServer: {
    command: 'node e2e/start-django.cjs',
    env: { ORIONEX_E2E_PORT: String(port) },
    port,
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: 'ignore',
    stderr: 'pipe',
  },
});
