import { defineConfig, devices } from "@playwright/test";

const PORT = 5173;
const HOST = "127.0.0.1";
// Tests intercept this origin with page.route; no real backend is started.
const API_BASE = "http://127.0.0.1:8000";

export default defineConfig({
  testDir: "./e2e",
  // The Vite dev server is shared; parallel cold page loads trigger dependency re-optimisation reloads.
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://${HOST}:${PORT}`,
    trace: "on-first-retry",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: {
          // Software WebGL so the three.js view can mount without a GPU.
          args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
        },
      },
    },
  ],
  webServer: {
    command: `npm run dev -- --host ${HOST} --port ${PORT} --strictPort`,
    url: `http://${HOST}:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    env: { VITE_API_BASE_URL: API_BASE },
  },
});
