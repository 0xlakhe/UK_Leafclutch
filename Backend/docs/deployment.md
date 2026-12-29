# Phase 1 deployment and operations

Status: Phase 1 operations runbook, 28 November 2026. FastAPI is self-hosted by the team for Phase 1. Staging and production Supabase are London (`eu-west-2`); the development project is in Singapore by explicit decision (P0.5) and is not a staging or production substitute. Supabase Auth is the identity provider. The production host can change later without application code. Nothing is deployed yet: §10 is the production sequence and its human and infrastructure steps are open. No backup, restore, deployment or alert is claimed as tested here unless the evidence table in §8.3 or §10.12 is filled.

This document is the operations contract for the backend. It does not build the frontend. `Frontend/` and `Admin/` remain placeholders for the frontend team.

Markers used below:

- **[CODE]** implemented in this repository and tested locally.
- **[HUMAN]** a dashboard, console or account action a person performs in a provider.
- **[INFRA]** a host, DNS, TLS, secret-manager or monitoring action.
- **[VERIFY]** evidence must be recorded; the step is not complete until it is.

The companion security review, with findings, launch blockers and accepted risks, is `docs/security-review.md`.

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

| Environment | FastAPI                | Postgres/Storage/Auth                             | Frontend               | Keys and data                                            |
| ----------- | ---------------------- | ------------------------------------------------- | ---------------------- | -------------------------------------------------------- |
| Development | local `uvicorn`      | local Docker Postgres with an `auth.users` stub, or the Singapore development Supabase project | local Next.js          | test keys; test data only; never production data |
| Staging     | self-hosted staging    | London Supabase staging project (`eu-west-2`)      | Vercel preview/staging | staging keys; seeded or restored test content            |
| Production  | self-hosted production | London Supabase production project (`eu-west-2`)   | Vercel production      | production keys; real content                            |

Development is the Singapore Supabase project (decision recorded in `docs/plan.md` P0.5). It is for development and integration experiments only. It holds no production data, is not part of the backup and restore evidence, and must not be pointed at a production database or given production secrets. Staging and production are separate London projects with their own Auth configuration, buckets, Resend key, Turnstile key, `BFF_SHARED_SECRET` and Sentry environment. A restore rehearsal targets staging or a temporary London project, never development.

Production data is never copied to development or previews. A staging restore may temporarily contain production data for verification; restrict dashboard and API access, never copy it onward, and delete the restored project when the rehearsal is finished (§8.2).

## 4. Supabase setup

### 4.1 Project and database

1. Create the project in London (`eu-west-2`) and store the database password.
2. Open **Project Settings → Database → Connection string** and copy the **session pooler** URI. Prefix the scheme with `postgresql+asyncpg://` for SQLAlchemy.
3. If using the transaction pooler on port 6543, append `?prepared_statement_cache_size=0`; use the session pooler or direct connection for Alembic DDL.
4. Put the **admin/owner** URI in `MIGRATION_DATABASE_URL`. Alembic uses it for DDL; the running API never does. The migration creates `citext`, all 27 application tables, guards, RLS and structural seeds, then adds the `public.users` profile foreign key to Supabase's `auth.users`.
5. After the first `alembic upgrade head`, create the runtime role and put its pooler URI in `DATABASE_URL`. The API, email worker and retention job use `DATABASE_URL`; only migrations use `MIGRATION_DATABASE_URL`. If `MIGRATION_DATABASE_URL` is unset, Alembic falls back to `DATABASE_URL`; use that fallback for local Docker, not for a deployed environment. Create or rotate the role as the migration role:

   ```bash
   ADMIN_PSQL_URL="${MIGRATION_DATABASE_URL/postgresql+asyncpg/postgresql}"
   read -rsp 'Runtime database password: ' RUNTIME_DB_PASSWORD; echo
   psql "$ADMIN_PSQL_URL" --set=ON_ERROR_STOP=1 \
     --set=runtime_password="$RUNTIME_DB_PASSWORD" \
     --file=scripts/create_runtime_role.sql
   unset RUNTIME_DB_PASSWORD ADMIN_PSQL_URL
   ```

   The runtime role is `leafclutch_api`: `LOGIN`, `BYPASSRLS`, no superuser/CREATEDB/CREATEROLE/REPLICATION, `CONNECT`, `USAGE` on `public` (no `auth` access), `SELECT`/`INSERT`/`UPDATE`/`DELETE` on `public` tables, `USAGE`/`SELECT` on `public` sequences, and `EXECUTE` on `public.revoke_user_sessions(uuid)`, the `SECURITY DEFINER` function that deletes a disabled user's `auth.sessions` rows as the migration role. It cannot run persistent DDL and cannot read `auth.users` or any other `auth` table. Exact grants and the verification queries are in `docs/schema.md` "Supabase and RLS setup". Never commit the runtime password.

   `psql` needs a libpq URI: strip `+asyncpg` (and `?prepared_statement_cache_size=0` if present) from the SQLAlchemy URL.

   **Hosted Supabase:** the `auth` schema is owned by `supabase_admin`; `postgres` has `USAGE` without grant option, so the runtime role gets no `auth` grant. Revision `b4e7c2a9d1f5` adds `public.revoke_user_sessions(uuid)`, which performs the session delete as the migration role; the script grants only `EXECUTE` and fails closed if that grant is missing or the role has any `auth` table privilege. This resolves the old auth-schema blocker, but staging and production must still run the migration, create and verify the role, and exercise a disable. `docs/schema.md` records the function and the verification.
6. Create Storage buckets: `site-media` (public; `file_size_limit` 10 MB; allowed MIME types `image/jpeg`, `image/png`, `image/webp`, `image/avif`) and `proof-evidence` (private; 20 MB; `application/pdf`). These bucket limits are the backstop for the signed upload URL. Confirm the private bucket has no anon/authenticated read or list policy and that both buckets restrict the allowed MIME types; a public bucket is readable by anyone who knows the object URL. Add a CORS rule for the site origin on `PUT` with `content-type` and `x-upsert` so the browser can use the signed upload URL. Put the project URL and secret key in `SUPABASE_URL` and `SUPABASE_SECRET_KEY`; `SUPABASE_URL` must be the `https://<ref>.supabase.co` project URL so public media URLs are absolute. Never expose the secret key to the browser.
7. Disable the Supabase Data API for the application tables: **Integrations → Data API → Enable Data API off**. Auth and Storage keep working. RLS remains enabled deny-by-default; the runtime role has `BYPASSRLS` but no DDL. Verify with the publishable key that the Data API is unreachable; RLS is the backstop, not the only control.
8. Enable the backup policy in §8.1: daily backups on a paid plan, or PITR instead of daily backups; copy both media buckets to a second location; record the settings and owner. Supabase database backups include the `auth` schema but not Storage objects.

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
9. **Rate limits**: review the built-in auth limits for sign-in, verification and email sending. The BFF adds its own throttling; FastAPI records failed attempts through `POST /auth/audit` and does not rate-limit that endpoint or admin mutations itself. The Phase 1 edge rules are in §9 and §10.7.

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
- Disabling a user sets `public.users.disabled_at`, bans the Supabase user and calls `public.revoke_user_sessions(uuid)` to delete their `auth.sessions` rows. Enabling removes the ban and clears `disabled_at`. There is no admin sign-out-all API.
- An Admin can change a staff display name through `PATCH /api/v1/admin/users/{id}`. The name is trimmed, 1–200 characters and rejects ASCII control characters; the change is audited as `user.name_change` with metadata only, never the old or new name.

### 4.4 BFF handoff

The Next.js BFF is the only browser-facing auth boundary. It owns sign-in, TOTP, password reset, invite acceptance and its own session cookie; FastAPI only verifies a Bearer JWT. This section is the handoff contract for the frontend team and matches `docs/api.md` §1–§3.

#### 4.4.1 BFF environment

These values live in the Next.js server environment, never in the backend runtime and never in the browser bundle.

