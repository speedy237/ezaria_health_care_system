import { defineConfig, devices } from "@playwright/test";

// Navigateur : Edge installe sur le poste (le Chromium telecharge par Playwright est bloque par la
// politique Windows de ce PC). Variable PW_CHANNEL pour choisir "chrome".
const channel = process.env.PW_CHANNEL ?? "msedge";

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["json", { outputFile: "test-results/results.json" }]],
  use: {
    baseURL: process.env.WEB_URL ?? "http://localhost:3000",
    channel,
    trace: "off",
    screenshot: "only-on-failure",
    locale: "fr-FR",
    timezoneId: "Europe/Paris",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Edge"], channel, viewport: { width: 1440, height: 900 } } },
    { name: "mobile", use: { ...devices["Pixel 7"], channel }, grep: /@mobile/ },
  ],
});
