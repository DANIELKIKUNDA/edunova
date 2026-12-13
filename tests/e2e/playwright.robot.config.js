const { defineConfig } = require('@playwright/test');

// The student robot behaves like a person on a phone in Lubumbashi: a narrow
// screen, French browser and the local time zone.
module.exports = defineConfig({
  testDir: '.',
  testMatch: /student-robot\.spec\.js/,
  timeout: 300000,
  expect: { timeout: 45000 },
  workers: 1,
  outputDir: '../../robot-results/test-output',
  use: {
    baseURL: 'http://127.0.0.1:8080',
    channel: 'chrome',
    viewport: { width: 412, height: 915 },
    locale: 'fr-FR',
    timezoneId: 'Africa/Lubumbashi',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    video: 'retain-on-failure',
  },
  webServer: {
    command: 'npx http-server ../../apps/mobile/build/web -a 127.0.0.1 -p 8080 -c-1',
    url: 'http://127.0.0.1:8080',
    reuseExistingServer: false,
    timeout: 120000,
    stdout: 'pipe',
    stderr: 'pipe',
  },
});
