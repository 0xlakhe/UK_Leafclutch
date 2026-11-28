/**
 * Response security headers, shared by `next.config.ts` and its unit test.
 *
 * Next.js App Router pages hydrate from inline bootstrap scripts and rely on
 * inline style attributes, so the policy below allows `'unsafe-inline'` for
 * scripts and styles. Replacing that with a nonce would require a request-time
 * proxy that sets the nonce and forwards it to the render; until that exists,
 * this is the documented exception. `'unsafe-eval'` is development-only
 * because the dev toolchain evaluates modules; production never receives it.
 *
 * External origins are limited to Cloudflare Turnstile (the enquiry
 * verification widget) and the Supabase project (public media images plus the
 * signed Storage PUT/download the admin app performs in the browser). The
 * Supabase origin comes from `SUPABASE_URL`; when it is unset, no storage
 * origin is allowed.
 */

export type SecurityHeader = { key: string; value: string };

export type SecurityHeaderOptions = {
  production: boolean;
  supabaseUrl?: string | null;
};

export const TURNSTILE_ORIGIN = "https://challenges.cloudflare.com";

/** The Supabase project origin, or null when the value is missing or invalid. */
export function supabaseOrigin(value: string | null | undefined): string | null {
  const trimmed = value?.trim();

  if (!trimmed) {
    return null;
  }

  try {
    const url = new URL(trimmed);

    if (url.protocol !== "http:" && url.protocol !== "https:") {
      return null;
    }

    return url.origin;
  } catch {
    return null;
  }
}

export function contentSecurityPolicy(
  options: SecurityHeaderOptions,
): string {
  const storage = supabaseOrigin(options.supabaseUrl);
  const scriptSrc = [
    "'self'",
    "'unsafe-inline'",
    TURNSTILE_ORIGIN,
    ...(options.production ? [] : ["'unsafe-eval'"]),
  ];
  const imgSrc = ["'self'", "data:", "blob:", ...(storage ? [storage] : [])];
  const connectSrc = [
    "'self'",
    TURNSTILE_ORIGIN,
    ...(storage ? [storage] : []),
  ];

  const directives: string[] = [
    "default-src 'self'",
    "base-uri 'self'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "form-action 'self'",
    `script-src ${scriptSrc.join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    `img-src ${imgSrc.join(" ")}`,
    "font-src 'self' data:",
    `connect-src ${connectSrc.join(" ")}`,
    `frame-src ${TURNSTILE_ORIGIN}`,
    "manifest-src 'self'",
    ...(options.production ? ["upgrade-insecure-requests"] : []),
  ];

  return directives.join("; ");
}

export function buildSecurityHeaders(
  options: SecurityHeaderOptions,
): SecurityHeader[] {
  return [
    {
      key: "Content-Security-Policy",
      value: contentSecurityPolicy(options),
    },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    {
      key: "Permissions-Policy",
      value:
        "camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()",
    },
    ...(options.production
      ? [
          {
            key: "Strict-Transport-Security",
            value: "max-age=63072000; includeSubDomains; preload",
          },
        ]
      : []),
  ];
}
