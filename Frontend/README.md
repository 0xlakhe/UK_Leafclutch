# Leafclutch UK frontend (local test harness)

> **Test harness only.** This frontend exists to verify the backend locally. It is for test purposes only, is not the production frontend and is not part of the deliverable.

Next.js App Router foundation for the public site and the `/admin` panel. Phase 1 is one app, one origin and one design system. This app is a local test harness for verifying the backend; it is not the production frontend and not part of the handover.

Status: F0-F6 are complete in code. The public landing page, four legal pages, enquiry form, metadata, sitemap and robots are built; the admin screens cover content, media, approvals, enquiries, users and audit; and F6 adds a Playwright smoke suite against a stub API, a frontend CI workflow, and production security headers with a conservative CSP. Approved copy, brand assets, the Turnstile site key, legal sign-off, a live backend/Supabase pass and the Vercel/Sentry/Plausible/uptime setup are still human-only. See `docs/plan.md` and `docs/auth.md`.

## Setup

Requires Node 24 and pnpm 12. The full local stack also needs the FastAPI backend from `../Backend/` (Python 3.13 and `uv`).

```bash
# Terminal 1: backend
cd ../Backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# Terminal 2: frontend
cd Frontend
pnpm install
cp .env.example .env.local
pnpm dev
```

The app runs at `http://localhost:3000`. `API_ORIGIN` defaults to `http://127.0.0.1:8000`; `GET /status` checks the FastAPI liveness endpoint on each request and shows a reachable or unreachable state.

