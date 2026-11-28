import { defineConfig, devices } from "@playwright/test";

/**
 * E2E smoke suite. `pnpm test:e2e` builds the app, then this config starts the
 * stub API and `next start` against it. Nothing here contacts the real
 * backend, Supabase or Cloudflare; the values below are obvious fakes.
 */
const APP_PORT = 3100;
const STUB_PORT = 4010;

const baseURL = `http://127.0.0.1:${APP_PORT}`;
const stubURL = `http://127.0.0.1:${STUB_PORT}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  timeout: 30_000,
  expect: { timeout: 5_000 },
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "node e2e/stub-api.mjs",
      url: `${stubURL}/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
      env: { E2E_STUB_PORT: String(STUB_PORT) },
    },
    {
      // Build inside the webServer so the route manifest (including the CSP
      // Supabase origin) is produced with the same fake environment the suite
      // asserts against. A stale `.next` build would hide header drift.
      command: `pnpm build && pnpm exec next start -p ${APP_PORT}`,
      url: baseURL,
      reuseExistingServer: !process.env.CI,
      timeout: 300_000,
      env: {
        NODE_ENV: "production",
        API_ORIGIN: stubURL,
        NEXT_PUBLIC_APP_URL: baseURL,
        // Fake values so the BFF modules construct without a real project.
        // The public smoke paths never call Supabase.
        SUPABASE_URL: "https://example.supabase.co",
        SUPABASE_PUBLISHABLE_KEY: "e2e-placeholder",
        BFF_SHARED_SECRET: "e2e-placeholder",
        // Cloudflare's documented always-pass test site key (public, not a
        // secret). The suite also stubs the Turnstile script itself.
        NEXT_PUBLIC_TURNSTILE_SITE_KEY: "1x00000000000000000000AA",
      },
    },
  ],
});
