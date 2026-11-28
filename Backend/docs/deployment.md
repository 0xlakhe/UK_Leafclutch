# Phase 1 deployment and operations

Status: gate 3 draft, 28 November 2026. FastAPI is self-hosted by the team for Phase 1; Supabase is managed by the team in London. Supabase Auth is the identity provider. The production host can change later without application code.

This document is the operations contract for the backend. It does not build the frontend. `Frontend/` and `Admin/` remain placeholders for the frontend team.

## 1. Topology

```mermaid
flowchart LR
    Browser[Browser] --> Next[Next.js public site and /admin BFF]
    Next -->|sign-in, TOTP, reset| Auth[Supabase Auth]
    Next -->|/api/v1 with Bearer JWT| API[Self-hosted FastAPI]
    API -->|JWKS, Admin API| Auth
    API --> DB[(Supabase Postgres, London)]
    API --> Storage[(Supabase Storage, London)]
    API --> Mail[Resend]
    API --> Turnstile[Cloudflare Turnstile verify]
    API --> Sentry[Sentry]
    Next --> Analytics[Plausible]
```

- The browser only reaches the Next.js origin. Next.js route handlers and server actions are the BFF; they call Supabase Auth and FastAPI.
- The BFF owns its own HttpOnly session cookie and keeps Supabase tokens server-side. It forwards the access token as `Authorization: Bearer` to FastAPI. FastAPI never sets a cookie and accepts no cookie-authenticated request.
- FastAPI is the only database client. It uses a privileged Supabase role; the Supabase Data API stays disabled.
- FastAPI runs as a container or a systemd-managed `uvicorn` process, plus one worker process for the email outbox and retention jobs.
- Supabase hosts Postgres, Auth and Storage in London (`eu-west-2`). One project per environment.
- Resend sends visitor confirmations, internal enquiry alerts and app-managed staff invites from the sending subdomain.
- Sentry and an uptime checker alert a named owner.

## 2. Self-hosted FastAPI contract

The host must provide:

- Linux with Docker, or Python 3.13+ and `uv`.
- A public HTTPS endpoint in the UK/London region, with a TLS certificate and reverse proxy (Caddy or Nginx).
- `/health` reachable by the uptime checker. `/health/ready` also checks the database with `SELECT 1` and returns `503 dependency_unavailable` (contract envelope) until it can query; use it for deploy gating and load-balancer health.
- A path-preserving reverse proxy so `/api/v1/*` arrives unchanged from the BFF.
- Forwarding of `Authorization`, `X-BFF-Secret`, `Origin` and the standard request headers. No cookie rewriting is needed because FastAPI sets none.
- Normal request timeouts (30 seconds is enough for Phase 1); request body limits compatible with the media upload flow.
- An outbound network path to Supabase (Postgres, Auth/JWKS and Admin API), Resend, Turnstile, Sentry and the Next.js revalidation endpoint.
- Environment variables or a secret manager; no secrets in the repository or image.
- A second process or scheduled job for the outbox and retention worker.
- Logs with request IDs and no personal data. The application writes one completion line per request (`request_id`, method, path without query, status, duration) and redacts the invite token path segment; run uvicorn with `--no-access-log` so its access log cannot add query strings or token-bearing paths.

Suggested process layout:

```text
api:      uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
worker:   uv run python -m app.workers.email_worker --interval 15
retention: uv run python -m app.workers.retention --once   # daily cron
migrate:  uv run alembic upgrade head   # run before starting the new API version
```

The email worker polls continuously or runs `--once` from cron; the retention job is a daily `--once` job. Both are separate from the API process.

## 3. Environments

| Environment | FastAPI | Postgres/Storage/Auth | Frontend | Keys and data |
|---|---|---|---|---|
| Development | local `uvicorn` | local Docker Postgres with an `auth.users` stub | local Next.js | test Supabase project or local Supabase; local data only |
| Staging | self-hosted staging | Supabase staging project | Vercel preview/staging | staging keys; seeded content |
| Production | self-hosted production | Supabase production project | Vercel production | production keys; real content |

