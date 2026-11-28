#!/usr/bin/env node
/**
 * Deterministic stand-in for the FastAPI backend used by the Playwright smoke
 * suite. It serves only the public endpoints the smoke tests read or write,
 * uses neutral fixtures, and never contacts a real backend, Supabase or
 * Cloudflare. No secret is read here.
 *
 * Start it with `node e2e/stub-api.mjs` (Playwright does this through
 * `playwright.config.ts`). Bind is 127.0.0.1 only.
 */

import { createServer } from "node:http";

const host = "127.0.0.1";
const port = Number(process.env.E2E_STUB_PORT ?? 4010);

const PRIVACY_VERSION_ID = "7c1f6b1e-3f0e-4a4f-9a5c-2d8e6b7c0a11";
const CATEGORY_ID = "3f5a7c9e-1b2d-4f6a-8c0e-5a7b9d1f3e55";
const SERVICE_ID = "9f2a6c3d-1b4e-4d7a-8c5f-0e3b6a9d2c44";

const site = {
  legal_name: "Example Trading Ltd",
  country_of_incorporation: "England and Wales",
  geographic_address: "1 Example Street\nLondon\nSW1A 1AA",
  contact_email: "hello@example.test",
  phone: "+44 20 0000 0000",
  working_hours: [
    { day: "Monday", closed: false, opens: "09:00", closes: "17:00" },
    { day: "Sunday", closed: true, opens: null, closes: null },
  ],
  footer_links: [{ label: "Example link", href: "/privacy" }],
  legal_pages: [
    { key: "privacy", slug: "privacy", title: "Privacy notice", path: "/privacy" },
    { key: "cookies", slug: "cookies", title: "Cookie notice", path: "/cookies" },
    { key: "terms", slug: "terms", title: "Terms", path: "/terms" },
    {
      key: "accessibility",
      slug: "accessibility",
      title: "Accessibility",
      path: "/accessibility",
    },
  ],
  privacy_notice: {
    version_id: PRIVACY_VERSION_ID,
    version_label: "Version 1",
    title: "Privacy notice",
    path: "/privacy",
  },
  seo_defaults: {
    meta_title: "Example title",
    meta_description: "Example description",
  },
};

const landing = {
  seo: {},
  sections: [
    {
      key: "hero",
      position: 1,
      payload: {
        section_key: "hero",
        headline: "Example headline",
        introduction: "Example introduction.",
        primary_action: { label: "Contact us", href: "/#contact" },
        secondary_action: null,
        media_id: null,
      },
    },
    {
      key: "services",
      position: 2,
      payload: {
        section_key: "services",
        heading: "Services",
        introduction: null,
      },
    },
    {
      key: "contact",
      position: 3,
      payload: {
        section_key: "contact",
        heading: "Contact",
        introduction: "Send an enquiry.",
        response_time_text: null,
        what_happens_next: null,
        calendar_link: null,
      },
    },
  ],
  services: [
    {
      category: {
        id: CATEGORY_ID,
        slug: "example-category",
        name: "Example category",
        description: "Example category description.",
      },
      items: [
        {
          id: SERVICE_ID,
          slug: "example-service",
          title: "Example service",
          short_description: "Example service description.",
          icon: null,
        },
      ],
    },
  ],
  featured_projects: [],
  proof_figures: [],
  testimonials: [],
  client_logos: [],
  faqs: [],
};

const legalPages = {
  privacy: {
    key: "privacy",
    slug: "privacy",
    title: "Privacy notice",
    body: "## How we use your data\n\nWe use enquiries to reply to you.",
    version_number: 1,
    effective_on: "2026-01-01",
  },
  cookies: {
    key: "cookies",
    slug: "cookies",
    title: "Cookie notice",
    body: "## Cookies we use\n\nWe use only the cookies needed to run this site.",
    version_number: 1,
    effective_on: "2026-01-01",
  },
  terms: {
    key: "terms",
    slug: "terms",
    title: "Terms",
    body: "## Using this site\n\nThese are example terms.",
    version_number: 1,
    effective_on: "2026-01-01",
  },
  accessibility: {
    key: "accessibility",
    slug: "accessibility",
    title: "Accessibility",
    body: "## Accessibility statement\n\nThis is an example statement.",
    version_number: 1,
    effective_on: "2026-01-01",
  },
};

