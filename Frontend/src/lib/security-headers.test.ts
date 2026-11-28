import { describe, expect, it } from "vitest";

import {
  buildSecurityHeaders,
  contentSecurityPolicy,
  supabaseOrigin,
} from "./security-headers";

const SUPABASE = "https://project-ref.supabase.co";

function directive(policy: string, name: string): string | undefined {
  return policy
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name} `) || part === name);
}

describe("supabaseOrigin", () => {
  it("returns the origin of a valid project URL", () => {
    expect(supabaseOrigin(`${SUPABASE}/`)).toBe(SUPABASE);
  });

  it("returns null for a missing or malformed value", () => {
    expect(supabaseOrigin(undefined)).toBeNull();
    expect(supabaseOrigin("not a url")).toBeNull();
    expect(supabaseOrigin("ftp://project-ref.supabase.co")).toBeNull();
  });
});

describe("contentSecurityPolicy", () => {
  it("keeps unsafe-eval out of the production policy", () => {
    const policy = contentSecurityPolicy({
      production: true,
      supabaseUrl: SUPABASE,
    });

    expect(policy).not.toContain("'unsafe-eval'");
    expect(directive(policy, "script-src")).toContain("'self'");
  });

  it("allows unsafe-eval for the development toolchain only", () => {
    const policy = contentSecurityPolicy({
      production: false,
      supabaseUrl: SUPABASE,
    });

    expect(directive(policy, "script-src")).toContain("'unsafe-eval'");
  });

  it("allows only Turnstile for the verification widget", () => {
    const policy = contentSecurityPolicy({
      production: true,
      supabaseUrl: SUPABASE,
    });

    expect(directive(policy, "script-src")).toContain(
      "https://challenges.cloudflare.com",
    );
    expect(directive(policy, "frame-src")).toContain(
      "https://challenges.cloudflare.com",
    );
  });

  it("allows the Supabase project for public media and signed transfers", () => {
    const policy = contentSecurityPolicy({
      production: true,
      supabaseUrl: SUPABASE,
    });

    expect(directive(policy, "img-src")).toContain(SUPABASE);
    expect(directive(policy, "connect-src")).toContain(SUPABASE);
  });

  it("omits a storage origin when SUPABASE_URL is not configured", () => {
    const policy = contentSecurityPolicy({
      production: true,
      supabaseUrl: undefined,
    });

    expect(policy).not.toContain("supabase.co");
  });

  it("denies framing, objects and cross-origin form posts", () => {
    const policy = contentSecurityPolicy({
      production: true,
      supabaseUrl: SUPABASE,
    });

    expect(directive(policy, "frame-ancestors")).toBe("frame-ancestors 'none'");
    expect(directive(policy, "object-src")).toBe("object-src 'none'");
    expect(directive(policy, "form-action")).toBe("form-action 'self'");
    expect(directive(policy, "base-uri")).toBe("base-uri 'self'");
  });
});

describe("buildSecurityHeaders", () => {
  it("sends HSTS only in production", () => {
    const production = buildSecurityHeaders({
      production: true,
      supabaseUrl: SUPABASE,
    });
    const development = buildSecurityHeaders({
      production: false,
      supabaseUrl: SUPABASE,
    });

    expect(production).toContainEqual({
      key: "Strict-Transport-Security",
      value: "max-age=63072000; includeSubDomains; preload",
    });
    expect(
      development.some(
        (header) => header.key === "Strict-Transport-Security",
      ),
    ).toBe(false);
  });

  it("always sends nosniff, frame denial, referrer and permissions policies", () => {
    const headers = buildSecurityHeaders({
      production: true,
      supabaseUrl: SUPABASE,
    });
    const byKey = new Map(headers.map((header) => [header.key, header.value]));

    expect(byKey.get("X-Content-Type-Options")).toBe("nosniff");
    expect(byKey.get("X-Frame-Options")).toBe("DENY");
    expect(byKey.get("Referrer-Policy")).toBe("strict-origin-when-cross-origin");
    expect(byKey.get("Permissions-Policy")).toContain("camera=()");
    expect(byKey.get("Permissions-Policy")).toContain("microphone=()");
    expect(byKey.get("Content-Security-Policy")).toContain(
      "frame-ancestors 'none'",
    );
  });
});