Production data is never copied to development or previews. Each environment has its own Supabase project, Auth configuration, buckets, Resend key, Turnstile key, `BFF_SHARED_SECRET` and Sentry environment.

## 4. Supabase setup

### 4.1 Project and database

1. Create the project in London (`eu-west-2`) and store the database password.
2. Open **Project Settings → Database → Connection string** and copy the **session pooler** URI. Prefix the scheme with `postgresql+asyncpg://` for SQLAlchemy.
3. If using the transaction pooler on port 6543, append `?prepared_statement_cache_size=0`; use the session pooler or direct connection for Alembic DDL.
4. Put the URI in `DATABASE_URL`. The migration creates `citext`, all 27 application tables, guards, RLS and structural seeds, then adds the `public.users` profile foreign key to Supabase's `auth.users`.
5. Create Storage buckets: `site-media` (public; `file_size_limit` 10 MB; allowed MIME types `image/jpeg`, `image/png`, `image/webp`, `image/avif`) and `proof-evidence` (private; 20 MB; `application/pdf`). These bucket limits are the backstop for the signed upload URL. Put the project URL and secret key in `SUPABASE_URL` and `SUPABASE_SECRET_KEY`; never expose the secret key to the browser.
6. Disable the Supabase Data API for the application tables: **Integrations → Data API → Enable Data API off**. Auth and Storage keep working. RLS remains enabled deny-by-default; the FastAPI role is privileged.
7. Enable daily backups and point-in-time recovery if the plan supports it. Copy the media bucket to a second location. Supabase backups include the `auth` schema.

Do not run the local `auth.users` stub against Supabase. Supabase already owns that schema; Alembic only adds the `users.id → auth.users.id` foreign key. On a fresh local Docker volume the stub is loaded from `docker/init/01-supabase-auth-stub.sql`. On an existing volume, run:

```bash
./scripts/bootstrap_local_auth_stub.sh
```

The migration `9b7d2e4a6c1f` fails closed if a `public.users` row has no matching `auth.users` row. There are no production custom-auth users expected in Phase 1; if there are, create the Supabase identities first, then rerun the migration.

Apply migrations from the backend host or CI:

```bash
uv sync --frozen
uv run alembic upgrade head
```

Do not run the test suite against production or staging shared data. Tests use the local Docker Postgres.

### 4.2 Auth configuration

Use **Authentication** in the Supabase dashboard:

1. **Providers → Email**: keep email/password enabled, disable public **Enable sign ups**. Staff accounts are created only by the first-Admin script or invite acceptance through the Admin API.
2. **Providers → Email → Email OTP Expiration**: set `3600` seconds (one hour). Password-reset links use this value. Seven-day invites are app-managed in `public.invites`, not Supabase emails.
3. **Providers → Email → Password requirements**: set `password_min_length=12`. Supabase enforces the configured policy; its default is 6. Supabase hashes the password and the backend never stores it.
4. **Sessions**: `sessions_inactivity_timeout = 43200` (12 hours), `sessions_timebox = 604800` (7 days), `jwt_expiry = 3600` (one hour). Inactivity and time-box settings require the Pro plan. The timebox is effective at refresh plus up to one JWT lifetime, so it is not a hard 7-day cut-off. FastAPI also enforces the hard 12-hour idle boundary on `users.last_seen_at` and returns `401 session_idle` when it is absent or older than 12 hours; `/auth/session` initialises it on first sign-in.
5. **MFA**: TOTP is enabled. Do not promise recovery codes. An Admin resets a user's factors through the Admin API. FastAPI requires `aal2` for admin operations; the BFF only issues its admin session at `aal2`.
6. **Signing keys**: use asymmetric signing, ES256. Record the JWKS URL `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`, issuer `https://<ref>.supabase.co/auth/v1` and audience `authenticated`. Cache JWKS only within the documented rotation window.
7. **URL Configuration**: Site URL is `APP_BASE_URL`. Add exact redirect allow-list entries for the BFF routes `https://<site>/auth/confirm`, `https://<site>/admin/reset-password` and `https://<site>/admin/accept-invite`. An unlisted redirect falls back to Site URL; do not rely on wildcards in production. The route contract is in §4.4.
8. **SMTP**: use Resend as custom SMTP. Keep the auth sender and the transactional enquiry sender on the verified sending subdomain, with distinct local parts and suppression lists. Do not enable Supabase's own invite email.
9. **Rate limits**: review the built-in auth limits for sign-in, verification and email sending. The BFF adds its own throttling; FastAPI records failed attempts through `POST /auth/audit`.

