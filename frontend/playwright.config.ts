import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  workers: 1,
  use: {
    baseURL: "http://localhost:3100",
    browserName: "chromium",
    channel: "msedge",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  // Tests never use the real backend, even when .env.local points at it.
  webServer: [
    {
      // The demo catalogue. An empty value wins over .env.local.
      command: "bun run start -p 3100",
      url: "http://localhost:3100",
      env: { RECOMMENDATION_API_URL: "" },
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
    },
    {
      // Connected mode with nothing behind it: tests supply every answer.
      command: "bun run start -p 3101",
      url: "http://localhost:3101",
      env: { RECOMMENDATION_API_URL: "http://127.0.0.1:9" },
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
    },
  ],
});