| Variable                     | Secret | Value                                                 | Notes                                                                                                  |
| ---------------------------- | ------ | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `SUPABASE_URL`             | No     | `https://<project-ref>.supabase.co`                 | Server-only Supabase Auth client.                                                                      |
| `SUPABASE_PUBLISHABLE_KEY` | No     | Supabase publishable key                              | Sent server-side only. Never prefix it `NEXT_PUBLIC_`; no Supabase client is created in the browser. |
| `BFF_SHARED_SECRET`        | Yes    | Same value as the backend's `BFF_SHARED_SECRET`     | `X-BFF-Secret` on `POST /api/v1/auth/audit` and `POST /api/v1/public/enquiries` only. Never in browser code, URLs or logs. |
| `API_ORIGIN`               | No     | FastAPI origin, e.g. `https://api.leafclutch.co.uk` | Server-side only. The BFF preserves the `/api/v1/...` path.                                          |

The backend's `SUPABASE_SECRET_KEY` is never given to the BFF or the browser. The BFF does not need it: creating staff users and removing TOTP factors happen in FastAPI through the Admin API.

#### 4.4.2 Cookie and token ownership

- The BFF sets two host-only cookie sets, both `HttpOnly; Secure; SameSite=Lax; Path=/`, no `Domain`, and `__Host-` where practical. One is the Supabase session cookie managed by `@supabase/ssr`; it carries the Supabase access and refresh tokens and is the source for token refresh and Bearer forwarding. The other is a signed admin-session cookie containing only `{sub, aal, exp}`, with no Supabase token. Raw tokens are never exposed to browser JavaScript, client components, HTML or `localStorage`; they are held in an HttpOnly browser cookie rather than a separate server-side session store. A dedicated server-side store is future hardening.
- Set the admin cookie `Max-Age` to `session.idle_expires_at` from `/auth/session` or `/auth/me`; FastAPI's 12-hour `last_seen_at` boundary remains authoritative. Clear both cookie sets on sign-out, on `401 invalid_token`, on `401 session_idle` and when the profile is disabled.
- FastAPI sets no cookie and accepts no cookie-authenticated request. It ignores `Cookie`; the Bearer token is the only authentication material. Do not forward browser cookies to FastAPI.
- CSRF is the BFF's responsibility for its own same-origin form posts: same-origin `Origin`/`Referer` checks, `SameSite`, and a per-session token where the framework does not already provide one. FastAPI has no CSRF token, CSRF header or CSRF endpoint.
- The BFF issues an admin session only after Supabase reports `aal2`. An `aal1` session may complete sign-in and TOTP enrolment but must not reach admin pages.

#### 4.4.3 Bearer pass-through

- The BFF calls `API_ORIGIN + /api/v1/...` server-to-server with `Authorization: Bearer <supabase access token>` and forwards no browser cookies. CORS is unnecessary and credentialed CORS must never be enabled.
- Forward `X-BFF-Secret` only on `POST /api/v1/auth/audit` and `POST /api/v1/public/enquiries`; do not send it on any other ordinary user request.
- On `POST /api/v1/public/enquiries`, read the visitor IP from Cloudflare's `CF-Connecting-IP` at the BFF's own edge, validate it server-side, discard any browser-supplied `X-Client-IP`, and send the canonical address in `X-Client-IP` together with `X-BFF-Secret`. Never forward arbitrary browser headers to FastAPI. FastAPI uses the value for the enquiry limiter only and never stores, logs or audits it.
- Log the response `X-Request-ID` with the user-visible error. FastAPI returns it in the error envelope; a `500` shows the id to support, never the exception.
- Use a short server-side timeout (30 seconds is enough for Phase 1). Do not automatically retry non-idempotent writes; retry a `503` only after a short backoff and only when the user action is safe to repeat.

#### 4.4.4 Error codes the BFF handles

| HTTP | Code                                                                                                                                                                                                                 | BFF behaviour                                                                                                                          |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| 401  | `invalid_token`                                                                                                                                                                                                    | Clear the session cookie, redirect to the BFF sign-in route with an expired-session reason.                                            |
| 401  | `session_idle`                                                                                                                                                                                                     | Clear the session cookie, redirect to sign-in explaining the 12-hour inactivity limit.                                                 |
| 401  | `unauthorized`                                                                                                                                                                                                     | Usually a BFF secret or configuration fault; show a generic error and alert. Never retry with a different secret.                      |
| 403  | `forbidden`                                                                                                                                                                                                        | Show the no-access page. Do not reveal whether the id exists.                                                                          |
| 403  | `mfa_required`                                                                                                                                                                                                     | Redirect to the TOTP challenge or enrolment page; an `aal1` cookie is not an admin session.                                          |
| 404  | `not_found`                                                                                                                                                                                                        | Show not-found; public drafts and unknown invites use the same code.                                                                   |
| 409  | `email_conflict`, `invalid_state`, `version_conflict`, `approval_required`, `approval_expired`, `privacy_unavailable`, `privacy_notice_changed`, `category_in_use`, `last_admin`, `media_in_use` | Show the message; reload the form or list where the code says the state changed.                                                       |
| 410  | `not_found`                                                                                                                                                                                                        | Invite expired or revoked: show the invite-expired page and offer a new invite to an Admin.                                            |
| 422  | `validation_error`                                                                                                                                                                                                 | Map `error.fields` onto the form; show all field errors together.                                                                    |
| 429  | `rate_limited`                                                                                                                                                                                                     | Honour `Retry-After`; disable resubmission until then.                                                                               |
| 503  | `dependency_unavailable`                                                                                                                                                                                           | Retry once after a short backoff, then show a generic unavailable message. For enquiries, use `details.fallback_email` when present. |
| 500  | `internal_error`                                                                                                                                                                                                   | Generic error page with the request id. Never surface the exception, SQL or stack trace.                                               |

#### 4.4.5 Redirect routes

Configure these exact Supabase redirect URLs per environment; no wildcards in production.

