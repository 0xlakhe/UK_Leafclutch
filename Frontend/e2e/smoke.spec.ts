import { expect, test, type Page } from "@playwright/test";

const STUB_URL = "http://127.0.0.1:4010";
const TURNSTILE_TOKEN = "e2e-turnstile-token";

/**
 * Replace the Cloudflare Turnstile script with a local stub. The widget's
 * callback fills the hidden token field immediately, so the enquiry flow can
 * reach the server action without a network call to Cloudflare.
 */
async function stubTurnstile(page: Page): Promise<void> {
  await page.addInitScript((token) => {
    const scope = window as unknown as {
      turnstile: {
        render: (
          container: HTMLElement,
          options: { callback: (value: string) => void },
        ) => string;
        remove: () => void;
      };
    };

    scope.turnstile = {
      render: (_container, options) => {
        options.callback(token);
        return "e2e-widget";
      },
      remove: () => {},
    };
  }, TURNSTILE_TOKEN);
}

async function fillEnquiry(
  page: Page,
  overrides: { email?: string } = {},
): Promise<void> {
  await page.locator("#enquiry-name").fill("Alex Example");
  await page.locator("#enquiry-email").fill(overrides.email ?? "alex@example.test");
  await page
    .locator("#enquiry-message")
    .fill("Please tell me more about the example service.");
  await page.locator("#enquiry-consent").check();
}

test.describe("public site", () => {
  test("renders the published landing page", async ({ page }) => {
    await page.goto("/");

    await expect(
      page.getByRole("heading", { level: 1, name: "Example headline" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Example service" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Send an enquiry" }),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "Example Trading Ltd" })).toBeVisible();
    await expect(page.getByRole("contentinfo")).toBeVisible();
  });

  test("renders a legal page from sanitised Markdown", async ({ page }) => {
    await page.goto("/privacy");

    await expect(
      page.getByRole("heading", { level: 1, name: "Privacy notice" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "How we use your data" }),
    ).toBeVisible();
    await expect(page.getByText(/Version 1 · Effective/)).toBeVisible();
  });

  test("shows the not-found page for an unknown route", async ({ page }) => {
    const response = await page.goto("/this-route-does-not-exist");

    expect(response?.status()).toBe(404);
    await expect(
      page.getByRole("heading", { name: "Page not found" }),
    ).toBeVisible();
  });

  test("publishes only the fixed public routes in sitemap and robots", async ({
    request,
  }) => {
    const sitemap = await request.get("/sitemap.xml");
    expect(sitemap.status()).toBe(200);

    const sitemapXml = await sitemap.text();
    expect(sitemapXml).toContain("http://127.0.0.1:3100/privacy");
    expect(sitemapXml).toContain("http://127.0.0.1:3100/accessibility");
    expect(sitemapXml).not.toContain("/admin");
    expect(sitemapXml).not.toContain("/status");

    const robots = await request.get("/robots.txt");
    expect(robots.status()).toBe(200);

    const robotsText = await robots.text();
    expect(robotsText).toContain("Disallow: /admin");
    expect(robotsText).toContain("Disallow: /status");
    expect(robotsText).toContain(
      "Sitemap: http://127.0.0.1:3100/sitemap.xml",
    );
  });
});

test.describe("enquiry form", () => {
  test("submits a valid enquiry through the stub API", async ({ page }) => {
    await stubTurnstile(page);
    await page.goto("/");

    await expect(page.locator('input[name="turnstile_token"]')).toHaveValue(
      TURNSTILE_TOKEN,
    );

    await fillEnquiry(page);
    await page.getByRole("button", { name: "Send enquiry" }).click();

    await expect(page.getByRole("status")).toContainText("Enquiry received");
  });

  test("shows the backend validation error on a rejected enquiry", async ({
    page,
  }) => {
    await stubTurnstile(page);
    await page.goto("/");

    await fillEnquiry(page, { email: "invalid@example.test" });
    await page.getByRole("button", { name: "Send enquiry" }).click();

    const summary = page.locator("#enquiry-form").getByRole("alert");

    await expect(summary).toContainText("There is a problem");
    await expect(summary).toContainText(
      "Email address: Enter a valid email address.",
    );
    await expect(page.locator("#enquiry-email-error")).toHaveText(
      "Enter a valid email address.",
    );
    await expect(page.locator("#enquiry-email")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });
});

test.describe("admin access", () => {
  test("redirects an unauthenticated visit to the sign-in page", async ({
    request,
  }) => {
    const response = await request.get("/admin", { maxRedirects: 0 });

    expect(response.status()).toBe(307);
    expect(response.headers()["location"]).toContain("/admin/login");
  });

  test("renders the sign-in form", async ({ page }) => {
    await page.goto("/admin/login");

    await expect(
      page.getByRole("heading", { level: 1, name: "Sign in" }),
    ).toBeVisible();
    await expect(page.locator("#email")).toBeVisible();
    await expect(page.locator("#password")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  });
});

test.describe("status page", () => {
  test.afterEach(async ({ request }) => {
    await request.post(`${STUB_URL}/__e2e/health-up`);
  });

  test("reports the backend as reachable", async ({ page }) => {
    await page.goto("/status");

    await expect(
      page.getByRole("heading", { name: "Reachable" }),
    ).toBeVisible();
  });

  test("reports an unreachable backend without crashing", async ({
    page,
    request,
  }) => {
    const down = await request.post(`${STUB_URL}/__e2e/health-down`);
    expect(down.status()).toBe(204);

    await page.goto("/status");

    await expect(
      page.getByRole("heading", { name: "Unreachable" }),
    ).toBeVisible();
    await expect(page.getByText("dependency_unavailable")).toBeVisible();
  });
});

test.describe("security headers", () => {
  test("serves the production policy on the public site", async ({
    request,
  }) => {
    const response = await request.get("/");
    const headers = response.headers();
    const csp = headers["content-security-policy"] ?? "";

    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["referrer-policy"]).toBe(
      "strict-origin-when-cross-origin",
    );
    expect(headers["permissions-policy"]).toContain("camera=()");
    expect(headers["strict-transport-security"]).toContain("max-age=63072000");

    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("https://challenges.cloudflare.com");
    expect(csp).toContain("https://example.supabase.co");
    expect(csp).not.toContain("'unsafe-eval'");
  });

  test("keeps admin token routes no-store and no-referrer", async ({
    request,
  }) => {
    const response = await request.get("/admin/reset-password", {
      maxRedirects: 0,
    });

    expect(response.headers()["cache-control"]).toContain("no-store");
    expect(response.headers()["referrer-policy"]).toBe("no-referrer");
    expect(response.headers()["x-robots-tag"]).toContain("noindex");
  });
});