### 4.3 First Admin, invites and auth events

Create the first Admin after migrating:

```bash
uv run python -m scripts.create_admin --email admin@example.org --name "Admin name"
```

The script prompts for the password twice (minimum 12 characters), calls `POST /auth/v1/admin/users` with `email_confirm: true`, then inserts the `public.users` profile with role `Admin`. If the profile insert fails, it removes the new Supabase user. It never handles TOTP secrets.

Invites are application-managed:

- `POST /api/v1/admin/users/invites` creates a row in `public.invites` with `name`, `email`, `role`, a hashed seven-day token and the inviting Admin.
- `GET /api/v1/admin/users/invites` lists app-managed invites by derived status (`pending`, `accepted`, `expired`, `revoked`), with `q` and cursor pagination; it never returns the token hash.
- The invite email is queued in `email_outbox` and sent by the Resend worker. The link is `{APP_BASE_URL}/admin/accept-invite?token=<raw token>`; only the token hash is stored. Supabase's invite email is not used.
- `GET /api/v1/auth/invites/{token}` validates the invite. `POST /api/v1/auth/invites/accept` creates the confirmed Supabase user through `POST /admin/users`, inserts the profile with the invite's name and role, and marks the invite accepted.
- Resending reuses an unexpired invite. An expired invite is revoked and replaced rather than extending beyond the seven-day database check.

Auth audit:

- On a failed sign-in, the BFF calls `POST /api/v1/auth/audit` with `X-BFF-Secret` and `{event: "sign_in_failed", email_hash, ip, user_agent}`. `email_hash` is the SHA-256 hex of the trimmed, lowercased email; raw email addresses never reach the audit log.
- Failed-login throttle: the BFF allows 5 failed attempts per 15 minutes per email+IP, then applies a 15-minute backoff/lock. Supabase's built-in sign-in and verification limits also apply. There is no FastAPI lock table; every failure is audited through `/auth/audit` with the email hash. This implements PRD AD-10.
- On a successful sign-in, the BFF calls `POST /api/v1/auth/session` with the Bearer token. FastAPI updates `last_sign_in_at`, initialises or updates `last_seen_at`, records `mfa_enrolled_at` on the first `aal2` request, and writes `auth.sign_in`.
- Sign-out and self-service password reset are BFF-only. The BFF records `auth.sign_out` and `auth.password_reset` through `POST /api/v1/auth/audit` with `X-BFF-Secret`; Admin password resets and factor resets are audited by FastAPI.
- Disabling a user sets `public.users.disabled_at`, bans the Supabase user and deletes their `auth.sessions` rows. Enabling removes the ban and clears `disabled_at`. There is no admin sign-out-all API.

### 4.4 BFF handoff

The Next.js BFF is the only browser-facing auth boundary. It owns sign-in, TOTP, password reset, invite acceptance and its own session cookie; FastAPI only verifies a Bearer JWT. This section is the handoff contract for the frontend team and matches `docs/api.md` §1–§3.

#### 4.4.1 BFF environment

These values live in the Next.js server environment, never in the backend runtime and never in the browser bundle.