| Route                     | Purpose                                                | Contract                                                                                                                                                                                                                                                                                                                  |
| ------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/auth/confirm`         | Supabase email confirmation and email-change callback. | Exchange the verification code server-side, then redirect to sign-in or the admin landing page. Public, `no-store`, no tokens rendered.                                                                                                                                                                                 |
| `/admin/reset-password` | Recovery callback and password form.                   | Exchange the recovery code server-side, set the new password through Supabase (minimum 12 characters), require TOTP, then call `POST /api/v1/auth/session`.                                                                                                                                                             |
| `/admin/accept-invite`  | Staff invite landing and password form.                | Read `token` from the query string once, call `GET /api/v1/auth/invites/{token}` server-side, then `POST /api/v1/auth/invites/accept` with `{token, password}`. On success sign in through Supabase, force TOTP enrolment, reach `aal2` and call `POST /api/v1/auth/session` before setting the admin cookie. |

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
- FastAPI logs any `/api/v1/auth/invites/` path except the exact `/accept` route as `{token}` in its completion line, including trailing-slash and extra-segment forms. It never logs query strings, headers or bodies. Run uvicorn with `--no-access-log`; if a proxy access log is required, redact these routes or omit their query strings.
- Serve token routes with `Cache-Control: no-store` and `Referrer-Policy: no-referrer`; no analytics, session replay or third-party scripts before the token is removed from the URL. Remove it with `history.replaceState` after the server has read it.
- `email_outbox.text_body` holds the raw invite or recovery link until the worker sends it. Delivered staff rows are purged after 24 hours and permanently failed staff rows after seven days, but any row still present is a secret: never dump outbox rows to logs, error reports or support tickets, and keep database access restricted.
- The invite token is stored only as a SHA-256 hash and expires in seven days. The recovery link is single-use and short-lived. Neither is ever returned by an API response.

#### 4.4.7 Explicit exclusions

There is no `NEXT_PUBLIC_` Supabase key, browser Supabase client or browser database credential. FastAPI exposes no login, logout, session-cookie, CSRF, MFA-verify or password-reset/change endpoint; those live in the BFF and Supabase Auth. Do not add one to make a frontend flow easier.

## 5. Configuration inventory

`Backend/.env.example` is the template. Secrets are supplied by the host environment or a secret manager. Frontend variables are not backend variables.

| Variable                     | Secret | Needed        | Source                                                                                                  |
| ---------------------------- | ------ | ------------- | ------------------------------------------------------------------------------------------------------- |
| `APP_ENV`                  | No     | Now           | `development`, `staging` or `production`.                                                         |
| `APP_BASE_URL`             | No     | Now           | Public site origin, e.g. `https://leafclutch.co.uk`.                                                  |
| `DATABASE_URL`             | Yes    | Now           | Runtime role URI (`leafclutch_api`), `postgresql+asyncpg://...`. Used by the API, worker and retention job. |
| `MIGRATION_DATABASE_URL`   | Yes    | Migration/CI  | Admin/owner URI (`postgres`), `postgresql+asyncpg://...`. Alembic only; falls back to `DATABASE_URL` when unset. |
| `SUPABASE_URL`             | No     | Now           | Supabase project URL.                                                                                   |
| `SUPABASE_SECRET_KEY`      | Yes    | Now           | Admin API and server-only operations; never in the browser.                                             |
| `SUPABASE_JWKS_URL`        | No     | Now           | `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`.                                            |
| `SUPABASE_JWT_ISSUER`      | No     | Now           | `https://<ref>.supabase.co/auth/v1`.                                                                  |
| `SUPABASE_JWT_AUDIENCE`    | No     | Now           | `authenticated`.                                                                                      |
| `SUPABASE_PUBLISHABLE_KEY` | No     | BFF now       | BFF-only server-side Supabase Auth key; not read by FastAPI and never prefixed `NEXT_PUBLIC_`.        |
| `API_ORIGIN`               | No     | BFF now       | FastAPI origin the BFF calls, e.g. `https://api.leafclutch.co.uk`; BFF-only, not read by FastAPI.     |
| `BFF_SHARED_SECRET`        | Yes    | Now           | Shared with the Next.js BFF for `POST /auth/audit`.                                                   |
| `SUPABASE_PUBLIC_BUCKET`   | No     | Media slice   | `site-media`.                                                                                         |
| `SUPABASE_PRIVATE_BUCKET`  | No     | Media slice   | `proof-evidence`.                                                                                     |
| `MEDIA_PUBLIC_MAX_BYTES`   | No     | Media slice   | `10485760` (10 MB); mirror it on the bucket.                                                          |
| `MEDIA_PRIVATE_MAX_BYTES`  | No     | Media slice   | `20971520` (20 MB); mirror it on the bucket.                                                          |
| `RESEND_API_KEY`           | Yes    | Enquiry slice | Resend dashboard. A Resend API key is also the Supabase SMTP password; a dedicated sending key is fine. |
| `EMAIL_FROM`               | No     | Enquiry slice | Sending-subdomain address.                                                                              |
| `EMAIL_REPLY_TO`           | No     | Enquiry slice | `hello@` mailbox.                                                                                     |
| `ENQUIRY_NOTIFY_EMAIL`     | No     | Enquiry slice | Internal alert mailbox; falls back to `EMAIL_REPLY_TO`.                                               |
| `ENQUIRY_FALLBACK_EMAIL`   | No     | Enquiry slice | Direct email shown in `503` responses; falls back to `EMAIL_REPLY_TO`.                              |
| `TURNSTILE_SECRET_KEY`     | Yes    | Enquiry slice | Cloudflare Turnstile.                                                                                   |
| `SENTRY_DSN`               | Yes    | Observability | Sentry project DSN. Empty is a safe no-op.                                                              |
| `SENTRY_ENVIRONMENT`       | No     | Observability | `development`, `staging` or `production`; must match the Sentry project environment.              |
| `NEXT_REVALIDATE_URL`      | No     | Publish slice | Frontend revalidation route.                                                                            |
| `REVALIDATE_SECRET`        | Yes    | Publish slice | Shared with the frontend team.                                                                          |

The frontend BFF uses server-only `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`; the browser never receives a Supabase key or client. These values are not added to the backend runtime environment and there is no `NEXT_PUBLIC_` Supabase key. The backend stores no password hashes, TOTP secrets or encryption keys.

There are two database URLs. `MIGRATION_DATABASE_URL` is the admin/owner URI used by Alembic and CI; it has DDL and is not present in the API process environment when migrations run from CI. `DATABASE_URL` is the `leafclutch_api` runtime role used by the API, email worker and retention job; it has no DDL and only the grants in `docs/schema.md`. Supabase's pooler uses `<role>.<project-ref>` as the username for a custom role, so the runtime URL is `postgresql+asyncpg://leafclutch_api.<project-ref>:<password>@...:5432/postgres`. Never point `DATABASE_URL` at the `postgres` role.

## 6. Release and rollback

The release sequence is §10.8–§10.11. In summary:

1. **[CODE]** Run CI: lint, type-check, pytest, `alembic check`, OpenAPI validator and contract test.
2. **[HUMAN]/[VERIFY]** Confirm a recent backup before a production migration (§8.1).
3. **[HUMAN]** Confirm every `public.users` row has a matching `auth.users` row before applying `9b7d2e4a6c1f`.
4. **[CODE]** Run `uv run alembic upgrade head` with `MIGRATION_DATABASE_URL`; the deployed API keeps using `DATABASE_URL` (the runtime role).
5. **[INFRA]** Deploy the new API process; wait for `/health` and `/health/ready` before sending traffic.
6. **[VERIFY]** Run the smoke checks in §10.10.
7. **[INFRA]** Keep the previous release available for an application rollback. Migrations are forward-only in Phase 1; a bad migration is fixed forward or restored from backup (§10.11).

Migrations are committed revisions. Never edit an applied migration; add a new revision. Do not downgrade a production database to recreate the removed custom-auth tables. If an in-place restore brings back the roles, reset the runtime role password with `scripts/create_runtime_role.sql`; database backups do not store passwords for custom login roles.

## 7. Worker and email retries

The worker polls `email_outbox` with `FOR UPDATE SKIP LOCKED`, sends through Resend, records attempts and backs off on failure. Run it as `uv run python -m app.workers.email_worker --interval 15`, or `--once` from cron. The daily retention job, `uv run python -m app.workers.retention --once`, hard-deletes enquiries older than 24 months, audit rows older than 12 months under the transaction-local `leafclutch.audit_retention = 'on'` exception, delivered `staff_invite`/`staff_password_reset` outbox rows older than 24 hours, and permanently failed staff rows older than seven days. Recent sent rows, failed rows inside the seven-day invite window and pending rows stay intact. The pass is idempotent, logs counts only and exits non-zero on an unhandled failure. A failed email, retention pass or backup alerts the named owner.

The worker must run as a separate process, not inside a web request. If the host cannot run a second process, use a scheduled container/job that exits after one drain. The deployment is incomplete until the worker runs.

The Phase 1 rate-limit boundary is Cloudflare edge rules plus exactly one API worker (D-RATE-LIMIT is closed). FastAPI keeps the public enquiry limiter as an in-process fixed window behind that boundary; it is per API process, so a second worker would double the limits and split the counters. Run one worker. FastAPI does not rate-limit `POST /auth/audit` or admin mutations. The limiter never persists the visitor IP.

Staff invites are outbox rows like enquiry mail. A failed invite send is retried; the Admin can inspect or resend an unexpired invite. Permanently failed staff rows are purged after seven days, when the invite has expired. The worker never writes the raw invite token to logs.

## 8. Backups, restore and monitoring

### 8.1 Backup policy, retention and owner

**Status 28 November 2026: not configured.** No staging or production project exists, so no backup policy is active. The development project is in Singapore and is not covered by this policy or by any restore evidence. Do not describe an environment as backed up until the Supabase dashboard shows the policy and §8.3 has a row.

Required production settings:

