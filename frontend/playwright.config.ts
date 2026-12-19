/**
 * End-to-end tests against real local services (D-042): Postgres and Keycloak from Docker
 * Compose, plus an API and a web app this config starts on their own ports. The API answers
 * with `fake:cite-all`, so the sources panel shows exactly what search let the user see.
 *
 * Traces and videos stay off: a trace records what was typed, including the throwaway passwords.
 */
import { defineConfig, devices } from "@playwright/test";
import { API_URL, APP_URL, BACKEND, VIEW_AS } from "./e2e/env";

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1, // the personas' sessions and Keycloak's brute-force counters are shared
  timeout: 120_000,
  reporter: [["list"]],
  use: { baseURL: APP_URL, trace: "off", video: "off", screenshot: "only-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "uv run uvicorn ntk.api.app:app --port 8001",
      cwd: BACKEND,
      url: `${API_URL}/health`,
      env: { LLM_PROVIDER: "fake", LLM_MODEL: "cite-all", NTK_DEMO_VIEW_AS: VIEW_AS },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: "npm run build && npx next start --port 3100",
      url: APP_URL,
      env: { APP_URL, NTK_API_URL: API_URL, NTK_DEMO_VIEW_AS: VIEW_AS },
      reuseExistingServer: false,
      timeout: 300_000,
    },
  ],
});