| Variable | Secret | Value | Notes |
|---|---|---|---|
| `SUPABASE_URL` | No | `https://<project-ref>.supabase.co` | Server-only Supabase Auth client. |
| `SUPABASE_PUBLISHABLE_KEY` | No | Supabase publishable key | Sent server-side only. Never prefix it `NEXT_PUBLIC_`; no Supabase client is created in the browser. |
| `BFF_SHARED_SECRET` | Yes | Same value as the backend's `BFF_SHARED_SECRET` | Only for `POST /api/v1/auth/audit` as `X-BFF-Secret`. Never in browser code, URLs or logs. |
| `API_ORIGIN` | No | FastAPI origin, e.g. `https://api.leafclutch.co.uk` | Server-side only. The BFF preserves the `/api/v1/...` path. |

The backend's `SUPABASE_SECRET_KEY` is never given to the BFF or the browser. The BFF does not need it: creating staff users and removing TOTP factors happen in FastAPI through the Admin API.

#### 4.4.2 Cookie and token ownership

- The BFF sets one host-only session cookie: `HttpOnly; Secure; SameSite=Lax; Path=/`, using the `__Host-` prefix where practical. It contains an opaque session identifier, never a Supabase access or refresh token. Keep Supabase tokens server-side and refresh them there.
- Set the cookie `Max-Age` no longer than the Supabase session and align it with `session.idle_expires_at` from `/auth/session` or `/auth/me`; FastAPI's 12-hour `last_seen_at` boundary is authoritative. Clear the cookie on sign-out, on `401 invalid_token`, on `401 session_idle` and when the profile is disabled.
- FastAPI sets no cookie and accepts no cookie-authenticated request. It ignores `Cookie`; the Bearer token is the only authentication material. Do not forward browser cookies to FastAPI.
- CSRF is the BFF's responsibility for its own same-origin form posts: same-origin `Origin`/`Referer` checks, `SameSite`, and a per-session token where the framework does not already provide one. FastAPI has no CSRF token, CSRF header or CSRF endpoint.
- The BFF issues an admin session only after Supabase reports `aal2`. An `aal1` session may complete sign-in and TOTP enrolment but must not reach admin pages.

#### 4.4.3 Bearer pass-through

- The BFF calls `API_ORIGIN + /api/v1/...` server-to-server with `Authorization: Bearer <supabase access token>` and forwards no browser cookies. CORS is unnecessary and credentialed CORS must never be enabled.
- Forward `X-BFF-Secret` only on `POST /api/v1/auth/audit`; do not send it on ordinary user requests.
- Log the response `X-Request-ID` with the user-visible error. FastAPI returns it in the error envelope; a `500` shows the id to support, never the exception.
- Use a short server-side timeout (30 seconds is enough for Phase 1). Do not automatically retry non-idempotent writes; retry a `503` only after a short backoff and only when the user action is safe to repeat.

#### 4.4.4 Error codes the BFF handles

| HTTP | Code | BFF behaviour |
|---|---|---|
| 401 | `invalid_token` | Clear the session cookie, redirect to the BFF sign-in route with an expired-session reason. |
| 401 | `session_idle` | Clear the session cookie, redirect to sign-in explaining the 12-hour inactivity limit. |
| 401 | `unauthorized` | Usually a BFF secret or configuration fault; show a generic error and alert. Never retry with a different secret. |
| 403 | `forbidden` | Show the no-access page. Do not reveal whether the id exists. |
| 403 | `mfa_required` | Redirect to the TOTP challenge or enrolment page; an `aal1` cookie is not an admin session. |
| 404 | `not_found` | Show not-found; public drafts and unknown invites use the same code. |
| 409 | `email_conflict`, `invalid_state`, `version_conflict`, `approval_required`, `approval_expired`, `privacy_unavailable`, `privacy_notice_changed`, `category_in_use`, `last_admin`, `media_in_use` | Show the message; reload the form or list where the code says the state changed. |
| 410 | `not_found` | Invite expired or revoked: show the invite-expired page and offer a new invite to an Admin. |
| 422 | `validation_error` | Map `error.fields` onto the form; show all field errors together. |
| 429 | `rate_limited` | Honour `Retry-After`; disable resubmission until then. |
| 503 | `dependency_unavailable` | Retry once after a short backoff, then show a generic unavailable message. For enquiries, use `details.fallback_email` when present. |
| 500 | `internal_error` | Generic error page with the request id. Never surface the exception, SQL or stack trace. |

