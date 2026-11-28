# BFF authentication (F2)

Status: implemented in the Next.js app; the Supabase dashboard steps and a real end-to-end sign-in are still manual verification. FastAPI is unchanged.

The browser only talks to the Next.js origin. Supabase Auth and FastAPI are called server-to-server by server actions, route handlers and server components. No Supabase key, BFF secret, access token or refresh token is sent to browser JavaScript.

## Routes

| Route | Purpose |
| --- | --- |
| `/admin/login` | Password sign-in. Calls Supabase, audits failures, and starts the admin session only at `aal2`. |
| `/admin/mfa` | TOTP challenge, forced enrolment with QR/secret, or a finish-session step after a successful code. |
| `/admin/accept-invite?token=…` | Validates an app-managed invite, accepts the password, signs in and forces TOTP enrolment. |
| `/admin/reset-password` | Requests a Supabase recovery email or sets a new password for the recovery session. |
| `/auth/confirm` | Server-side `code` / `token_hash` exchange for recovery, confirmation and email-change links. |
| `/auth/session-expired` | Clears the admin and Supabase cookies, then redirects to sign-in with an idle/expired reason. |
| `/admin` | Protected shell: signed admin cookie, Supabase user, `GET /auth/me`, profile and sign-out. |

Future admin routes go under `src/app/admin/(protected)/` so the same layout guard applies. `/admin/(auth)/*` stays public for sign-in, MFA, invite and reset.

## Cookie and token model

Two host-only cookie sets are involved. Neither has a `Domain`; every cookie is `HttpOnly; SameSite=Lax; Path=/` and gains `Secure` when `NODE_ENV=production`.

1. `lc-sb-auth` and its `.0`, `.1` chunks: the Supabase session created by `@supabase/ssr`. The value is Supabase's base64url-encoded session, which contains the access and refresh tokens. It is written only by `src/lib/auth/supabase-cookies.ts`, capped at the seven-day Supabase session timebox, and is unreadable by browser JavaScript.
2. `lc_admin_session`, or `__Host-lc_admin_session` in production: the BFF's own admin session. It is an HMAC-SHA256 signed record `{v: 1, sub, aal: "aal2", iat, exp}`. It contains no Supabase token. The signing key is derived from `BFF_SHARED_SECRET` with a fixed label, so no extra environment variable is needed; rotating that secret invalidates admin cookies. `exp` is the `session.idle_expires_at` returned by `POST /auth/session` (12 hours), and the cookie `Max-Age` matches it.

`POST /auth/session` is called only after Supabase reports `aal2`. An `aal1` session is kept in the Supabase cookie for the MFA page but never receives the admin cookie. The admin cookie is not slid forward on each request: an actively used session still re-authenticates after the 12-hour cookie lifetime. FastAPI remains the authority on the idle boundary through `GET /auth/me`.

`src/proxy.ts` runs on `/admin/:path*` and refreshes the Supabase session before the page renders, writing rotated cookies to the response with the same flags. Without it, the one-hour JWT expiry would end the admin session even though the seven-day refresh token is valid. The guard still validates the user and `GET /auth/me` on every request.

### Wording difference from the backend handoff

`Backend/docs/deployment.md` §4.4.2 describes the BFF session cookie as an **opaque session identifier, never a Supabase access or refresh token**, with tokens kept in a server-side store. The implementation follows the F2 instruction instead: the admin cookie is an opaque signed identifier with no Supabase token, but the Supabase access and refresh tokens also live in a second HttpOnly cookie (`lc-sb-auth`), not in a server-side session store.

Why: Phase 1 has no shared server-side session store, and `@supabase/ssr` needs the session on each request to refresh tokens and call FastAPI with a Bearer JWT. Both cookies are HttpOnly and host-only, so no token reaches browser JavaScript, HTML, `localStorage` or client components. The frontend lead should reconcile the handoff wording with the backend lead; this F2 slice does not modify `Backend/`.

## Flows

### Password sign-in

1. `/admin/login` posts a server action. The BFF checks `Origin`/`Referer` against `NEXT_PUBLIC_APP_URL` and applies the throttle.
2. Supabase `signInWithPassword`. A failure audits `sign_in_failed` with the SHA-256 email hash, the client IP and the user agent.
3. `getAuthenticatorAssuranceLevel()`: `aal2` calls `POST /auth/session` with the Bearer token and sets the admin cookie; `aal1` goes to `/admin/mfa` (challenge) or `/admin/mfa?mode=enrol` (no verified factor).

### TOTP

- `getMfaState` lists factors. A verified TOTP factor shows the challenge form; otherwise setup is offered.
- Setup is a server action: it removes abandoned unverified factors, calls `mfa.enroll`, and returns the QR code and secret once to the authenticated `aal1` page. It does not store the secret.
- Challenge and verify run server-side. Verification promotes the session to `aal2`; the BFF then calls `POST /auth/session` and sets the admin cookie. `finishAdminSession` covers a successful code whose session call failed.

### Invite acceptance

