const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testDir: '.',
  testMatch: /pwa-shell\.spec\.js/,
  timeout: 240000,
  workers: 1,
  retries: 0,
  outputDir: '../../university-lot1-results/pwa-shell',
});