The BFF auth pages need Supabase Auth dashboard settings before a real sign-in works. See [docs/auth.md](docs/auth.md#manual-supabase-auth-settings): Site URL `http://localhost:3000`, exact redirect URLs for `/auth/confirm`, `/admin/reset-password` and `/admin/accept-invite`, TOTP enabled and password minimum 12.

### Smoke suite without the real backend

`pnpm test:e2e` needs no backend, Supabase project or Cloudflare account. Playwright starts `e2e/stub-api.mjs` on `127.0.0.1:4010`, builds the app with fake Supabase values, and starts `next start` on `127.0.0.1:3100` with `API_ORIGIN` pointed at the stub. Turnstile is replaced in the browser with a local stub by the test, so nothing leaves the machine.

```bash
pnpm test:e2e:install   # once per machine; downloads Chromium
pnpm test:e2e
```

## Routes

| Route | Access | Purpose |
| --- | --- | --- |
| `/` | Public | Server-rendered landing from published content; honest unpublished and unavailable states. |
| `/privacy`, `/cookies`, `/terms`, `/accessibility` | Public | Published legal page Markdown, sanitised on the server. |
| `/sitemap.xml`, `/robots.txt` | Public | Fixed public routes only; admin, auth and status are excluded. |
| `/status` | Public | Runtime backend health check; never cached or fetched at build time. |
| `/admin/login` | Public | Password sign-in; redirects `aal2` to `/admin`, `aal1` to TOTP. |
| `/admin/mfa` | Supabase `aal1` | TOTP challenge, forced enrolment, or finish-session. |
| `/admin/accept-invite` | Public with token | Validate an invite, set a password and force TOTP. |
| `/admin/reset-password` | Public / recovery session | Request a reset email or set a new password. |
| `/auth/confirm` | Public | Server-side code/token exchange, then redirect. |
| `/auth/session-expired` | Session holder | Clear cookies after an idle/invalid backend 401. |
| `/admin` | Signed admin session + `aal2` | Protected shell with profile, navigation, sign-out and the role-aware summary dashboard. |
| `/admin/content` | Signed admin session + `aal2` | Collection index and descriptions. |
| `/admin/content/[collection]` | Signed admin session + `aal2` | Status/`q` filters, cursor pagination, create and Admin ordering. |
| `/admin/content/[collection]/[id]` | Signed admin session + `aal2` | Draft/published tabs, JSON editor, version history and lifecycle actions. |
| `/admin/preview/[collection]/[id]` | Signed admin session + `aal2` | Authenticated staff preview of the stored draft, `no-store` and `noindex`. |
| `/admin/media`, `/admin/media/[id]` | Signed admin session + `aal2` | Upload, metadata, alt text, visibility and signed previews; delete is allowed for Admin or the uploader Editor when unreferenced. |
| `/admin/approvals` | Signed admin session + `aal2`, Admin | Record and revoke project/proof approvals with private evidence. |
| `/admin/enquiries`, `/admin/enquiries/[id]` | Signed admin session + `aal2`, Admin | Enquiry list, filters, notes, status, first reply and hard delete. |
| `/admin/enquiries/export` | Signed admin session + `aal2`, Admin | CSV download proxied through the Next.js route handler. |
| `/admin/users` | Signed admin session + `aal2`, Admin | Invites, display names, roles, disable/enable, password and MFA resets. |
| `/admin/audit` | Signed admin session + `aal2`, Admin | Append-only audit list with filters and redacted summaries. |

## Environment

| Variable | Scope | Purpose |
| --- | --- | --- |
| `API_ORIGIN` | Server-only | FastAPI base URL, for example `http://127.0.0.1:8000`. |
| `SUPABASE_URL` | Server-only | Supabase project URL for the BFF. |
| `SUPABASE_PUBLISHABLE_KEY` | Server-only | Supabase publishable key used only by the BFF. |
| `BFF_SHARED_SECRET` | Server-only | Shared secret for `POST /auth/audit`; matches the backend value. It also derives the admin-cookie signing key, so a rotation invalidates admin sessions. |
| `NEXT_PUBLIC_APP_URL` | Browser-safe | Canonical app URL for redirects and metadata. |
| `NEXT_PUBLIC_TURNSTILE_SITE_KEY` | Browser-safe | Cloudflare Turnstile site key for the enquiry form. |

Never expose a server-only value to the browser. Do not add `NEXT_PUBLIC_` Supabase keys, the backend secret key or a database credential.

## Scripts

| Command | Purpose |
| --- | --- |
| `pnpm dev` | Start the development server. |
| `pnpm build` | Production build. Public pages stay dynamic and no FastAPI request is made while building. |
| `pnpm start` | Run the production build. |
| `pnpm lint` | ESLint, including Next.js core-web-vitals and TypeScript rules. |
| `pnpm typecheck` | `tsc --noEmit`. |
| `pnpm test` | Vitest with mocked `fetch`; component views use React Testing Library and jsdom. No real backend calls. |
| `pnpm test:e2e` | Build, then Playwright smoke tests against the stub API and a stub Turnstile. No real backend or Supabase. |
| `pnpm test:e2e:install` | Download the Playwright Chromium browser once per machine. |
| `pnpm api:generate` | Regenerate `src/lib/api/schema.d.ts` from `../Backend/docs/openapi.yaml` and `src/lib/admin/collection-model.generated.ts` from `../Backend/docs/content-collections.json`. |
| `pnpm api:check` | Regenerate both in memory and fail if the committed types or collection model have drifted. |

## Architecture

```text
Browser
  └── Next.js server (App Router)
        ├── /, /privacy, /cookies, /terms, /accessibility
        │     └── public client ── GET /api/v1/public/site|landing|legal/{key}
        ├── enquiry form action ── public client ── POST /api/v1/public/enquiries
        ├── /status ────────────── public client ── GET /health
        ├── /admin/login, /admin/mfa ── Supabase Auth (server only)
        ├── /admin/accept-invite, /admin/reset-password ── Supabase + public client
        ├── /admin protected shell ── server client ── /api/v1/auth/me + Bearer JWT
        ├── /admin/content ──────── server client ── /api/v1/admin/content + preview
        └── /auth/audit ────────── BFF client ───── X-BFF-Secret
```

- `src/app/(site)/` is the public route group. Its layout reads `GET /public/site`; the landing page reads `GET /public/landing`; `[legalPage]` accepts only `privacy`, `cookies`, `terms` and `accessibility`. Public routes are dynamic and every read uses `no-store`.
- `src/lib/site/content.ts` is the server-only public loader. A `404` becomes an unpublished state, while HTTP, network and configuration failures become an unavailable state; neither crashes the layout.
- `src/components/site/` holds structural views. The landing renderer keeps the fixed section order, omits empty service, project, proof, testimonial and FAQ groups, and renders only published payload fields. No brand assets, prices, clients, figures or claims are invented in code.
- Legal Markdown is rendered by `react-markdown` with `rehype-sanitize`; raw HTML is skipped. No site component uses raw HTML injection.
- `src/lib/site/enquiry-state.ts` is shared by the client form and the server action. `src/lib/site/enquiry-submit.ts` validates the form, checks same origin and calls the typed `createEnquiry` service. It handles `201`, `422`, `429` with `Retry-After`, `409 privacy_unavailable`, `409 privacy_notice_changed`, `400 turnstile_failed`, `503` with `details.fallback_email`, and network failure. There is no marketing opt-in.
- The consent version comes from `site.privacy_notice`; when it is absent the form is replaced by an honest unavailable state. The Turnstile site key is `NEXT_PUBLIC_TURNSTILE_SITE_KEY`; when it is unset the form says so rather than pretending to be usable.
- Metadata uses `NEXT_PUBLIC_APP_URL` for canonicals and Open Graph URLs. `sitemap.ts` and `robots.ts` list only fixed public routes and exclude `/admin`, `/auth` and `/status`.

- `src/lib/api/schema.d.ts` is generated by `openapi-typescript` from the backend contract. Do not edit it.
- `src/lib/api/client.ts` creates the typed `openapi-fetch` client, resolves `API_ORIGIN` and disables response caching.
- `src/lib/api/server.ts` is the server-only factory for authenticated requests. The Bearer token is injected by the BFF; it is never read from browser storage.
- `src/lib/api/public.ts` is the server-only factory for routes that need no token.
- `src/lib/api/bff-audit.ts` sends `POST /auth/audit` with `X-BFF-Secret`.
- `src/lib/api/errors.ts` normalises the backend `{error:{code,message,fields,details,request_id}}` envelope, plus network and non-envelope 5xx failures, into `ApiError`.
- Every service function returns `ApiResult<T>`: `{ok:true,data,status,headers}` or `{ok:false,error,status}`. HTTP and network failures are values, not thrown exceptions.
- `src/lib/api/services/` groups one function per OpenAPI operation: health, auth, public content, public enquiries, admin dashboard, admin content, approvals, media, admin enquiries, users, audit and preview. `serviceCoverage` maps all 53 operations and is checked against the YAML contract by `coverage.test.ts`.
- `src/lib/auth/` owns the server-only Supabase client, cookie flags, sign-in/TOTP/invite/reset flows, CSRF check, failed-login throttle, audit hashing and the protected-shell guard. There is no browser Supabase client.
- `src/proxy.ts` refreshes the Supabase session on `/admin/:path*` before a server component renders.
- `src/app/admin/(protected)/` is the guarded area. `/admin/content` lists the nine collections, `/admin/content/[collection]` filters and paginates, `/admin/content/[collection]/[id]` edits drafts and versions, and `/admin/preview/[collection]/[id]` reads the typed preview endpoint. `/admin/media`, `/admin/approvals`, `/admin/enquiries`, `/admin/users` and `/admin/audit` are the F5 screens. `src/app/admin/(auth)/` holds the public auth screens.
- `src/lib/admin/access.ts` resolves the cached admin profile and injects the Supabase access token into the server-only Bearer client. `src/lib/admin/data.ts` wraps the typed list/detail/version/preview services. `src/lib/admin/dashboard.ts` groups the data-only dashboard response using the generated collection model. `src/lib/admin/action-shell.ts` is the one server action shell: it runs same-origin/session preconditions, decodes FormData, calls the typed service, maps FastAPI errors through `issueFromError`, then redirects/revalidates. The route `actions.ts` files are small per-domain input adapters over that shell; role and field rules stay on FastAPI.
- `src/lib/admin/collection-model.generated.ts` is generated from `Backend/docs/content-collections.json` (emitted from backend collection declarations), and `collections.ts`, `starter-payload.ts`, dashboard labels/groups and create-form templates derive from it; do not edit the generated file. `src/lib/admin/collections.ts`, `query.ts`, `payload.ts`, `media-rules.ts`, `issue.ts` and `action-state.ts` are shared with the client. They contain no token, server client or auth import. `src/lib/admin/boundary.test.ts` enforces that split. `payload.ts` checks only JSON syntax and the collection discriminator; `media-rules.ts` is the browser upload preflight.
- `src/components/admin/` holds the shell navigation, list, editor, action forms, feedback and preview. The JSON editor checks only JSON syntax and the collection discriminator locally; FastAPI's 422 field errors are authoritative and rendered with the request id.
- The staff preview lists `Cache-Control: no-store` and `X-Robots-Tag: noindex, nofollow` in `next.config.ts`; the preview read also uses the no-store authenticated client.

The browser never calls FastAPI directly and never receives a Supabase key, an access token, `BFF_SHARED_SECRET` or a database credential. The BFF owns two host-only HttpOnly cookie sets: the Supabase session (`lc-sb-auth…`) and a signed admin session with no Supabase token. FastAPI accepts only Bearer JWTs. See `docs/auth.md` for the exact cookie model and the wording difference from the backend handoff.

## Security headers and CSP

`next.config.ts` adds a base header set to every route from `src/lib/security-headers.ts`:

| Header | Value |
| --- | --- |
| `Content-Security-Policy` | `default-src 'self'`; `frame-ancestors 'none'`; `object-src 'none'`; `form-action 'self'`; `script-src` limited to self, inline, Cloudflare Turnstile and (development only) `'unsafe-eval'`; `img-src`/`connect-src` add the Supabase project origin. |
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains; preload`, production only. |
| `X-Content-Type-Options` | `nosniff`. |
| `X-Frame-Options` | `DENY`. |
| `Referrer-Policy` | `strict-origin-when-cross-origin`; token routes override it to `no-referrer`. |
| `Permissions-Policy` | Camera, microphone, geolocation, payment, USB and browsing-topics denied. |

- The Supabase origin is derived from `SUPABASE_URL`, so only the project in use is allowed. When it is unset, no storage origin is allowed. Rebuild after changing `SUPABASE_URL` so the route manifest picks it up.
- Two exceptions are required by Next.js App Router: `'unsafe-inline'` in `script-src` for the inline hydration bootstrap and in `style-src` for inline style attributes. Replacing them with a nonce needs request-time proxy plumbing; until then this is the documented exception. `'unsafe-eval'` is development-only and never appears in the production policy, which the unit test and the smoke suite both assert.
- Turnstile is the only third-party script and frame; there is no CDN, analytics or font origin. If public media ever moves to a custom CDN, add that exact origin to `img-src` and rebuild.
- `poweredByHeader` is off, so `X-Powered-By` is not sent.

## End-to-end smoke suite

`e2e/stub-api.mjs` is a dependency-free Node HTTP server standing in for FastAPI. It serves `GET /health`, `GET /api/v1/public/site`, `GET /api/v1/public/landing`, `GET /api/v1/public/legal/{key}` and `POST /api/v1/public/enquiries` with neutral fixtures, plus two test-only controls for the status page. It returns the contract error envelope for a `404`, a validation `422`, a `503` health check and an unknown route.

`playwright.config.ts` starts the stub on `127.0.0.1:4010`; the second `webServer` builds the app and starts `next start` on `127.0.0.1:3100` with `API_ORIGIN` pointed at the stub. The values for Supabase, the BFF secret and Turnstile are explicit fakes. The specs replace `window.turnstile` with a local callback so the enquiry form gets a token without contacting Cloudflare.

Coverage is deliberately small and stable:

- Published landing, legal Markdown and the unknown-route `404`.
- Enquiry success through the server action and the backend `422` field-error mapping.
- Sitemap and robots contents (public routes only).
- Admin unauthenticated redirect and the sign-in render.
- `/status` reachable and unreachable (stub health toggle).
- Production security headers, the production CSP (no `'unsafe-eval'`), and the token-route no-store/no-referrer overrides.

The suite is not a CI gate. It needs a browser download and a production build, so it is documented as a local pre-deploy command. `pnpm test:e2e:install` downloads Chromium once; `pnpm test:e2e` runs the suite. Playwright prints a warning on distributions it does not officially support, even when the fallback build runs.

## Continuous integration

`.github/workflows/frontend-ci.yml` runs on changes under `Frontend/`, to `Backend/docs/openapi.yaml`, or to the workflow itself. It installs the pinned pnpm `12.23.0` and Node 24, then runs `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm api:check` and `pnpm build` as separate steps so a failure names the gate. `api:check` reads the backend contract from the same checkout. The workflow uses dummy environment values and no repository secret; it does not deploy.

## Deployment prerequisites (human-only, not done)

These steps need dashboards and credentials, so they are not part of this commit:

1. **Hosting**: a Vercel project for `Frontend/`, London region, with preview and production environments. Set `API_ORIGIN` to that environment's FastAPI origin. Set `NEXT_PUBLIC_APP_URL` to the environment origin exactly (no trailing slash). CI does not deploy.
2. **Environment variables**: `API_ORIGIN`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `BFF_SHARED_SECRET` and `NEXT_PUBLIC_TURNSTILE_SITE_KEY`, plus `NEXT_PUBLIC_APP_URL`. Never add `SUPABASE_SECRET_KEY`, a database URL, `TURNSTILE_SECRET_KEY` or `RESEND_API_KEY` to the frontend. `BFF_SHARED_SECRET` must match the backend value or `POST /auth/audit` and the admin cookie fail.
3. **Supabase Auth**: Site URL `https://<environment-origin>`; exact redirect URLs `https://<environment-origin>/auth/confirm`, `https://<environment-origin>/admin/reset-password` and `https://<environment-origin>/admin/accept-invite`. No wildcard. Repeat per environment, keep TOTP enabled and the password minimum at 12. See [docs/auth.md](docs/auth.md#manual-supabase-auth-settings).
4. **Cloudflare Turnstile**: a production widget for the deployed hostname; put the site key in `NEXT_PUBLIC_TURNSTILE_SITE_KEY` and the secret only in the backend. The production CSP already allows `https://challenges.cloudflare.com`.
5. **Supabase Storage**: create the `site-media` (public) and `proof-evidence` (private) buckets per `Backend/docs/deployment.md`, and add a CORS rule for each frontend origin on `PUT` with `content-type` and `x-upsert`.
6. **Manual checks before launch**: a real sign-in/TOTP/invite/reset pass; a media upload and signed download; the browser accessibility and six-breakpoint pass; approved copy, legal sign-off and a real Turnstile check; a staging header check (CSP, HSTS, nosniff, frame denial, no `X-Powered-By`), `Secure`/`__Host-` cookies over HTTPS and the proxy's forwarded-IP header; Sentry, Plausible (subject to legal confirmation), uptime monitoring, backups and a restore test.

## Source layout

```text
src/app/                 App Router pages and layouts
src/app/(site)/          Public landing, legal routes, 404/error, metadata routes
src/app/admin/           Auth screens, protected shell, content lists/editor and preview
src/app/auth/            Confirmation and expired-session route handlers
src/app/status/          Runtime health check page
src/components/site/     Public header, footer, landings, Markdown, enquiry form
src/components/admin/    Admin nav, lists, editor, action forms, preview
src/lib/api/             Generated types, clients, errors, services
src/lib/api/services/    One function per OpenAPI operation
src/lib/admin/           Server access/data/action shell plus shared collection, query, payload, media, issue and state helpers; generated collection model
src/lib/auth/            Server-only BFF auth, cookies, CSRF, throttle, guard
src/lib/site/            Public loaders, metadata, links, enquiry state and action
src/components/          Small shared form and UI components
src/test/                Vitest helpers, fixtures and the server-only stub
src/lib/security-headers.ts  Security headers and CSP builder shared with next.config.ts
e2e/                     Playwright smoke specs and the stub FastAPI stand-in
scripts/                 API type drift check
docs/plan.md             F0-F6 delivery tickets
docs/auth.md             BFF auth design and manual Supabase steps
```

## Tests

`pnpm test` runs 398 Vitest tests across 69 files with mocked `fetch` or mocked service functions; no test calls FastAPI or Supabase. Component view tests add `// @vitest-environment jsdom` and use the helpers in `src/test/react.tsx`; `src/test/site.ts` holds neutral public fixtures and `src/test/admin.ts` holds admin fixtures. `src/lib/site/boundary.test.ts` checks the public site for secrets, direct FastAPI calls, client-side server imports and raw HTML injection. `src/lib/admin/boundary.test.ts` checks that no admin client component imports the typed services, server client, auth runtime or token marker. `src/lib/security-headers.test.ts` covers the production/development CSP split and header set.

`pnpm test:e2e` runs 12 Playwright smoke tests against `e2e/stub-api.mjs` and a stubbed Turnstile. See "End-to-end smoke suite" above.

## Remaining before launch

F6 is complete in code; the deploy and third-party work is human-only. Still needed: a Vercel London preview/production setup with per-environment `API_ORIGIN` and `NEXT_PUBLIC_APP_URL`; exact Supabase Auth redirect URLs for each deployed origin (see `docs/auth.md`); a real Turnstile site key; the Supabase Storage buckets and CORS rule; a live FastAPI/Supabase pass for admin, media and enquiry flows; a staging smoke run; Sentry, Plausible (subject to legal confirmation), uptime checks, backups and a restore test; and the PRD launch checklist. F3 still needs approved copy, brand assets, legal sign-off and the browser accessibility/responsive pass; F4's content editor remains a JSON editor rather than typed forms.