| Item | Required setting | Notes |
|---|---|---|
| Region | London (`eu-west-2`) | Database, Auth and Storage stay together for residency and latency. |
| Plan | Pro or above | Daily backups are included on Pro, Team and Enterprise. Free projects are not backed up automatically. |
| Daily backups | Enabled; 7-day retention minimum | Pro retains 7 days, Team 14 and Enterprise up to 30. This is the default policy. |
| Point-in-time recovery | Optional add-on; 7-day window if bought | PITR gives an RPO of up to two minutes. Enabling PITR replaces daily backups, so choose one policy and record which. PITR retention is 7, 14 or 28 days at extra cost. |
| Storage copy | Second location, both buckets | Database backups contain Storage metadata only, not the objects. Copy `site-media` and `proof-evidence` separately. |
| Encryption key | None in Phase 1 | If Vault or pgsodium is ever used, copy the project root key separately. Daily backups do not contain it. |
| RPO / RTO target | 24 hours / 4 hours with daily backups | PITR reduces the RPO to minutes; the 4-hour RTO still assumes an operator is available. |

A production database backup contains the `public` schema (27 tables, guards, RLS, seeds and the session-revocation function), the `auth` schema (staff users, hashed passwords, factors and sessions) and database roles. It does **not** contain Storage objects, Auth settings, API keys, project settings, Edge Functions or integrations; those are reconfigured from §10 after a restore. Daily backups do not store passwords for custom login roles; after an in-place restore, reset the `leafclutch_api` password with `scripts/create_runtime_role.sql` and update `DATABASE_URL`.

Owner and cadence:

| Activity | Owner | Cadence | Evidence |
|---|---|---|---|
| Confirm the latest daily backup and its timestamp | Backend lead | Every Monday, 09:00 UK | Row in §8.3 |
| Confirm the Storage copy completed | Backend lead | Weekly | Object counts in §8.3 |
| Restore to staging and verify | Backend lead and one reviewer | Before launch, then quarterly and after any migration that changes data shape | §8.3 row |
| Review plan, retention and cost | Backend lead | Quarterly | Note in §8.3 |

Owner: the backend lead, the first-Admin account recorded in `docs/plan.md` P0.7. The address is held outside this repository; `admin@example.com` is a placeholder. **[HUMAN]** Record the individual's full name, deputy and on-call rota here before launch: `Name: ____________  Deputy: ____________  Rota: ____________`.

If PITR is not bought, the 24-hour daily backup is the only recovery point and the launch risk is accepted by the owner above. If it is bought, record the recovery window in the same place.

### 8.2 Restore to staging (rehearsal)

Run this before launch, after a material schema change and quarterly. It is a **[HUMAN]** dashboard procedure; this repository cannot perform it. A restore is not "tested" until §8.3 has a completed row.

Preconditions:

- The production plan supports the chosen backup type and a recent backup exists.
- A reviewer and a maintenance window are available.
- Staging secrets, Auth settings and bucket settings are ready.
- The target is London and is **not** the development project.
- Everyone involved knows the restored project contains production personal data.

Preferred path (Supabase-managed restore to a new project):

1. In the production dashboard open **Database → Backups**. Record the backup timestamp, type and region.
2. Choose **Restore to a new project** and select the backup, or the PITR timestamp. Supabase keeps the new project in the source region and copies schema, data, roles and `auth` users.
3. Name it `leafclutch-staging-restore-YYYYMMDD`, confirm the cost and wait for completion. The source project stays available; the new project is independent.
4. Treat the restored project as staging: restrict dashboard access, do not publish its URL, do not send real email from it and never copy it to development.
5. Reconfigure what the restore does not carry: Auth Site URL and redirects, SMTP, session/JWT settings, signing keys, API keys, Storage buckets, limits and CORS, Data API off, project settings and integrations. Use the staging values from §10.2–§10.5.
6. Point the staging FastAPI at the restored project. Run `uv run alembic current` (expect `334652d7d6c9`) and `uv run alembic check`; both must be clean.
7. Copy the Storage objects from the production second copy, then compare object counts and spot-check one public URL and one private signed URL.
8. Run the §10.10 smoke checks against staging.
9. Record the result in §8.3, then delete the restored project or keep it as staging with a documented owner and retention. Do not leave production PII in an unowned project.

Alternative path (logical, content-only rehearsal):

Use this only when the managed restore is unavailable. It proves the public schema and content, not Auth users or project settings.

```bash
# Read-only dump from production; store the files encrypted and delete them after the rehearsal.
supabase db dump --remote="$PRODUCTION_DB_URL" -f /tmp/schema.sql
supabase db dump --remote="$PRODUCTION_DB_URL" -f /tmp/data.sql --use-copy --data-only

# Restore into the staging project; triggers are disabled only for the data load.
psql --single-transaction --variable ON_ERROR_STOP=1 \
  --file /tmp/schema.sql \
  --command 'SET session_replication_role = replica' \
  --file /tmp/data.sql \
  --dbname "$STAGING_DB_URL"
```

The logical path does not dump `auth` users or Storage objects by default and does not restore Auth settings. Do not use it to claim account recovery works.

Verification queries (read-only; run on the restored project):

```sql
SELECT version_num FROM alembic_version;                     -- 334652d7d6c9
SELECT count(*) AS app_tables,
       count(*) FILTER (WHERE c.relrowsecurity) AS rls_enabled
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
  AND c.relname <> 'alembic_version';                        -- 27 / 27
SELECT count(*) FROM pg_policies WHERE schemaname = 'public'; -- 0
SELECT count(*) FROM auth.users;
SELECT count(*) FROM public.users;
SELECT count(*) FROM public.enquiries;
SELECT count(*) FROM public.audit_log;
SELECT count(*) FROM public.media;
```

Compare each count with the source at the backup timestamp, not with "now": writes continue on production after the backup. A difference is expected only for rows created after the backup; investigate any missing older row.

### 8.3 Restore evidence log

| Date | Source backup (UTC) | Target | Duration | Tables / RLS | Auth users | Storage objects | Result | Operator |
|---|---|---|---|---|---|---|---|---|
| — | Not tested | — | — | — | — | — | **Supabase backup restore not tested** | — |

A local logical dump/restore rehearsal was run on 28 November 2026 (§8.5). It is not a Supabase backup restore and does not fill this table.

### 8.4 In-place disaster recovery

Use this when production must be recovered in place; there is no staging copy to preserve.

1. **[HUMAN]** Announce downtime and stop the API and both workers so writes and email sends cannot race the restore.
2. **[HUMAN]** In **Database → Backups**, record the chosen recovery point and restore in place. The project is inaccessible during the restore; downtime depends on database size and must be communicated.
3. **[HUMAN]** After the restore, reset the password of any custom login role (daily backups do not contain role passwords) and confirm the FastAPI role can connect.
4. **[HUMAN]** Restore Storage objects from the second copy and compare counts. A database restore does not bring back objects deleted after the backup.
5. **[HUMAN]** Reapply Auth settings, redirects, SMTP, API keys and project settings if the restore did not carry them; set the production secrets in the host.
6. **[CODE]** Run `uv run alembic current` and `uv run alembic check`, then the §10.10 smoke checks. Confirm RLS and anon denial with §10.9.
7. **[HUMAN]** Restart the API and workers, re-open traffic and monitor Sentry, uptime and the outbox for 30 minutes.
8. **[VERIFY]** Record the recovery point, actual data loss window and time to recover in §8.3.

PITR restores replace the current database state. To preserve the current state while investigating, restore to a new project first, copy what is needed, and only then decide whether an in-place restore is necessary.

### 8.5 Local restore rehearsal (not a backup test)

On 28 November 2026 the local Docker database was dumped and restored into a scratch database to prove the dump/restore mechanics:

```bash
docker exec "$DB_CONTAINER" pg_dump -U leafclutch -d leafclutch -Fc -f /tmp/leafclutch.dump
docker exec "$DB_CONTAINER" psql -U leafclutch -d postgres -c 'CREATE DATABASE leafclutch_restore_check'
docker exec "$DB_CONTAINER" pg_restore -U leafclutch -d leafclutch_restore_check --exit-on-error /tmp/leafclutch.dump
docker exec "$DB_CONTAINER" psql -U leafclutch -d leafclutch_restore_check -c 'SELECT version_num FROM alembic_version'
```

