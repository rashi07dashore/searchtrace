import { mkdirSync } from "node:fs";
import path from "node:path";
import { defineConfig } from "@playwright/test";

const root = path.resolve(__dirname, "../..");
// The API runs here, away from the repository's .env, so tests never see a real key.
const data = path.resolve(__dirname, "e2e/.data");
mkdirSync(data, { recursive: true });

export const API_PORT = 8010;
const DASHBOARD_PORT = 3010;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  reporter: "list",
  use: {
    baseURL: `http://127.0.0.1:${DASHBOARD_PORT}`,
    // Edge is part of Windows. Elsewhere, run: npx playwright install chromium
    channel: process.platform === "win32" ? "msedge" : undefined,
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: `uv run --no-sync --project "${root}" searchtrace-api serve --port ${API_PORT}`,
      cwd: data,
      url: `http://127.0.0.1:${API_PORT}/health`,
      env: { SEARCHTRACE_DATABASE_URL: `sqlite:///run-${Date.now()}.db`, SEARCHTRACE_ENVIRONMENT: "test" },
      reuseExistingServer: false,
      stdout: process.env.E2E_LOGS ? "pipe" : "ignore",
    },
    {
      command: `npm run start -- --port ${DASHBOARD_PORT}`,
      url: `http://127.0.0.1:${DASHBOARD_PORT}/settings`,
      env: { SEARCHTRACE_API_URL: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: false,
      stdout: process.env.E2E_LOGS ? "pipe" : "ignore",
    },
  ],
});
