# Leafclutch UK frontend

Next.js App Router foundation for the public site and the `/admin` panel. Phase 1 is one app, one origin and one design system.

Status: F0-F4 are complete in code. The public landing page, four legal pages, enquiry form, metadata, sitemap and robots are built, and the admin content screens cover the draft, review, publish, unpublish, rollback, delete and order lifecycle. Approved copy, brand assets, the Turnstile site key, legal sign-off and a live backend/Supabase pass are still needed; see `docs/plan.md` and `docs/auth.md`.

## Setup

Requires Node 24 and pnpm 12.

```bash
pnpm install
cp .env.example .env.local
pnpm dev
```

The app runs at `http://localhost:3000`. `GET /status` checks the FastAPI liveness endpoint on each request and shows a reachable or unreachable state.

The BFF auth pages need Supabase Auth dashboard settings before a real sign-in works. See [docs/auth.md](docs/auth.md#manual-supabase-auth-settings): Site URL `http://localhost:3000`, exact redirect URLs for `/auth/confirm`, `/admin/reset-password` and `/admin/accept-invite`, TOTP enabled and password minimum 12.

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
| `/admin` | Signed admin session + `aal2` | Protected shell with profile, navigation, sign-out and the collection dashboard. |
| `/admin/content` | Signed admin session + `aal2` | Collection index and descriptions. |
| `/admin/content/[collection]` | Signed admin session + `aal2` | Status/`q` filters, cursor pagination, create and Admin ordering. |
| `/admin/content/[collection]/[id]` | Signed admin session + `aal2` | Draft/published tabs, JSON editor, version history and lifecycle actions. |
| `/admin/preview/[collection]/[id]` | Signed admin session + `aal2` | Authenticated staff preview of the stored draft, `no-store` and `noindex`. |
| `/admin/media`, `/admin/approvals` | Signed admin session + `aal2` | F5 placeholders; approvals recording is Admin-only. |
| `/admin/enquiries`, `/admin/users`, `/admin/audit` | Signed admin session + `aal2`, Admin | F5 placeholders; direct Editor visits return a forbidden state. |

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
| `pnpm api:generate` | Regenerate `src/lib/api/schema.d.ts` from `../Backend/docs/openapi.yaml`. |
| `pnpm api:check` | Regenerate in memory and fail if the committed types have drifted. |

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
- `src/lib/api/services/` groups one function per OpenAPI operation: health, auth, public content, public enquiries, admin content, approvals, media, admin enquiries, users, audit and preview. `serviceCoverage` maps all 52 operations and is checked against the YAML contract by `coverage.test.ts`.
- `src/lib/auth/` owns the server-only Supabase client, cookie flags, sign-in/TOTP/invite/reset flows, CSRF check, failed-login throttle, audit hashing and the protected-shell guard. There is no browser Supabase client.
- `src/proxy.ts` refreshes the Supabase session on `/admin/:path*` before a server component renders.
- `src/app/admin/(protected)/` is the guarded area. `/admin/content` lists the nine collections, `/admin/content/[collection]` filters and paginates, `/admin/content/[collection]/[id]` edits drafts and versions, and `/admin/preview/[collection]/[id]` reads the typed preview endpoint. Media, Approvals, Enquiries, Users and Audit are F5 placeholders. `src/app/admin/(auth)/` holds the public auth screens.
- `src/lib/admin/access.ts` resolves the cached admin profile and injects the Supabase access token into the server-only Bearer client. `src/lib/admin/data.ts` wraps the typed list/detail/version/preview services. `src/lib/admin/actions-core.ts` holds the testable lifecycle handlers; `src/app/admin/(protected)/content/actions.ts` adds same-origin checks, redirects and revalidation.
- `src/lib/admin/collections.ts`, `query.ts`, `payload.ts`, `issue.ts` and `action-state.ts` are shared with the client. They contain no token, server client or auth import. `src/lib/admin/boundary.test.ts` enforces that split.
- `src/components/admin/` holds the shell navigation, list, editor, action forms, feedback and preview. The JSON editor validates syntax, the collection discriminator and obvious required fields locally; server-side 422 field errors are authoritative and rendered with the request id.
- The staff preview lists `Cache-Control: no-store` and `X-Robots-Tag: noindex, nofollow` in `next.config.ts`; the preview read also uses the no-store authenticated client.

The browser never calls FastAPI directly and never receives a Supabase key, an access token, `BFF_SHARED_SECRET` or a database credential. The BFF owns two host-only HttpOnly cookie sets: the Supabase session (`lc-sb-auth…`) and a signed admin session with no Supabase token. FastAPI accepts only Bearer JWTs. See `docs/auth.md` for the exact cookie model and the wording difference from the backend handoff.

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
src/lib/admin/           Server access/data/actions plus shared collection, query, payload and issue helpers
src/lib/auth/            Server-only BFF auth, cookies, CSRF, throttle, guard
src/lib/site/            Public loaders, metadata, links, enquiry state and action
src/components/          Small shared form and UI components
src/test/                Vitest helpers, fixtures and the server-only stub
scripts/                 API type drift check
docs/plan.md             F0-F6 delivery tickets
docs/auth.md             BFF auth design and manual Supabase steps
```

## Tests

`pnpm test` runs 229 Vitest tests with mocked `fetch` or mocked service functions; no test calls FastAPI or Supabase. Component view tests add `// @vitest-environment jsdom` and use the helpers in `src/test/react.tsx`; `src/test/site.ts` holds neutral public fixtures and `src/test/admin.ts` holds admin fixtures. `src/lib/site/boundary.test.ts` checks the public site for secrets, direct FastAPI calls, client-side server imports and raw HTML injection. `src/lib/admin/boundary.test.ts` checks that no admin client component imports the typed services, server client, auth runtime or token marker.

## Next slice

F5: Media, Approvals, Enquiries, Users and Audit. F4 still needs a live run against FastAPI and a real Supabase project; the content editor remains a JSON editor rather than typed forms, and media/category pickers wait for F5. F3 still needs approved copy, brand assets, legal sign-off, a real Turnstile key and the browser accessibility/responsive pass.