Result: Alembic `9b7d2e4a6c1f`, 27 application tables, 27 with RLS, and the local `auth.users` stub present (empty). The scratch database was dropped. This proves only that the schema dump/restore works locally; it does not prove Supabase daily backups, PITR, Auth users, Storage objects or the 4-hour RTO. P6.4 stays open until §8.3 has a production-derived restore row.

### 8.6 Error tracking (Sentry)

The API calls `init_sentry()` when the process imports `app.main`; both workers call it from `main()`. It reads `SENTRY_DSN` and `SENTRY_ENVIRONMENT`.

- An empty or unset `SENTRY_DSN` is a safe no-op: no client is initialised and no helper contacts Sentry. Tests and local development run this way.
- `SENTRY_ENVIRONMENT` is `development`, `staging` or `production`. Each environment has its own DSN or its own Sentry environment; production events never share an environment with staging.
- `send_default_pii` is off, request bodies are never attached (`max_request_body_size="never"`), local variables are off and default integrations are limited to FastAPI. The `before_send` hook removes request headers, cookies, query strings and bodies; keeps only the user id; strips tokens, emails, messages, note bodies and other sensitive keys from extras and contexts; redacts the raw invite-token path; and masks email addresses, bearer tokens and `key=value` secrets in remaining strings.
- The API reports unhandled exceptions with the `X-Request-ID` as a tag. The email worker reports a permanent outbox failure with the outbox id, kind and exception type only, never the recipient or message body; worker fatal errors are reported the same safe way.
- No event is sent for a handled `APIError`, a validation failure, a retry, or a startup with no DSN.

The production Sentry project, DSN in the secret manager, issue alert rule and named alert owner are **[HUMAN]** setup actions. Until they are done, the API and workers log safely without error tracking. Send one test event from staging and confirm it arrives with no request body, headers or email addresses before launch.

### 8.7 Uptime checks and alert owner

- The uptime checker calls `GET /health` every 60 seconds from two regions and alerts after two consecutive failures. `GET /health` is unauthenticated and returns `{"status":"ok"}`.
- `GET /health/ready` runs `SELECT 1` through the application database session and returns `503 dependency_unavailable` when the database is unavailable. Probe it every five minutes and use it as the deploy gate and load-balancer health check.
- Alerts go to the backend on-call rota; the initial named owner is the backend lead and is recorded in the runbook before launch. Sentry issue assignment, uptime alerts and backup failures use the same owner. A database, Resend, Supabase or worker failure that does not trip the HTTP checks is caught by the Sentry issue rule and the retention/email worker exit status.
- The uptime monitor, alert destination and production DSN are created by a **[HUMAN]** in the provider dashboard; they are not application code. The checker must not send query strings, headers or tokens, and must not probe authenticated routes.
- **[VERIFY]** Trigger one uptime alert and one Sentry test event before launch and record both in §10.12.

## 9. DNS, TLS and email

