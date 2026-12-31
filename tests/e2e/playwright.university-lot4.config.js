const { defineConfig } = require('@playwright/test');

const executablePath = process.env.EDUNOVA_ROBOT_CHROME_EXECUTABLE;
module.exports = defineConfig({
  testDir: '.',
  testMatch: /university-lot4-robot\.spec\.js/,
  timeout: 720000,
  expect: { timeout: 45000 },
  workers: 1,
  retries: 0, // A second attempt would reuse accounts/database and mask real failures.
  outputDir: '../../university-lot4-results/test-output',
  use: {
    actionTimeout: 20000,
    navigationTimeout: 120000,
    baseURL: process.env.EDUNOVA_ROBOT_APP_URL || 'http://127.0.0.1:8080',
    ...(executablePath ? { launchOptions: { executablePath } } : { channel: 'chrome' }),
    viewport: { width: 1440, height: 1000 },
    locale: 'fr-FR',
    timezoneId: 'Africa/Lubumbashi',
    screenshot: 'only-on-failure',
    trace: 'off', // The spec traces each isolated role context itself.
  },
  webServer: {
    command: process.env.EDUNOVA_ROBOT_WEB_SERVER_COMMAND ||
      'npx http-server ../../apps/mobile/build/web -a 127.0.0.1 -p 8080 -c-1',
    url: 'http://127.0.0.1:8080',
    reuseExistingServer: false,
    timeout: 120000,
    stdout: 'pipe',
    stderr: 'pipe',
  },
});