#### 4.4.5 Redirect routes

Configure these exact Supabase redirect URLs per environment; no wildcards in production.

| Route | Purpose | Contract |
|---|---|---|
| `/auth/confirm` | Supabase email confirmation and email-change callback. | Exchange the verification code server-side, then redirect to sign-in or the admin landing page. Public, `no-store`, no tokens rendered. |
| `/admin/reset-password` | Recovery callback and password form. | Exchange the recovery code server-side, set the new password through Supabase (minimum 12 characters), require TOTP, then call `POST /api/v1/auth/session`. |
| `/admin/accept-invite` | Staff invite landing and password form. | Read `token` from the query string once, call `GET /api/v1/auth/invites/{token}` server-side, then `POST /api/v1/auth/invites/accept` with `{token, password}`. On success sign in through Supabase, force TOTP enrolment, reach `aal2` and call `POST /api/v1/auth/session` before setting the admin cookie. |

Invite acceptance details:

- The API returns `200` with `accepted_at` set for an already accepted invite; the BFF shows "already accepted" and sends the user to sign-in instead of accepting again.
- `404` means the token is unknown; `410` means it is expired or revoked. Both clear the token from the URL.
- The BFF never sends the invite token or password to FastAPI after acceptance, never stores either, and never puts the password in logs or analytics.
- If TOTP enrolment is abandoned, the user may sign in later and enrol then; an `aal1` session cannot open admin pages.

#### 4.4.6 Link shapes and log redaction

Invite link, produced by FastAPI from `APP_BASE_URL`:

```text
https://<site>/admin/accept-invite?token=<raw-invite-token>
```

Recovery link, produced by Supabase `generate_link` and queued by FastAPI with `redirect_to` set:

```text
https://<project-ref>.supabase.co/auth/v1/verify?token=<token-hash>&type=recovery&redirect_to=https%3A%2F%2F<site>%2Fadmin%2Freset-password
```

After verification Supabase redirects to `/admin/reset-password`. Depending on the configured flow the redirect carries either `?code=` (PKCE) or `#access_token=...&refresh_token=...&type=recovery` (implicit). Exchange it server-side where possible; if the implicit fragment is used, a minimal same-origin page hands the fragment to a BFF route and immediately clears it. Do not store the token in `localStorage`, `sessionStorage`, cookies or client state.

Confirmation link shape:

```text
https://<project-ref>.supabase.co/auth/v1/verify?token=<token-hash>&type=signup&redirect_to=https%3A%2F%2F<site>%2Fauth%2Fconfirm
```

Redaction requirements, for the BFF and everything in front of it:

- Access logs, CDN logs, proxy logs and error trackers must log the pathname only for `/admin/accept-invite`, `/admin/reset-password` and `/auth/confirm`; never `$request_uri`, `$args`, `Referer`, full URLs or request bodies. Exclude query strings and fragment hand-offs on those routes.
- FastAPI logs `/api/v1/auth/invites/{token}` as `{token}` in its completion line and never logs query strings, headers or bodies. Run uvicorn with `--no-access-log`; if a proxy access log is required, redact these routes or omit their query strings.
- Serve token routes with `Cache-Control: no-store` and `Referrer-Policy: no-referrer`; no analytics, session replay or third-party scripts before the token is removed from the URL. Remove it with `history.replaceState` after the server has read it.
- `email_outbox.text_body` holds the raw invite or recovery link until the worker sends it. Treat outbox rows as secrets: never dump them to logs, error reports or support tickets, and keep database access restricted.
- The invite token is stored only as a SHA-256 hash and expires in seven days. The recovery link is single-use and short-lived. Neither is ever returned by an API response.

