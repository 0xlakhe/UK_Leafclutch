# ADR 0009: BFF cookie transport for Supabase sessions

Status: accepted, 28 November 2026.

## Context

ADR 0007 makes Supabase Auth the staff identity provider and puts the interactive sign-in, TOTP, reset and session handling in the Next.js BFF. The original transport wording in D-AUTH-TRANSPORT described an opaque BFF session identifier, with Supabase access and refresh tokens held in a separate server-side session store.

Phase 1 has no shared server-side session store (Redis, Vercel KV or a BFF database), and the frontend uses `@supabase/ssr` to refresh the Supabase session and forward a Bearer JWT to FastAPI on every request. The implementation therefore keeps the Supabase session in host-only HttpOnly cookies and adds a separate signed admin-session cookie.

## Decision

The BFF sets two host-only cookie sets:

- the Supabase session cookie managed by `@supabase/ssr`, containing the Supabase access and refresh tokens;
- `lc_admin_session` (or `__Host-lc_admin_session` in production), an HMAC-SHA256 signed record containing only the subject, `aal` and expiry, with no Supabase token.

Both sets are `HttpOnly`, `Secure` in production, `SameSite=Lax`, `Path=/`, with no `Domain`. The admin cookie expires at the backend's `session.idle_expires_at` (12 hours). `src/proxy.ts` refreshes the Supabase session on `/admin/:path*`, and the protected layout calls `GET /auth/me` on every request.

Raw tokens are never exposed to browser JavaScript, client components, HTML, `localStorage` or logs. The browser holds the Supabase session in an HttpOnly cookie; the BFF is the only code that reads it.

## Consequences

- XSS cannot read the Supabase tokens, and cross-site POSTs do not carry the session cookies. Stolen cookies are still bearer credentials, so TLS, host-only scope, short admin expiry and the proxy/CSRF controls matter.
- There is no server-side session revocation beyond Supabase's refresh-token revocation and the 12-hour admin cookie. A stolen admin cookie remains valid until expiry.
- The BFF can refresh tokens without an extra infrastructure dependency, which keeps Phase 1 deployable on Vercel.
- A dedicated server-side session store remains future hardening if the project needs immediate server-side revocation or wants no token material in browser cookies.
- `docs/deployment.md` §4.4.2, `docs/design.md` §3.2, `docs/backend.md` and `Frontend/docs/auth.md` describe this model.

## Alternatives considered

- **Opaque identifier plus a server-side store:** closest to the original wording, but needs Redis/Vercel KV or a BFF session table that Phase 1 does not provision.
- **Encrypted cookie containing the Supabase session:** hides the raw token from casual inspection but is still browser-held and adds custom refresh code; `@supabase/ssr` already provides the reviewed refresh path.
- **Supabase session cookie only:** fewer cookies, but the BFF would have no signed admin assertion for `aal2` and the 12-hour admin expiry.

## References

- ADR 0007: Supabase Auth.
- `Backend/docs/deployment.md` §4.4.2.
- `Backend/docs/design.md` §3.2 and D-AUTH-TRANSPORT.
- `Frontend/docs/auth.md`.
