import { defineConfig, devices } from "@playwright/test";

/** Runs against the full Docker stack. Set BASE_URL and TUTUSEC_ACCESS_TOKEN if they differ from the project's .env. */
export default defineConfig({
  testDir: "e2e", timeout: 240_000, expect: { timeout: 15_000 }, workers: 2, reporter: "list",
  use: { baseURL: process.env.BASE_URL ?? "http://localhost:8080", screenshot: "only-on-failure", launchOptions: process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {} },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", testMatch: /site\.spec/, use: { ...devices["Pixel 7"] } },
  ],
});