#### 4.4.7 Explicit exclusions

There is no `NEXT_PUBLIC_` Supabase key, browser Supabase client or browser database credential. FastAPI exposes no login, logout, session-cookie, CSRF, MFA-verify or password-reset/change endpoint; those live in the BFF and Supabase Auth. Do not add one to make a frontend flow easier.

## 5. Configuration inventory

`Backend/.env.example` is the template. Secrets are supplied by the host environment or a secret manager. Frontend variables are not backend variables.

| Variable | Secret | Needed | Source |
|---|---|---|---|
| `APP_ENV` | No | Now | `development`, `staging` or `production`. |
| `APP_BASE_URL` | No | Now | Public site origin, e.g. `https://leafclutch.co.uk`. |
| `DATABASE_URL` | Yes | Now | Supabase session-pooler URI, `postgresql+asyncpg://...`. |
| `SUPABASE_URL` | No | Now | Supabase project URL. |
| `SUPABASE_SECRET_KEY` | Yes | Now | Admin API and server-only operations; never in the browser. |
| `SUPABASE_JWKS_URL` | No | Now | `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`. |
| `SUPABASE_JWT_ISSUER` | No | Now | `https://<ref>.supabase.co/auth/v1`. |
| `SUPABASE_JWT_AUDIENCE` | No | Now | `authenticated`. |
| `SUPABASE_PUBLISHABLE_KEY` | No | BFF now | BFF-only server-side Supabase Auth key; not read by FastAPI and never prefixed `NEXT_PUBLIC_`. |
| `API_ORIGIN` | No | BFF now | FastAPI origin the BFF calls, e.g. `https://api.leafclutch.co.uk`; BFF-only, not read by FastAPI. |
| `BFF_SHARED_SECRET` | Yes | Now | Shared with the Next.js BFF for `POST /auth/audit`. |
| `SUPABASE_PUBLIC_BUCKET` | No | Media slice | `site-media`. |
| `SUPABASE_PRIVATE_BUCKET` | No | Media slice | `proof-evidence`. |
| `MEDIA_PUBLIC_MAX_BYTES` | No | Media slice | `10485760` (10 MB); mirror it on the bucket. |
| `MEDIA_PRIVATE_MAX_BYTES` | No | Media slice | `20971520` (20 MB); mirror it on the bucket. |
| `RESEND_API_KEY` | Yes | Enquiry slice | Resend dashboard. A Resend API key is also the Supabase SMTP password; a dedicated sending key is fine. |
| `EMAIL_FROM` | No | Enquiry slice | Sending-subdomain address. |
| `EMAIL_REPLY_TO` | No | Enquiry slice | `hello@` mailbox. |
| `ENQUIRY_NOTIFY_EMAIL` | No | Enquiry slice | Internal alert mailbox; falls back to `EMAIL_REPLY_TO`. |
| `ENQUIRY_FALLBACK_EMAIL` | No | Enquiry slice | Direct email shown in `503` responses; falls back to `EMAIL_REPLY_TO`. |
| `TURNSTILE_SECRET_KEY` | Yes | Enquiry slice | Cloudflare Turnstile. |
| `SENTRY_DSN` | Yes | Observability | Sentry project DSN. Empty is a safe no-op. |
| `SENTRY_ENVIRONMENT` | No | Observability | `development`, `staging` or `production`; must match the Sentry project environment. |
| `NEXT_REVALIDATE_URL` | No | Publish slice | Frontend revalidation route. |
| `REVALIDATE_SECRET` | Yes | Publish slice | Shared with the frontend team. |

The frontend BFF uses server-only `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`; the browser never receives a Supabase key or client. These values are not added to the backend runtime environment and there is no `NEXT_PUBLIC_` Supabase key. The backend stores no password hashes, TOTP secrets or encryption keys.