- Cloudflare DNS and DNSSEC for the approved domain. `api.<domain>` points at the FastAPI origin; the public site and BFF stay on the Next.js/Vercel host. **[INFRA]**
- TLS: Cloudflare proxy in **Full (strict)** mode with a valid origin certificate (Caddy/Let's Encrypt or the host's certificate). No "Flexible" mode; no plain HTTP origin. HSTS at the edge after every subdomain is HTTPS. **[INFRA]**
- Security headers at the edge or reverse proxy: HSTS, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY` (or CSP `frame-ancestors 'none'`). FastAPI returns JSON and relies on the proxy for these. **[INFRA]**
- Cloudflare rate-limit rules are the Phase 1 volumetric and per-IP boundary (D-RATE-LIMIT is closed). Add a rule on `POST /api/v1/public/enquiries` that mirrors the documented 3-per-10-minute per-IP window, a broader rule for the API host, and BFF sign-in/reset rules owned by the frontend team. The in-process enquiry limiter is the backstop inside the single API worker; the edge returns its own `429` before the request reaches FastAPI. Record the rule ids, thresholds and action in §10.12. **[INFRA]**
- Lock the API origin firewall to Cloudflare's published IP ranges and the BFF host. The BFF owns the visitor-IP trust boundary: it reads `CF-Connecting-IP` at its edge, overwrites `X-Client-IP` and sends `X-BFF-Secret`; FastAPI rejects the request without the secret. If the BFF host is reachable directly, a caller can forge the header it reads, so the BFF must reject direct-origin traffic or use its platform's trusted client-IP source (§10.7). **[INFRA]**
- Access logs: run uvicorn with `--no-access-log`. If Caddy/Nginx access logging is enabled for the API host, it must not record the path of `/api/v1/auth/invites/*` (the token is in the path). Caddy does not log by default; Nginx must use a redacted log format or `access_log off` for that location. The FastAPI completion line is the source of truth and redacts the token. **[INFRA]**
- The Next.js/BFF token routes (`/admin/accept-invite`, `/admin/reset-password`, `/auth/confirm`) must log the pathname only and never query strings, fragments, `Referer` or request bodies. This is the frontend team's responsibility under §4.4.6. **[HUMAN]**
- Resend sending subdomain with SPF, DKIM and DMARC; one SPF record per hostname. Supabase Auth SMTP uses the verified Resend sending domain; password-reset and confirmation templates point at the BFF redirect routes. **[HUMAN]**
- Workspace mailboxes for `hello@` and website alerts; the website never sends from the primary mailbox domain. **[HUMAN]**

## 10. Production launch runbook (London)

Run this in order for the first production deployment. Staging follows the same sequence with staging values. The development project (Singapore) is never a target. A step is complete only when its evidence is in §10.12.

Legend: **[CODE]**, **[HUMAN]**, **[INFRA]**, **[VERIFY]**.

### 10.1 Pre-flight

- [ ] **[HUMAN]** Confirm the production domain, company details, four legal pages and consent wording are approved (P7.2). No placeholder copy or unapproved claim goes live.
- [ ] **[HUMAN]** Confirm the production Supabase organisation, plan (Pro minimum for daily backups) and the London `eu-west-2` region. A UK/EU data-transfer assessment is recorded by the privacy owner.
- [ ] **[INFRA]** Confirm the FastAPI host is in the UK/London region, has a public HTTPS path, outbound access to Supabase/Resend/Turnstile/Sentry and a separate worker process.
- [ ] **[HUMAN]** Name the launch owner, backup owner, alert owner and privacy owner; record them in §10.12 and §8.1.
- [ ] **[CODE]** On the release commit, all of these pass: `uv run pytest -q`, `uv run alembic check`, `uv run openapi-spec-validator docs/openapi.yaml`, `uv run ruff check`, `uv run mypy app`.
- [ ] **[VERIFY]** Record the release commit, test count, CI run URL and date in §10.12.
- [ ] **[HUMAN]** Freeze content edits and announce the launch window.

### 10.2 Production Supabase project

- [ ] **[HUMAN]** Create the production project in London (`eu-west-2`). Store the database password in the secret manager; never in the repository, chat or a ticket.
- [ ] **[HUMAN]** Copy the **session pooler** admin URI and prefix the scheme with `postgresql+asyncpg://` as `MIGRATION_DATABASE_URL`. Use the direct connection for Alembic DDL if the pooler refuses DDL. If using the transaction pooler on 6543, append `?prepared_statement_cache_size=0`.
- [ ] **[HUMAN]** Set `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWKS_URL`, `SUPABASE_JWT_ISSUER`, `SUPABASE_JWT_AUDIENCE=authenticated` and `MIGRATION_DATABASE_URL` in the production secret store (§10.6). Do not put the `postgres` URI in `DATABASE_URL`.
- [ ] **[CODE]** Apply migrations from the release commit with `MIGRATION_DATABASE_URL`: `uv sync --frozen && uv run alembic upgrade head`. On a fresh project this creates the 27 tables, guards, RLS and seeds, the session-revocation function and the `auth.users` foreign key.
- [ ] **[CODE]** Run `uv run alembic current` (expect `334652d7d6c9`) and `uv run alembic check` (expect no new operations).
- [ ] **[CODE]** Create the runtime role with `scripts/create_runtime_role.sql` as the migration role, using a password from the secret manager (§4.1 step 5). Copy the `leafclutch_api` session-pooler URI (username `leafclutch_api.<project-ref>`) into `DATABASE_URL`. Never commit or log the password.
- [ ] **[VERIFY]** Verify the runtime role with the queries in §10.2.1. Expect 28/28 `public` tables with DML, sequence use, `EXECUTE` on `public.revoke_user_sessions(uuid)`, and permission denied for persistent DDL, direct `auth.sessions` access and row reads of `auth.users`/`auth.sessions`. Record the output in §10.12.
- [ ] **[HUMAN]** Disable the Data API for the application tables: **Integrations → Data API → Enable Data API off**. Auth and Storage keep working. Verify the publishable key cannot query a table.
- [ ] **[VERIFY]** Run the RLS and anon checks in §10.9 and record the result.
- [ ] **[HUMAN]** Configure backups in §8.1 and record the policy, retention and owner. Do not continue to launch without a recent backup.

**Hosted Supabase:** revision `b4e7c2a9d1f5` and `scripts/create_runtime_role.sql` remove the old `auth` grant blocker. The function owns the `auth.sessions` delete as the migration role, and the runtime role needs only `EXECUTE`. The script fails closed if the function is missing or not `SECURITY DEFINER` with the pinned `search_path`, if `PUBLIC` can execute it, if `leafclutch_api` lacks `EXECUTE`, or if it can `SELECT`/`INSERT`/`UPDATE`/`DELETE` any `auth` table. If an older role still has `auth` grants, remove them as `supabase_admin` or recreate the role; the script does not grant or revoke anything in `auth`.

#### 10.2.1 Runtime-role verification

Run as `leafclutch_api` (the `DATABASE_URL` role), not as `postgres`. The full local proof and the exact grant list are in `docs/security-review.md` §2 M-2 and `docs/schema.md` "Supabase and RLS setup".

```bash
RUNTIME_PSQL_URL="${DATABASE_URL/postgresql+asyncpg/postgresql}"
# Remove ?prepared_statement_cache_size=0 if present; it is asyncpg-only.
psql "$RUNTIME_PSQL_URL" --set=ON_ERROR_STOP=off
```

```sql
SELECT current_user;
SELECT has_schema_privilege('public', 'USAGE') AS public_usage,
       has_schema_privilege('public', 'CREATE') AS public_create,
       has_schema_privilege('auth', 'USAGE') AS auth_usage;
SELECT count(*) AS public_tables,
       count(*) FILTER (WHERE has_table_privilege(c.oid, 'SELECT')) AS can_select,
       count(*) FILTER (WHERE has_table_privilege(c.oid, 'INSERT')) AS can_insert,
       count(*) FILTER (WHERE has_table_privilege(c.oid, 'UPDATE')) AS can_update,
       count(*) FILTER (WHERE has_table_privilege(c.oid, 'DELETE')) AS can_delete
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r';
SELECT has_function_privilege(
           current_user, 'public.revoke_user_sessions(uuid)', 'EXECUTE'
       ) AS can_revoke_sessions,
       has_table_privilege('auth.sessions', 'DELETE') AS sessions_delete,
       has_table_privilege('auth.sessions', 'SELECT') AS sessions_select;
SELECT count(*) FROM public.enquiries;
SELECT public.revoke_user_sessions('00000000-0000-0000-0000-000000000000') AS revoked;
CREATE TABLE public.runtime_role_must_fail (id int);   -- expect permission denied
SELECT * FROM auth.users LIMIT 1;                       -- expect permission denied
SELECT * FROM auth.sessions LIMIT 1;                    -- expect permission denied
DELETE FROM auth.sessions WHERE user_id = '00000000-0000-0000-0000-000000000000'; -- expect permission denied
```

Expected: 28/28 for each public-table DML count, `public_usage = t`, `public_create = f`, `auth_usage = f`, `can_revoke_sessions = t`, `sessions_delete = f`, `sessions_select = f`, `revoked = 0`, and the last four statements fail with `permission denied`. `DROP OWNED BY` is not needed on the production project; the role is permanent.

### 10.3 Auth, SMTP and redirects

Use **Authentication** in the production dashboard. The full contract is §4.2 and §4.4.

- [ ] **[HUMAN]** **Providers → Email**: email/password on, public sign-ups off.
- [ ] **[HUMAN]** **Email OTP expiration**: `3600` seconds. Password-reset links use this; invites stay app-managed for seven days.
- [ ] **[HUMAN]** **Password requirements**: minimum length `12`. Do not weaken it.
- [ ] **[HUMAN]** **Sessions**: `sessions_inactivity_timeout=43200`, `sessions_timebox=604800`, `jwt_expiry=3600`. The timebox is effective at refresh plus up to one JWT lifetime; FastAPI enforces the hard 12-hour idle boundary.
- [ ] **[HUMAN]** **MFA**: TOTP enabled. No recovery codes are promised; an Admin resets factors through FastAPI.
- [ ] **[HUMAN]** **Signing keys**: asymmetric ES256. Record the JWKS URL, issuer and audience; confirm they match the production environment.
- [ ] **[HUMAN]** **URL configuration**: Site URL is `APP_BASE_URL`; add exact redirects for `https://<site>/auth/confirm`, `https://<site>/admin/reset-password` and `https://<site>/admin/accept-invite`. No production wildcards.
- [ ] **[HUMAN]** **SMTP**: Resend custom SMTP on the verified sending subdomain; distinct local parts and suppression lists for auth and enquiry mail. Do not enable Supabase's own invite email.
- [ ] **[HUMAN]** Review Supabase's built-in auth rate limits for sign-in, verification and email sending. The BFF owns the failed-login throttle and records failures through `POST /auth/audit`.
- [ ] **[VERIFY]** Send one password-reset and one confirmation email to a controlled mailbox; confirm the links land on the BFF routes and tokens do not appear in BFF or proxy logs.

### 10.4 Storage buckets and limits

- [ ] **[HUMAN]** Create `site-media`: public, `file_size_limit` 10 MB (`10485760`), allowed MIME types `image/jpeg`, `image/png`, `image/webp`, `image/avif`.
- [ ] **[HUMAN]** Create `proof-evidence`: private, `file_size_limit` 20 MB (`20971520`), allowed MIME type `application/pdf`.
- [ ] **[HUMAN]** Confirm the private bucket has no anon/authenticated read, list or write policy; only the FastAPI secret key and short-lived signed URLs reach it. Confirm the public bucket allows public reads but no public list/write policy.
- [ ] **[HUMAN]** Add a CORS rule for the site origin on `PUT` with `content-type` and `x-upsert`, so the browser can use the signed upload URL.
- [ ] **[HUMAN]** Set `SUPABASE_URL` to the project URL, `SUPABASE_PUBLIC_BUCKET=site-media`, `SUPABASE_PRIVATE_BUCKET=proof-evidence`, `MEDIA_PUBLIC_MAX_BYTES=10485760`, `MEDIA_PRIVATE_MAX_BYTES=20971520`.
- [ ] **[VERIFY]** In staging, upload one JPEG and one PDF, read the public URL, read the private signed URL, let it expire, and confirm the private object is not reachable without a signature. §10.10.

### 10.5 FastAPI host and processes

- [ ] **[INFRA]** Provision a Linux host with a non-root `leafclutch` user, a firewall allowing only 22 and 443, and outbound HTTPS. Choose Docker **or** Python 3.13+ with `uv`; do not mix deployment descriptions.
- [ ] **[INFRA]** Place the release under `/srv/leafclutch/Backend` (or the image equivalent). Run `uv sync --frozen` as the service user; never as root.
- [ ] **[INFRA]** Write `/etc/leafclutch/backend.env` from `.env.example`, owned `root:leafclutch`, mode `600`. In production prefer the secret manager's injected environment over a file; the file must never be in the repository, image or backup.
- [ ] **[INFRA]** Run the API behind Caddy/Nginx on `127.0.0.1:8000`. Run **exactly one API worker** in Phase 1: D-RATE-LIMIT is closed on Cloudflare edge rules plus one worker, and the enquiry limiter is in-process, so a second worker doubles the counters and splits state. Scale only with a durable store and a contract change.
- [ ] **[INFRA]** Run the email worker as a separate service and the retention job as a daily timer. Neither runs inside a web request.

Example API unit (values are placeholders):

```ini
[Unit]
Description=Leafclutch FastAPI
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=leafclutch
Group=leafclutch
WorkingDirectory=/srv/leafclutch/Backend
EnvironmentFile=/etc/leafclutch/backend.env
ExecStart=/srv/leafclutch/Backend/.venv/bin/uvicorn app.main:app \
  --host 127.0.0.1 --port 8000 --no-access-log \
  --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

Example worker unit:

```ini
[Unit]
Description=Leafclutch email worker
After=network-online.target

[Service]
Type=simple
User=leafclutch
Group=leafclutch
WorkingDirectory=/srv/leafclutch/Backend
EnvironmentFile=/etc/leafclutch/backend.env
ExecStart=/srv/leafclutch/Backend/.venv/bin/python -m app.workers.email_worker --interval 15
Restart=always
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

Example retention timer (03:15 Europe/London):

```ini
[Unit]
Description=Leafclutch retention job

[Service]
Type=oneshot
User=leafclutch
Group=leafclutch
WorkingDirectory=/srv/leafclutch/Backend
EnvironmentFile=/etc/leafclutch/backend.env
ExecStart=/srv/leafclutch/Backend/.venv/bin/python -m app.workers.retention --once
```

```ini
[Unit]
Description=Run the Leafclutch retention job daily

[Timer]
OnCalendar=*-*-* 03:15:00 Europe/London
Persistent=true
Unit=leafclutch-retention.service

[Install]
WantedBy=timers.target
```

- [ ] **[INFRA]** Confirm `systemctl status` for API, worker and timer; `journalctl` must show the startup line and no secrets. The worker must log counts only.
- [ ] **[VERIFY]** Stop the API and confirm the uptime checker alerts; restart and confirm recovery. Do this on staging before production.

### 10.6 Secrets

- [ ] **[HUMAN]** Store production values in the team secret manager: `DATABASE_URL` (runtime role), `MIGRATION_DATABASE_URL` (admin role, migration/CI only), `SUPABASE_SECRET_KEY`, `BFF_SHARED_SECRET`, `RESEND_API_KEY`, `TURNSTILE_SECRET_KEY`, `REVALIDATE_SECRET`, `SENTRY_DSN`. Non-secret values (`APP_ENV`, `APP_BASE_URL`, `SUPABASE_URL`, JWKS/issuer/audience, bucket names, size caps, email addresses, `SENTRY_ENVIRONMENT`) may live in the same store for review.
- [ ] **[HUMAN]** Give the API, worker and retention processes only `DATABASE_URL` (the `leafclutch_api` role), not `MIGRATION_DATABASE_URL`. Give migrations and CI the admin URL; remove it from the API host environment.
- [ ] **[HUMAN]** Give the BFF only `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `BFF_SHARED_SECRET` and `API_ORIGIN`. Never give the BFF or browser `SUPABASE_SECRET_KEY`, `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `RESEND_API_KEY` or `TURNSTILE_SECRET_KEY`.
- [ ] **[HUMAN]** Set `APP_ENV=production`, `SENTRY_ENVIRONMENT=production` and `APP_BASE_URL=https://<site>`. A mismatch sends production errors to the staging Sentry environment or produces wrong invite links.
- [ ] **[HUMAN]** Rotate a secret immediately if it appears in a log, ticket, screenshot or chat. Rotating `BFF_SHARED_SECRET` requires a coordinated BFF restart; rotating `SUPABASE_SECRET_KEY` requires a FastAPI restart and a Storage/Admin API smoke test. To rotate the runtime database password, rerun `scripts/create_runtime_role.sql`, update `DATABASE_URL` in the secret manager and restart the API, worker and retention timer together.
- [ ] **[VERIFY]** Run `ps` and a log search; no secret appears in process arguments, completion lines or error events. `.env` is absent from the image and from git.

### 10.7 DNS, TLS and edge

- [ ] **[INFRA]** Create the `api` record in Cloudflare, proxied, and a valid origin certificate. Set SSL/TLS to **Full (strict)**.
- [ ] **[INFRA]** Add the Cloudflare rate-limit rules from §9: the enquiry rule mirroring 3 per 10 minutes per IP, a broader API-host rule, and the BFF sign-in/reset rules. Record the rule ids, thresholds and action in §10.12.
- [ ] **[INFRA]** Add HSTS only after every subdomain has HTTPS. Add `X-Content-Type-Options`, `Referrer-Policy` and frame denial at the proxy (§9).
- [ ] **[INFRA]** Firewall the API origin to Cloudflare IP ranges and the BFF host only. FastAPI no longer reads `CF-Connecting-IP`; the BFF must set `X-Client-IP` from Cloudflare's `CF-Connecting-IP` at its own edge, overwrite any browser-supplied value and send the shared secret. Confirm a direct request to the origin IP is refused or cannot reach the app.
- [ ] **[INFRA]** Set a request-body limit at the proxy. 1 MB is enough for JSON; media uploads go directly to Supabase Storage, not through FastAPI.
- [ ] **[INFRA]** Disable proxy access logs for the API host, or redact `/api/v1/auth/invites/*`; uvicorn runs with `--no-access-log`.
- [ ] **[VERIFY]** `curl -I https://api.<domain>/health` shows the expected HSTS and security headers and a valid certificate chain.

### 10.8 Database migration and first Admin

- [ ] **[HUMAN]** Confirm the production backup is recent and record its timestamp. For a fresh project the migration creates the schema; for an existing project this is the pre-migration backup.
- [ ] **[CODE]** Run `uv run alembic upgrade head` with `MIGRATION_DATABASE_URL`; then `uv run alembic current` and `uv run alembic check`. The API still uses `DATABASE_URL` (the `leafclutch_api` role) and never runs DDL.
- [ ] **[HUMAN]** Create the first Admin as the runtime role: `uv run python -m scripts.create_admin --email <admin> --name "<name>"` with `DATABASE_URL` loaded. The script prompts for the password, creates a confirmed Supabase user and inserts the `Admin` profile; it never handles TOTP.
- [ ] **[HUMAN]** Sign in through the BFF, enrol TOTP and reach `aal2`; call `POST /api/v1/auth/session` via the BFF and `GET /api/v1/auth/me`. Confirm role `Admin` and a 12-hour `idle_expires_at`.
- [ ] **[HUMAN]** Invite a test Editor, accept the invite, enrol TOTP, confirm the Editor can save a draft but gets `403 forbidden` on publish.
- [ ] **[HUMAN]** Disable the test Editor; confirm the Supabase ban and the `public.users.disabled_at` change. Do not delete staff.
- [ ] **[VERIFY]** Confirm exactly one active Admin exists and the last-Admin guard rejects disabling them (`409 last_admin`).

### 10.9 RLS and anon verification

Run these read-only checks on the target project as the migration/owner role. They are the production counterpart of `tests/test_invariants.py::test_rls_enabled_on_every_app_table_and_anon_denied`.

```sql
-- 27 application tables, all with RLS enabled, no policies.
SELECT count(*) AS app_tables,
       count(*) FILTER (WHERE c.relrowsecurity) AS rls_enabled
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
  AND c.relname <> 'alembic_version';

SELECT count(*) AS policies FROM pg_policies WHERE schemaname = 'public';

-- Supabase grants table privileges to anon/authenticated by default; RLS with
-- zero policies must still return no rows. Expect 0, or permission denied if
-- grants are absent. Both are a denial; a non-zero count is a failure.
SET ROLE anon;
SELECT count(*) FROM public.enquiries;
SELECT count(*) FROM public.users;
SELECT count(*) FROM public.audit_log;
RESET ROLE;

SET ROLE authenticated;
SELECT count(*) FROM public.media;
RESET ROLE;
```

If the SQL editor cannot `SET ROLE`, run the checks as the `postgres` role. Record the output in §10.12. Do not run `GRANT` or create policies to make a check pass.

### 10.10 Smoke checks

Run against staging first, then production. Record the request ids and results.

```bash
API=https://api.<domain>
curl -fsS "$API/health"                    # {"status":"ok"}
curl -fsS "$API/health/ready"              # {"status":"ready"}
curl -fsS "$API/api/v1/public/site" >/dev/null
curl -fsS "$API/api/v1/public/landing" >/dev/null
curl -fsS "$API/api/v1/public/legal/privacy" >/dev/null
curl -s -o /dev/null -w '%{http_code}\n' "$API/api/v1/admin/users"   # 401
```

Functional checks:

- [ ] **[HUMAN]** BFF sign-in with TOTP reaches `aal2`; `GET /auth/me` returns the profile and a 12-hour idle boundary.
- [ ] **[HUMAN]** Admin can list users, invites, enquiries, audit and media; Editor cannot publish, unpublish, roll back, reorder, change roles, delete another user's, currently published or in-review content, or delete another or unrecorded uploader's media. Editor can delete their own draft that is not currently published and own unreferenced media upload.
- [ ] **[HUMAN]** An `aal1` token calling an admin route returns `403 mfa_required`; an Editor calling an Admin-only route returns `403 forbidden`; a disabled user is rejected.
- [ ] **[HUMAN]** Enquiry: submit through the real form with a test mailbox; confirm one `enquiries` row, one confirmation and one internal outbox row, both emails delivered, no message body in the internal alert or logs. Hard-delete the test enquiry and confirm notes/outbox cascade and the audit row.
- [ ] **[HUMAN]** Enquiry rate limit: four submissions from one IP in 10 minutes; the fourth returns `429 rate_limited` with `Retry-After` (staging only; do not spam production).
- [ ] **[HUMAN]** Media: presign, upload, complete, public URL 200, private signed URL 200 and expiry, PATCH visibility, DELETE an unreferenced object as Admin or owning Editor, 403 for another/unrecorded uploader, `media_in_use` for referenced evidence.
- [ ] **[HUMAN]** Invite: unknown token `404`, expired/revoked token `410`, accepted token returns `200` with `accepted_at`; no token in logs, email body dumps or Sentry.
- [ ] **[HUMAN]** Publish one page section, confirm the public payload changes within 60 seconds and the revalidation hook fired; unpublish and confirm it disappears.
- [ ] **[HUMAN]** Stop the database on staging and confirm `/health/ready` returns `503 dependency_unavailable`; restore and confirm recovery. Do not stop the production database.

### 10.11 Go-live, monitoring and rollback

Go-live:

1. **[HUMAN]** Confirm §10.1–§10.10 evidence is complete, the backup is recent and the restore rehearsal row exists.
2. **[HUMAN]** Lower DNS TTL to 300 seconds before the change; switch traffic; keep the old host/process warm.
3. **[INFRA]** Watch `/health`, `/health/ready`, Sentry, uptime and the worker for 30 minutes. Confirm the first real enquiry and the first staff sign-in.
4. **[HUMAN]** Raise DNS TTL after 24 hours of clean monitoring.

Application rollback:

1. **[INFRA]** Point the service at the previous release (symlink or image tag) and restart; keep the database unchanged.
2. **[CODE]** Confirm `/health` and `/health/ready`; run the read-only smoke checks.
3. **[HUMAN]** If the fault is content, unpublish the item instead of rolling back code.

Database rollback:

- Migrations are forward-only. Never run a downgrade on production.
- A bad migration is fixed forward with a new revision, or the database is restored from the pre-migration backup (§8.4). A restore loses writes after the backup; the launch owner and privacy owner decide.
- After a restore, reset the `leafclutch_api` password with `scripts/create_runtime_role.sql`, update `DATABASE_URL`, restart the API/worker/retention timer, rerun §10.2.1 to confirm the grants, then rerun §10.9 and §10.10 and record the data-loss window.

Worker/email rollback:

- Stop the worker if it is sending duplicates or the wrong template. Pending rows stay in `email_outbox` and retry when it restarts.
- Do not delete failed rows within the seven-day window to "clean up"; inspect the error type and resend through the Admin action or a reviewed SQL fix. Staff link rows are purged automatically once the invite window expires.

DNS/secret rollback:

- Revert the DNS record and restore the previous TTL.
- Revert the secret in the secret manager and restart the API, worker and BFF together; a half-rotated `BFF_SHARED_SECRET` makes `/auth/audit` return `401 unauthorized`.

### 10.12 Evidence log

Fill this in during the launch. A blank row is an open step.

| Item | Evidence | Date / by |
|---|---|---|
| Release commit and CI | commit, test count, CI URL | |
| Supabase project and region | project ref, `eu-west-2` | |
| Backup policy and retention | dashboard setting, latest backup | |
| Restore to staging | §8.3 row | |
| Data API disabled | setting and a denied probe | |
| Auth settings and redirects | screenshots/values, no secrets | |
| Storage buckets and limits | names, size/MIME, private policy | |
| RLS 27/27 and anon denial | §10.9 output | |
| Runtime role `leafclutch_api` | attributes, 28/28 DML, function execute, denied DDL and auth access (§10.2.1) | |
| Cloudflare rate-limit rules | rule ids, thresholds, action | |
| Secrets in secret manager | names only, no values | |
| DNS/TLS/HSTS | headers and certificate check | |
| API, worker and retention timer | `systemctl status`, first worker pass | |
| Sentry test event | event link, no PII | |
| Uptime alert test | alert received by owner | |
| Smoke checks | results and request ids | |
| BFF end-to-end | sign-in, TOTP, admin mutation, enquiry | |
| Legal and content sign-off | P7.2 record | |
| Owners | launch, backup, alert, privacy | |

## 11. Open items

| Item | Owner | Needed before |
|---|---|---|
| Production Supabase project in London, Auth config and both buckets | Team | Production launch |
| Production FastAPI host, UK/London region and TLS | Team | Production launch |
| Domain, Cloudflare DNS, DNSSEC and origin firewall | Team | Production launch |
| BFF implementation of `/auth/confirm`, `/admin/reset-password` and `/admin/accept-invite`, plus the exact Supabase allow-list per environment | Frontend team / Team | Auth smoke test |
| Confirm Admin API `POST /admin/users` still works with public sign-ups disabled | Team | First Admin/invite smoke test |
| Resend domain verification, SMTP credentials and keys | Team | Enquiry slice |
| Turnstile keys | Team | Enquiry slice |
| Sentry project, DSN, issue alert rule, uptime monitor and named alert owner | Backend lead | Staging deploy |
| CI runner and deploy secrets | Team | First deploy |
| Backup policy, Storage copy and a production-derived restore to staging | Backend lead | Launch; restore not yet run (§8.3) |
| Cloudflare edge rate-limit rules; no durable limiter store in Phase 1 (D-RATE-LIMIT closed) | Team | Launch |
| Create and verify the `leafclutch_api` runtime role and `public.revoke_user_sessions(uuid)` in staging/production (decision closed; migration, script and local proof in P7.1c/P7.1c2) | Backend lead | Launch |
| BFF end-to-end sign-in, TOTP, invite, admin mutation and enquiry (P7.3) | Frontend team | Launch |
| Approved content and legal sign-off (P7.2) | Management | Launch |
| Named owners for launch, backups, alerts, content, enquiries and privacy | Management | Launch |
