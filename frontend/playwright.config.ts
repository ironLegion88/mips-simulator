import { defineConfig } from '@playwright/test';

const PORT = 3105;

/** Tests of the built site in Chrome, served as it is in public: npm run build && npm run test:pages */
export default defineConfig({
  testDir: 'tests/pages',
  fullyParallel: true,
  workers: 2,
  timeout: 60_000,
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  snapshotPathTemplate: 'tests/pages/reference/{arg}{ext}',
  expect: { toHaveScreenshot: { maxDiffPixels: 100 } }, // two runs of the same page differ in about ten; a changed word in hundreds
  use: { baseURL: `http://127.0.0.1:${PORT}`, channel: 'chrome', viewport: { width: 1440, height: 900 }, contextOptions: { reducedMotion: 'reduce' } },
  webServer: { command: `npx wrangler dev --ip 127.0.0.1 --port ${PORT}`, url: `http://127.0.0.1:${PORT}`, timeout: 120_000, reuseExistingServer: false },
});