## 6. Release and rollback

1. Run CI: lint, type-check, pytest, `alembic check`, OpenAPI validator, contract test.
2. Take or confirm a database backup before a production migration.
3. Confirm every `public.users` row has a matching `auth.users` row before applying `9b7d2e4a6c1f`.
4. Run `uv run alembic upgrade head` against the target environment.
5. Deploy the new API image/process; wait for `/health` and `/health/ready` before sending traffic.
6. Run smoke checks: health, public site, BFF sign-in with TOTP, `GET /auth/me`, one Admin-only request.
7. Keep the previous image/process available for an application rollback. Migrations are forward-only in Phase 1; a bad migration is restored from backup.

Migrations are committed revisions. Never edit an applied migration; add a new revision. Do not downgrade a production database to recreate the removed custom-auth tables.

## 7. Worker and email retries

The worker polls `email_outbox` with `FOR UPDATE SKIP LOCKED`, sends through Resend, records attempts and backs off on failure. Run it as `uv run python -m app.workers.email_worker --interval 15`, or `--once` from cron. The daily retention job, `uv run python -m app.workers.retention --once`, hard-deletes enquiries older than 24 months, audit rows older than 12 months under the transaction-local `leafclutch.audit_retention = 'on'` exception, and delivered `staff_invite`/`staff_password_reset` outbox rows older than 24 hours. Recent sent rows, pending rows and failed rows stay intact. The pass is idempotent, logs counts only and exits non-zero on an unhandled failure. A failed email, retention pass or backup alerts the named owner.

The worker must run as a separate process, not inside a web request. If the host cannot run a second process, use a scheduled container/job that exits after one drain. The deployment is incomplete until the worker runs.

Enquiry rate limiting is an in-process fixed window in Phase 1. It is per API process and is not durable, so a multi-worker API needs Cloudflare edge limiting plus a durable store before launch; D-RATE-LIMIT remains open. The limiter never persists the visitor IP.

Staff invites are outbox rows like enquiry mail. A failed invite send is retried; the Admin can resend an unexpired invite. The worker never writes the raw invite token to logs.

## 8. Backups, restore and monitoring

- Supabase daily backups; point-in-time recovery where available. The `auth` schema is part of the backup.
- Media bucket copied to a second location.
- Target: lose at most 24 hours and restore within 4 hours.
- Restore a production backup to staging before launch and after material changes; record the result.
- Logs carry request IDs and status but never enquiry contents, note bodies, passwords, email hashes, TOTP secrets, tokens, recovery codes or the BFF shared secret.

### 8.1 Error tracking (Sentry)

The API calls `init_sentry()` when the process imports `app.main`; both workers call it from `main()`. It reads `SENTRY_DSN` and `SENTRY_ENVIRONMENT`.

- An empty or unset `SENTRY_DSN` is a safe no-op: no client is initialised and no helper contacts Sentry. Tests and local development run this way.
- `SENTRY_ENVIRONMENT` is `development`, `staging` or `production`. Each environment has its own DSN or its own Sentry environment; production events never share an environment with staging.
- `send_default_pii` is off, request bodies are never attached (`max_request_body_size="never"`), local variables are off and default integrations are limited to FastAPI. The `before_send` hook removes request headers, cookies, query strings and bodies; keeps only the user id; strips tokens, emails, messages, note bodies and other sensitive keys from extras and contexts; redacts the raw invite-token path; and masks email addresses, bearer tokens and `key=value` secrets in remaining strings.
- The API reports unhandled exceptions with the `X-Request-ID` as a tag. The email worker reports a permanent outbox failure with the outbox id, kind and exception type only, never the recipient or message body; worker fatal errors are reported the same safe way.
- No event is sent for a handled `APIError`, a validation failure, a retry, or a startup with no DSN.

The production Sentry project, DSN in the secret manager, issue alert rule and named alert owner are human setup actions. Until they are done, the API and workers log safely without error tracking.

