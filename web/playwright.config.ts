import { defineConfig, devices } from "@playwright/test";

// End-to-end tests load the built page in a real browser, on a phone and a desktop.
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: !!process.env["CI"],
  retries: process.env["CI"] ? 1 : 0,
  reporter: process.env["CI"] ? "github" : "list",
  use: { baseURL: "http://127.0.0.1:4180/builder/", trace: "off" },
  projects: [
    { name: "phone", use: { ...devices["Pixel 7"] } },
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
  ],
  webServer: {
    command: "npm run build && npx vite preview --host 127.0.0.1 --port 4180 --strictPort",
    url: "http://127.0.0.1:4180/builder/",
    reuseExistingServer: !process.env["CI"],
  },
});