`GET /auth/invites/{token}` drives the page state: valid, already accepted, `404` not found, `410` expired/revoked, `503` unavailable. `POST /auth/invites/accept` then creates the user; the BFF signs in with the submitted password and forces enrolment. `404`, `409`, `410`, `422` and `503` are mapped to recoverable messages. The token is kept in a hidden form field for the step and removed from the address bar after the server has read it.

### Password reset

`resetPasswordForEmail` uses the exact redirect `${NEXT_PUBLIC_APP_URL}/auth/confirm?next=/admin/reset-password`. `/auth/confirm` exchanges the code or verifies `token_hash` server-side, then redirects to `/admin/reset-password`. The password form calls `updateUser`, audits `password_reset` with the email hash and requires TOTP before an admin session exists. The reset request response never reveals whether an account exists.

PKCE recovery links must be opened in the same browser that requested them. The implicit-fragment fallback in the backend handoff is not implemented in this slice; `/auth/confirm` handles `code` and `token_hash`.

### Protected shell

The `(protected)` layout checks the admin cookie, resolves the Supabase user, calls `GET /auth/me` with the Bearer token, and requires `session.aal === "aal2"` and a matching `sub`. A `401 invalid_token` or `401 session_idle` redirects through `/auth/session-expired`, because a server component cannot delete cookies while rendering. `403 forbidden` shows a no-access state; `503`/network shows a recoverable unavailable state with the request id.

### Sign-out

The sign-out server action captures the email, calls Supabase `signOut`, audits `sign_out` with the hash, clears both cookie sets and redirects to `/admin/login?status=signed-out`. Clearing happens even when Supabase is unreachable.

## CSRF and throttling

- Every BFF form action calls `assertSameOrigin`. `Origin` must match `NEXT_PUBLIC_APP_URL`; when it is absent, `Referer` must match. Both missing, `Origin: null` and cross-site values are rejected with an error (the request is not redirected as if it had succeeded).
- Cookies are `SameSite=Lax`, so they are not sent on cross-site POSTs either.
- Failed sign-ins are limited to 5 per 15 minutes per email hash + IP, followed by a 15-minute lock. The counter lives in process memory (`globalThis`) and is **per Next.js instance**: a restart clears it and two instances keep separate counters. Supabase Auth's built-in limits remain the backstop. Phase 1 should run one frontend instance per environment.
- The audit call is `POST /auth/audit` with `X-BFF-Secret`. Its body has `email_hash`, `ip` (only when valid), `user_agent` (max 512) and an optional profile id. It never has the raw email, password, TOTP code or token.

## Local environment

`.env.local` (gitignored) needs:

```text
API_ORIGIN=http://127.0.0.1:8000
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_PUBLISHABLE_KEY=<publishable key>
BFF_SHARED_SECRET=<same value as Backend/.env>
NEXT_PUBLIC_APP_URL=http://localhost:3000
```

Do not prefix a Supabase value with `NEXT_PUBLIC_`, and never put `SUPABASE_SECRET_KEY` in the frontend.

## Manual Supabase Auth settings

These are dashboard actions, not code. They are **not done by this commit**.

1. **Authentication → URL Configuration**
   - Site URL: `http://localhost:3000`
   - Redirect URLs, exact entries:
     - `http://localhost:3000/auth/confirm`
     - `http://localhost:3000/admin/reset-password`
     - `http://localhost:3000/admin/accept-invite`
   - No wildcard for production. Repeat with the deployed origin for staging and production.
2. **Providers → Email**: enabled; public sign-ups disabled; password minimum length `12`; email OTP expiration `3600` seconds.
3. **MFA**: TOTP enabled. Recovery codes are not promised.
4. **Sessions**: inactivity `43200` seconds, timebox `604800`, JWT expiry `3600`. Inactivity/timebox need a paid plan; FastAPI enforces the same 12-hour idle boundary.
5. **SMTP**: use Resend for real mail. The default Supabase mailer is enough to test one recovery message locally, subject to its rate limit.
6. **Recovery email template**: keep the redirect in the link (Supabase's default `{{ .ConfirmationURL }}` includes `redirect_to`). The link must land on `/auth/confirm?next=/admin/reset-password`.
7. **Test account**: create or confirm a staff user with no TOTP factor, then sign in at `/admin/login`. The first Admin is created by the backend script, not by public sign-up.

## Manual verification still required

- Real password sign-in against the development project, including a wrong password (audit row) and six failures (throttle).
- TOTP enrolment with an authenticator app, challenge on a later sign-in, and `POST /auth/session` succeeding.
- A token refresh after the one-hour JWT lifetime keeps the admin session alive through the proxy.
- A real invite email: valid, already accepted, `404`, `410` and a forced `503`/network failure.
- A real recovery email: request, open the link, set a new password, confirm `auth.password_reset`, then TOTP.
- Product decision/sign-off on the cookie wording difference above.
- Production-only checks: `Secure` cookie over HTTPS, `__Host-` admin cookie, proxy header (`X-Forwarded-For`) and no-store/referrer headers on token routes.
