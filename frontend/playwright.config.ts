import { defineConfig } from "@playwright/test";

/**
 * Browser tests against mock mode, so no backend is needed. Every test runs at desktop and phone width.
 * Locally they use the Chrome you already have; CI installs its own Chromium.
 */
const PORT = 4173; // not 5173, so a dev server you have open is left alone
const channel = process.env.CI ? undefined : "chrome";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  timeout: 15_000,
  forbidOnly: !!process.env.CI,
  reporter: "list",
  use: { baseURL: `http://localhost:${PORT}`, channel, colorScheme: "dark", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    { name: "phone", use: { viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 } },
  ],
  webServer: { command: `npm run dev:mock -- --port ${PORT} --strictPort`, url: `http://localhost:${PORT}`, reuseExistingServer: false },
});