let healthState = "ok";

function sendJson(response, status, body) {
  const payload = JSON.stringify(body);
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Content-Length": Buffer.byteLength(payload),
  });
  response.end(payload);
}

function sendError(response, status, code, message, fields) {
  sendJson(response, status, {
    error: {
      code,
      message,
      request_id: `e2e-${status}`,
      ...(fields ? { fields } : {}),
    },
  });
}

function readJson(request) {
  return new Promise((resolve) => {
    let raw = "";

    request.on("data", (chunk) => {
      raw += chunk;
      if (raw.length > 100_000) {
        request.destroy();
      }
    });

    request.on("end", () => {
      try {
        resolve(JSON.parse(raw || "{}"));
      } catch {
        resolve(null);
      }
    });
  });
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function enquiryErrors(body) {
  const fields = {};

  if (!body || typeof body !== "object") {
    return { name: "Enter your name." };
  }

  if (typeof body.name !== "string" || !body.name.trim()) {
    fields.name = "Enter your name.";
  }

  if (typeof body.email !== "string" || !EMAIL.test(body.email)) {
    fields.email = "Enter a valid email address.";
  }

  if (body.email === "invalid@example.test") {
    fields.email = "Enter a valid email address.";
  }

  if (typeof body.message !== "string" || !body.message.trim()) {
    fields.message = "Enter your message.";
  }

  if (body.consent !== true) {
    fields.consent = "Agree to the privacy notice before sending.";
  }

  if (typeof body.turnstile_token !== "string" || !body.turnstile_token) {
    fields.turnstile_token = "Complete the verification check.";
  }

  return fields;
}

const server = createServer(async (request, response) => {
  const url = new URL(request.url ?? "/", `http://${host}:${port}`);
  const path = url.pathname;
  const method = request.method ?? "GET";

  if (method === "GET" && path === "/health") {
    if (healthState === "down") {
      sendError(
        response,
        503,
        "dependency_unavailable",
        "The stub backend is reporting an outage.",
      );
      return;
    }

    sendJson(response, 200, { status: "ok" });
    return;
  }

  if (method === "GET" && path === "/api/v1/public/site") {
    sendJson(response, 200, site);
    return;
  }

  if (method === "GET" && path === "/api/v1/public/landing") {
    sendJson(response, 200, landing);
    return;
  }

  if (method === "GET" && path.startsWith("/api/v1/public/legal/")) {
    const key = decodeURIComponent(path.slice("/api/v1/public/legal/".length));
    const page = Object.hasOwn(legalPages, key) ? legalPages[key] : null;

    if (!page) {
      sendError(response, 404, "not_found", "Legal page not found.");
      return;
    }

    sendJson(response, 200, page);
    return;
  }

  if (method === "POST" && path === "/api/v1/public/enquiries") {
    const body = await readJson(request);

    if (!body) {
      sendError(response, 400, "malformed_request", "The body is not JSON.");
      return;
    }

    const fields = enquiryErrors(body);

    if (Object.keys(fields).length > 0) {
      sendError(
        response,
        422,
        "validation_error",
        "The enquiry has invalid fields.",
        fields,
      );
      return;
    }

    sendJson(response, 201, { status: "received" });
    return;
  }

  // Test-only controls for the status page scenario. They are not part of the
  // API contract and only exist on this stub.
  if (method === "POST" && path === "/__e2e/health-down") {
    healthState = "down";
    response.writeHead(204).end();
    return;
  }

  if (method === "POST" && path === "/__e2e/health-up") {
    healthState = "ok";
    response.writeHead(204).end();
    return;
  }

  sendError(response, 404, "not_found", "The stub has no such route.");
});

server.listen(port, host, () => {
  console.log(`E2E stub API listening on http://${host}:${port}`);
});

function shutdown() {
  server.close(() => process.exit(0));
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