### 8.2 Uptime checks and alert owner

- The uptime checker calls `GET /health` every 60 seconds from two regions and alerts after two consecutive failures. `GET /health` is unauthenticated and returns `{"status":"ok"}`.
- `GET /health/ready` runs `SELECT 1` through the application database session and returns `503 dependency_unavailable` when the database is unavailable. Probe it every five minutes and use it as the deploy gate and load-balancer health check.
- Alerts go to the backend on-call rota; the initial named owner is the backend lead and is recorded in the runbook before launch. Sentry issue assignment and uptime alerts use the same owner. A database, Resend, Supabase or worker failure that does not trip the HTTP checks is caught by the Sentry issue rule and the retention/email worker exit status.
- The uptime monitor, alert destination and production DSN are created by a human in the provider dashboard; they are not application code. The checker must not send query strings, headers or tokens, and must not probe authenticated routes.

## 9. DNS, TLS and email

- Cloudflare DNS and DNSSEC for the approved domain.
- HTTPS and HSTS on the site and API endpoints.
- Resend sending subdomain with SPF, DKIM and DMARC; one SPF record per hostname.
- Supabase Auth SMTP uses the verified Resend sending domain; password-reset and confirmation templates point at the BFF redirect routes.
- Workspace mailboxes for `hello@` and website alerts; the website never sends from the primary mailbox domain.

## 10. Setup sequence

1. Create the Supabase London project; record the project ref, database password and session-pooler URI.
2. Create the `site-media` public and `proof-evidence` private buckets; disable the Data API.
3. Configure Auth: public sign-ups off, SMTP through Resend, `mailer_otp_exp=3600`, `password_min_length=12`, sessions `43200`/`604800`, `jwt_expiry=3600`, ES256 signing keys, Site URL and exact redirects.
4. Create the self-hosted FastAPI host; install Docker or Python/uv; open HTTPS.
5. Write `Backend/.env` from `.env.example` with `APP_ENV`, `APP_BASE_URL`, `DATABASE_URL`, the Supabase Auth values (`SUPABASE_URL`, `SUPABASE_SECRET_KEY`, JWKS and issuer) and `BFF_SHARED_SECRET`.
6. Run `uv sync --frozen`, `uv run alembic upgrade head` and check `/health` and `/health/ready`.
7. Create the first Admin; sign in through the BFF and enrol TOTP.
8. Start the API and worker under systemd or Docker; confirm `/health` and `/health/ready`.
9. Add Resend, Turnstile, Sentry and Storage values when their slices begin; set `SENTRY_ENVIRONMENT` to `staging` or `production` alongside the DSN.
10. Ask the frontend team to configure the BFF from §4.4: set `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `BFF_SHARED_SECRET` and `API_ORIGIN`, add the three redirect routes to Supabase, and verify `Authorization` pass-through and token redaction.
11. Run a backup/restore to staging before launch.

## 11. Open items

| Item | Owner | Needed before |
|---|---|---|
| Self-hosted server, region and TLS | Team | Staging deploy |
| Domain and Cloudflare DNS | Team | Staging HTTPS |
| Supabase dev/staging/prod projects, Auth config and buckets | Team | Staging deploy |
| BFF implementation of `/auth/confirm`, `/admin/reset-password` and `/admin/accept-invite`, plus the exact Supabase allow-list per environment | Frontend team / Team | Auth smoke test |
| Confirm Admin API `POST /admin/users` still works with public sign-ups disabled | Team | First Admin/invite smoke test |
| Resend domain verification, SMTP credentials and keys | Team | Enquiry slice |
| Turnstile keys | Team | Enquiry slice |
| Sentry project, DSN, issue alert rule and uptime monitor | Backend lead | Staging deploy |
| CI runner and deploy secrets | Team | First deploy |
| Backup/PITR plan and restore test | Team | Launch |
| Named owners for content, enquiries, privacy and alerts | Management | Launch |
