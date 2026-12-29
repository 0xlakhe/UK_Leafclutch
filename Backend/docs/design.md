# Leafclutch UK website — Phase 1 application design

Status: draft for review, 28 November 2026. Backend-only build: `Frontend/` and `Admin/` are placeholders for the frontend team. Confirmed integration: one Next.js app with `/admin`; a Next.js BFF owns Supabase sign-in, TOTP, reset and HttpOnly cookies, and calls FastAPI with a Bearer access token. FastAPI is self-hosted by the team for Phase 1; the backend is host-agnostic.

This is the application-design gate between the finished database schema and the build. The PRD remains authoritative for product scope; `Backend/docs/schema.md` remains authoritative for tables, lifecycle, approval gates, retention and RLS. This document sets the architecture, the API style, the frontend/admin shape, the testing bar and the order of work. It does not replace the PRD, the schema or the ADRs.

## 1. Scope

Phase 1 is one public landing page, four legal pages, an enquiry form and an invite-only admin panel. Next.js is confirmed as the frontend (28 November 2026). FastAPI is the only database client. Postgres and object storage are in Supabase London.

In scope:

- Public landing page in the section order from the PRD, with a sticky header, mobile menu, enquiry form, legal pages and 404.
- Admin at `/admin`: Supabase staff sign-in with TOTP, content editing, preview, draft/review/publish, approvals, media, enquiries, legal pages, users and site settings.
- Enquiries stored before email; internal and visitor email through an outbox with retries.
- SEO, analytics, monitoring, backups and the PRD launch checklist.

Out of scope for Phase 1: client accounts, payments, CRM, multi-language content, marketing automation, AI assistant, blog, careers, team profiles and separate service/project pages. The schema and slugs leave room for those later.

PRD stack deviation: the user approved FastAPI with SQLAlchemy and Alembic replacing PRD §9's Next.js route handlers and Prisma. No other stack change is approved by this deviation; Next.js remains the frontend and Supabase remains Postgres, Storage and Auth.

## 2. Design gates

The build starts only when each gate has an approved artifact. No feature implementation before its contract; no staging or production deployment before gate 3. Local implementation can start once its contract and tests are agreed.

| Gate | Artifact | Done when |
|---|---|---|
| 0. Data | `Backend/docs/schema.md`, `Backend/docs/adr/` | 27 tables, RLS 27, seven migrations at head `334652d7d6c9`. Complete. |
| 1. Backend application design | this document | Architecture, API style, security and build order approved. |
| 2. API contract | `Backend/docs/api.md` plus OpenAPI 3.1 | Every endpoint has request, response, errors, auth and role rules; examples cover the critical success and failure flows in the guide and key OpenAPI operations; the OpenAPI validator and `tests/test_openapi_contract.py` pass. |
| 3. Operations | `Backend/docs/deployment.md` plus an ADR | Self-hosted FastAPI host, environments, domains, secrets, CI, backups, restore test and monitoring approved. |
| 4. Backend build tickets | Issue tracker or `to-tickets` output | Vertical backend slices with acceptance checks and tests, ordered by dependency. |
| 5. Implementation | Code and tests | Each slice passes its contract, role, anonymous-read and PII checks. |

`Frontend/` and `Admin/` are placeholders. The frontend team owns UX, components, brand tokens and the generated TypeScript client; those are not gates for this backend build.

## 3. System architecture

```mermaid
flowchart LR
    Visitor[Visitor] --> Next[Next.js public site and /admin]
    Staff[Staff] --> Next
    Next -->|sign-in, TOTP, reset| Auth[Supabase Auth]
    Next -->|/api/v1 with Bearer JWT| API[FastAPI]
    API -->|JWKS verify, Admin API| Auth
    API --> PG[(Supabase Postgres, London)]
    API --> Storage[(Supabase Storage, London)]
    API --> Mail[Resend]
    API --> Turnstile[Cloudflare Turnstile verify]
    API --> Sentry[Sentry]
    Next --> Analytics[Plausible]
```

- **Next.js** (App Router, TypeScript, Tailwind) renders the public site and the admin. Public pages are server-rendered for SEO. Admin pages are client-heavy forms with a server-rendered shell. A server-side BFF owns Supabase Auth calls and HttpOnly cookies; there is no browser Supabase client.
- **Supabase Auth** is the identity provider: passwords (bcrypt), email confirmation, TOTP factors, recovery of credentials and session storage. Staff accounts are created by the first-Admin bootstrap or app-managed invite acceptance; public sign-ups are disabled.
- **FastAPI** owns all business rules, authorisation, publishing, approvals, enquiries and email outbox. It is the only database client. It verifies Supabase access tokens through JWKS and is a Bearer-only consumer. The browser never receives a database credential, a Supabase API key or a Data API key.
- **Postgres** is Supabase London, accessed through SQLAlchemy async. `public.users` is a profile keyed by `auth.users.id`. The schema and its guards are the last line of defence; services do not bypass them.
- **Storage** is Supabase Storage London: a public bucket for site images, a private bucket for proof evidence served through short-lived signed URLs.
- **Resend** sends visitor confirmations and internal enquiry alerts from the sending subdomain. Sending happens after the enquiry commit, through the outbox.
- **Cloudflare Turnstile** is verified server-side. The frontend receives only the public site key.
- **Plausible** is cookieless analytics, subject to legal confirmation. **Sentry** and an uptime checker cover errors and availability.

### 3.1 Request and deployment topology

- Next.js deploys to Vercel, London (`lhr1`), from the repository.
- FastAPI is self-hosted by the team for Phase 1. The frontend does not depend on the host: it calls relative `/api/v1`; Next.js server code calls `API_ORIGIN`, set per environment, with an `Authorization: Bearer` access token. The host must provide: HTTPS, a UK/London region, `/health` now (`/health/ready` joins in the deploy slice), a path-preserving base URL, normal request timeouts, a worker or scheduler for the outbox and retention jobs, secrets in the environment, and Sentry/uptime. The BFF sets and reads its own HttpOnly cookie; FastAPI never sets a cookie. This is decision **D-HOST**, owned by the team and closed by ADR 0006.
- Supabase project, Auth and Storage buckets are London (`eu-west-2`). One project per environment.
- Cloudflare holds DNS and DNSSEC. Next.js and FastAPI sit on the approved domain; no second proxy in front of Vercel unless deliberately configured.
- Three environments: development, staging, production, each with its own Supabase project, Auth configuration, buckets, Resend key, Turnstile key and secrets. Production data is never copied down.

### 3.2 Auth and cookies

Supabase Auth is the identity provider (ADR 0007), reached only from the Next.js server-side BFF:

- The browser posts sign-in, TOTP, invite-acceptance and password-reset forms to Next.js route handlers/server actions. Those run server-side Supabase Auth calls using server-only `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. No browser Supabase client is shipped; the browser never receives a Supabase key, the backend's secret key or a token readable from JavaScript.
- The BFF sets two host-only HttpOnly cookies (`Secure` in production, `SameSite=Lax`, `Path=/`, no `Domain`): a Supabase session cookie managed by `@supabase/ssr`, and a signed admin-session cookie containing only `{sub, aal, exp}`. Raw Supabase tokens are never exposed to browser JavaScript, client components or `localStorage`, but they are held in an HttpOnly cookie rather than a separate server-side store; a dedicated store is future hardening. The admin cookie lifetime is not the Supabase session lifetime; Supabase enforces expiry and refresh.
- Every FastAPI call from the BFF carries `Authorization: Bearer <access token>`. FastAPI accepts no cookie, so browser CSRF cannot reach it; CSRF protection remains the BFF's same-origin responsibility for its own form posts.
- FastAPI verifies the JWT against `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`: ES256 signature, issuer `https://<ref>.supabase.co/auth/v1`, audience `authenticated`, expiry. It caches JWKS for no longer than the documented window and refreshes around key rotation.
- After verification, FastAPI loads `public.users` by `sub` and rejects a missing or disabled profile. Role comes only from `public.users.role`, never `user_metadata`. Admin operations additionally require `aal2`; `aal1` returns `403 mfa_required`.
- `POST /auth/session` treats the verified JWT email as authoritative: if it differs from `public.users.email`, FastAPI updates the profile email in the same transaction. It never copies `name` or role from `user_metadata`. If another profile already owns the email, the unique constraint returns `409 email_conflict` and the profile is unchanged; an Admin resolves the duplicate.
- The BFF writes `auth.sign_out` and self-service `auth.password_reset` through `POST /auth/audit` with `X-BFF-Secret`, alongside `auth.sign_in_failed`. `POST /auth/session` writes `auth.sign_in`; the admin reset endpoints write their own audit rows. The audit vocabulary stays `auth.sign_in`, `auth.sign_in_failed`, `auth.sign_out`, `auth.invite`, `auth.invite_accept`, `auth.password_reset` and `auth.mfa_enrolled`.
- Sign-in throttle: the BFF allows 5 failed attempts per 15 minutes per email+IP, then a 15-minute backoff/lock; Supabase's built-in sign-in and verification limits also apply. There is no FastAPI lock table. Failures are audited through `POST /auth/audit` with the SHA-256 email hash, meeting PRD AD-10.
- Sessions: the Supabase session settings in `docs/deployment.md` configure the inactivity timeout, timebox and JWT lifetime. The timebox is effective at refresh plus up to one JWT lifetime, so it is not a hard 7-day cut-off. FastAPI enforces the hard 12-hour idle boundary from `users.last_seen_at` and returns `401 session_idle` when it is absent or older than 12 hours. `/auth/session` initialises `last_seen_at` when absent and refreshes it on sign-in. There is no custom session table and FastAPI does not read `auth.sessions` for the session response.
- Invites are app-managed for seven days and sent through the Resend outbox. Acceptance creates a confirmed Supabase user through the Admin API, inserts the profile and marks the invite accepted. Supabase's invite email is not used; `mailer_otp_exp` stays at one hour for password reset. Admins list invites by derived status (`pending`, `accepted`, `expired`, `revoked`), with `q` and cursor pagination; the token hash is never returned.
- Disabling a user sets `users.disabled_at`, bans the Supabase user and calls `public.revoke_user_sessions(uuid)`, a `SECURITY DEFINER` function that deletes their `auth.sessions` rows as the migration role. Enabling clears the ban and `disabled_at`. There is no admin sign-out-all endpoint.
- An Admin can change a staff display name through `PATCH /admin/users/{id}` alongside role/disabled; the shared display-name rule trims, requires 1–200 characters, rejects ASCII controls and accepts normal Unicode. The audit action is `user.name_change` with metadata only (no old or new name), and a name-only change does not trigger the last-Admin guard.
- The first Admin is created by `scripts/create_admin.py` through the Supabase Admin API and a profile insert; no TOTP encryption key exists.

Decision **D-AUTH-PROVIDER** is closed: Supabase Auth, not custom credential handling. Decision **D-AUTH-TRANSPORT** is revised and closed: the BFF owns the HttpOnly cookies between browser and BFF, and forwards a Bearer JWT to FastAPI. Supabase tokens are never exposed to browser JavaScript, but they are held in an HttpOnly cookie rather than a server-side store; a dedicated store is future hardening. A FastAPI cookie session, CSRF token and custom login/MFA/reset endpoints are removed.

### 3.3 Caching and publishing

- Public content reads return published versions only, with `Cache-Control: public, s-maxage=60, stale-while-revalidate=300` and an ETag.
- Next.js server components fetch the public landing payload with a 60-second revalidate and a `landing` cache tag. Publishing calls a private Next.js revalidate endpoint with a shared secret; the 60-second TTL is the fallback that satisfies the PRD's one-minute rule.
- Admin responses, drafts, previews and enquiries are `no-store`, `noindex`, and never cached at the edge.
- Preview is an authenticated admin route, not a public share link: `/admin/preview/{type}/{id}` renders the draft with `noindex` and `no-store`.

### 3.4 Background work

The email outbox and retention jobs are not run inside a request. A worker polls `email_outbox` with `FOR UPDATE SKIP LOCKED`, sends through Resend with exponential backoff, and records failures for Sentry. Phase 1 exposes two entry points: `app.workers.email_worker` for the outbox and `app.workers.retention` for the 24-month enquiry hard delete, 12-month audit deletion under the transaction-local retention exception, and delivered staff invite/recovery link purging. The self-hosted host must run them as separate processes or scheduled jobs. No email is sent before the enquiry commit.

The Phase 1 rate-limit boundary is Cloudflare edge limiting plus exactly one API worker (D-RATE-LIMIT, closed). The enquiry limiter remains an in-process fixed window behind a `RateLimiter` protocol as a backstop inside that one process; counters are per process and cleared on restart. No durable rate-limit store is added in Phase 1. Running more than one API worker requires a durable store and a contract change.

## 4. API contract

The API is REST over JSON, versioned under `/api/v1`. FastAPI generates OpenAPI 3.1; the Next.js client is generated from it (`openapi-typescript` plus `openapi-fetch` or equivalent), so the contract and the client cannot drift. A Postman collection can be generated for runnable examples and CI, but the OpenAPI document is the single maintained contract.

### 4.1 Contract rules

- **Errors:** `{ "error": { "code": "...", "message": "...", "fields": { ... }, "request_id": "..." } }`. Field errors are safe and user-facing; internal details never leave the server.
- **Status codes:** 200/201 for success, 204 for empty success, 400 malformed, 401 unauthenticated or idle/invalid token, 403 role, disabled user or missing `aal2`, 404 not found, 409 version/state/email conflict, 422 validation, 429 from the public enquiry limiter only (Cloudflare edge rules can also return 429 before FastAPI), 503 dependency unavailable with a direct email fallback for enquiries.
- **Pagination:** cursor-based `{ items, next_cursor }` for admin lists and enquiries; admin content lists use keyset paging over the collection adapter's declared order (ordered collections `(published_sort_order, id)`, page sections `(position, id)`, legal pages by fixed rank then `id`, site settings `(settings_key, id)`, default fallback `(id,)`), with invalid cursors returning `422 validation_error` on `cursor`; public arrays are bounded.
- **Concurrency:** drafts carry a version number; `If-Match` or an explicit version field rejects a stale save with 409.
- **Idempotency:** publish and approval are guarded by state and unique constraints. Phase 1 has no general idempotency-key store; the enquiry form prevents double-submit and rate limits apply. Add a small key table if duplicate enquiries appear in practice.
- **Auth and roles:** FastAPI requires a valid Supabase Bearer token on every non-public endpoint. Every admin endpoint checks Admin or Editor on the server and requires `aal2`; enquiries are Admin-only. Public endpoints never expose drafts, users, evidence or audit rows.
- **Request identity:** every request gets a request id; logs and Sentry use it. Logs never contain enquiry contents, note bodies, tokens, passwords, email hashes or MFA secrets.

### 4.2 Endpoint map

| Group | Endpoints | Notes |
|---|---|---|
| Health | `GET /health`, `GET /health/ready` | Liveness now; `/health/ready` and its database check are part of the deploy slice. |
| Auth | `GET /auth/invites/{token}`, `POST /auth/invites/accept`, `POST /auth/session`, `GET /auth/me`, `POST /auth/audit` | Invite acceptance creates the Supabase user; `POST /auth/session` registers a successful BFF sign-in and returns the profile; `POST /auth/audit` records BFF-only failures with `X-BFF-Secret`. Sign-in, TOTP, reset, logout and cookies are BFF/Supabase, not FastAPI. |
| Public content | `GET /public/site`, `GET /public/landing`, `GET /public/legal/{key}` | Published only; the layout fetches `/public/site`, the page fetches landing or legal content. |
| Public enquiries | `POST /public/enquiries` | Honeypot, Turnstile, rate limit, validation, commit, outbox. |
| Admin content | `/admin/content/{collection}` and `/admin/content/{collection}/{id}` for sections, services, categories, projects, proof, FAQs, legal pages, products, settings; legal/product approve actions | List/read/create, new draft version, submit review, publish, unpublish, versions, rollback, soft delete (Admin any currently unpublished non-fixed item; Editor own draft that is not currently published). Collection names match the schema. |
| Admin ordering | `POST /admin/content/{collection}/order` | Collection-level Publish order. |
| Admin approvals | `GET/POST /admin/approvals`, `POST /admin/approvals/{id}/revoke` | Version-scoped client proof; private evidence. |
| Admin media | `POST /admin/media/uploads`, `POST /admin/media`, `GET/PATCH/DELETE /admin/media/{id}`, signed URL | Presigned upload, alt text, visibility; private evidence never becomes public. Delete: Admin any live unreferenced upload, Editor only their own unreferenced upload. |
| Admin enquiries | `GET /admin/enquiries`, `GET/PATCH /admin/enquiries/{id}`, notes, export, delete | Admin only; delete is hard and cascades notes/outbox. |
| Admin users | `GET /admin/users`, `GET /admin/users/invites`, `GET/PATCH /admin/users/{id}`, `POST /admin/users/invites`, `POST /admin/users/invites/{id}/resend`, `DELETE /admin/users/invites/{id}`, `POST /admin/users/{id}/password-reset`, `POST /admin/users/{id}/mfa/reset` | Admin-only and `aal2`; invite list filters `pending`, `accepted`, `expired`, `revoked` and never exposes the token hash; last-Admin rule enforced in service and database; disabling bans and deletes Supabase sessions. |
| Admin audit | `GET /admin/audit` | Read-only, 12-month retention, no PII. |
| Preview | `GET /admin/preview/{collection}/{id}` | Authenticated draft render; noindex and no-store. |

The detailed contract is `Backend/docs/api.md`; the machine-readable schema is `Backend/docs/openapi.yaml`. This design fixes the boundary and does not duplicate the schema lifecycle.

## 5. Frontend integration (frontend team; not built here)

This section is the frontend team's scope. The backend build does not implement UI, design tokens or the TypeScript client; it is retained so the API's integration assumptions stay visible.

### 5.1 App structure

Confirmed: **one Next.js app in `Frontend/`** with route groups `(site)` and `(admin)`, plus a shared design-system module. The PRD puts the admin at `/admin` in the same app; one app gives one origin for cookies, one design system and one Vercel deploy. The `Admin/` placeholder stays for admin-only component or documentation until a separate app is justified. Decision **D-APP-STRUCTURE** is closed: do not start a second app.

### 5.2 Route map

Public: `/`, `/privacy`, `/cookies`, `/terms`, `/accessibility`, `not-found`. Phase 2 adds `/services/[slug]`, `/work/[slug]`, `/blog`, `/careers`.

Admin: `/admin/login`, `/admin/mfa`, `/admin/accept-invite`, `/admin/reset-password`, `/admin` dashboard, `/admin/content/[collection]`, `/admin/content/[collection]/[id]`, `/admin/preview/[collection]/[id]`, `/admin/approvals`, `/admin/media`, `/admin/enquiries`, `/admin/enquiries/[id]`, `/admin/users`, `/admin/settings`, `/admin/audit`, `/admin/account`.

### 5.3 Public site

- Header: brand logo, fixed Phase 1 menu, Enquire button; sticky and keyboard/touch accessible.
- Sections in PRD order: hero, proof figures, services, "Not sure what you need?", featured work, how we work, about, testimonials, FAQs, contact.
- Proof figures and testimonials hide when empty; project cards show only approved, unexpired content.
- Contact shows email, phone only if staffed, UK working hours, reply promise and what happens next.
- Legal pages render legal-page versions; footer shows the legal company details from site settings.
- Responsive at 320, 375, 768, 1024, 1366 and 1440px; no sideways scroll; 44px tap targets.

### 5.4 Admin screens

- Supabase sign-in, TOTP challenge/enrolment, invite acceptance, password reset, account/MFA.
- Dashboard: recent enquiries, drafts in review, approvals expiring.
- Content lists with status, last changed by/when, filters and reorder.
- Content editor: draft and published tabs, section-specific forms from the Pydantic payload contract, preview, save draft, submit review, publish/unpublish, version history and rollback, delete (Admin any currently unpublished non-fixed item; Editor their own draft that is not currently published).
- Approvals: record, evidence upload, expiry and revoke.
- Media library: upload, alt text required for public images, usage, private evidence, delete (Admin any live unreferenced upload; Editor their own unreferenced upload; `409 media_in_use` while referenced).
- Enquiries: list, filters, status, notes, first reply, export, hard delete.
- Users: invite, display name, role, disable, password reset, factor reset, last-Admin guard.
- Settings: company, contact, hours, footer links, SEO defaults; draft and publish.
- Audit: read-only.

Every screen defines empty, loading, error, success and permission states. Editors see no publish controls and no delete control for content they do not own or that is currently published or in review, or for media uploaded by someone else or an unrecorded uploader; the server rejects those actions anyway.

### 5.5 Design system

The brand guide and assets are required inputs. Do not invent colours, fonts or claims. The design system will define:

- Tokens: colour, typography, spacing, radius, shadow, motion, breakpoints — sourced from the Leafclutch brand guide and exposed as CSS variables plus Tailwind theme.
- Components: Button, Link, Input, Select, Textarea, Checkbox, FormField/Error, Card, Accordion, Table, Pagination, Badge/Status, Toast, Dialog, Tabs, MediaPicker.
- States: hover, focus-visible, active, disabled, loading, success, error; visible focus ring on every control.
- Accessibility: WCAG 2.2 AA, semantic headings, keyboard support, screen-reader labels, error announcement, reduced motion, 44px targets.
- Performance: server components by default, minimal client JavaScript, next/image, font subsetting, LCP < 2.5s, CLS < 0.1, TBT ≤ 200ms.
- SEO: `lang="en-GB"`, one H1, unique title and meta description, Open Graph, Organization/Service/FAQ JSON-LD, sitemap and robots, hreflang to the Nepal site. The public content reads return `seo.default_social_image_url`, an absolute Storage URL for `og:image`; the frontend uses it as-is rather than rebuilding the path.

### 5.6 Content inputs

Before public UI build: approved landing copy, service categories and services, 3–6 approved projects with screenshots, proof figures/testimonials/logos with permission records, FAQs, contact/legal details, privacy/cookie/terms/accessibility wording, brand assets and the booking link. No placeholder claims or invented numbers. This is the PRD's company-side workstream.

## 6. Modules and seams

Use deep modules: a small interface, substantial behaviour behind it, tested through the same seam. API routers stay thin; workflow sits in services; the database guards remain the last line.

FastAPI code is organised as feature packages under `app/features/<feature>/`. Each package owns its router, schemas and use cases; shared infrastructure stays in `app/core`, `app/db` (including `app/db/models`), and `app/adapters`.

- `auth`: Supabase JWT verification, profile resolution, invite acceptance, profile status and admin-only MFA resets. Interface: `current_staff(token)`, `require_role(...)`, `accept_invite(token, password)`, `record_auth_event(...)`. Supabase Auth itself owns credentials, TOTP and sessions.
- `users`: invite, display name, role, disable/enable, password-reset link, factor reset and the staff/pending-invite summary. Interface: `invite`, `resend`, `revoke_invite`, `update_user`, `reset_password`, `reset_mfa`, `get_staff_summary`.
- `content`: identity + version reads and writes, collection declarations, shared content invariants and publish/unpublish/rollback/order, plus the content pipeline and review-queue summary. `workflow.py` owns the complete mutation sequence (lock, version store, pointer/state transition, audit, commit, detail, revalidation); `queries.py` is the separate read interface over explicit `records.py` helpers; `invariants.py` owns payload discriminator, category, Media-reference, publication-gate and reference blockers; the collection adapters declare the list order and keyset cursor key consumed by list reads and order responses; `admin_contract.py` emits the Admin collection descriptor. Interface: `workflow` mutations, read use cases, `get_content_summary`.
- `approvals`: record, revoke, active/expired checks and the active/expiring summary; live private proof-evidence validation is delegated to shared Media rules in `app/db/media_rules.py`. Interface: require_active(subject), record, revoke, `get_approvals_summary`.
- `media`: complete lifecycle operations (presigned upload, verified completion, visibility move with compensation, soft delete against one reference map with Admin any live unreferenced row / Editor own-upload ownership check, reconciliation and repair), live public/private Media preconditions reused by content, approvals and public reads, database-guard error translation, signed URLs and Media summary counts. `lifecycle.py` owns the operations, `references.py` derives the reference map from collection declarations plus approval evidence, shared Media rules live in `app/db/media_rules.py`, and the storage adapter stays behind the lifecycle. Adapter: storage.
- `enquiries`: validate, anti-spam, persist, export, delete and the Admin-only aggregate summary; Enquiry consent-version and published Service reads go through `public_site.published`. Interface: submit, list, update, delete, `get_enquiries_summary`.
- `outbox`: enqueue and deliver. Adapter: email sender.
- `public_site`: published-only landing, Site settings and Legal page reads behind one published-read seam. The seam owns published-version joins, the active/unexpired Approval record gate, the shared approved Legal-version gate, live public Media resolution, collection payload identity/Media-field declarations and omit-and-log hydration; `landing.py`, `site.py` and `legal.py` are thin page projections over it. It also serves Enquiry's approved privacy-version and published Service-title reads.
- `audit`: append-only audit writes, retention, the bounded read, dashboard activity counts and the recent activity list.
- `dashboard`: role-gated composition of feature-owned summary models. It decides which summary interfaces an Admin or Editor may call and assembles the data-only response; it owns no feature query or rule.
- `health`: focused liveness and readiness read interfaces.

External adapters: `EmailSender` (Resend or console in development), `Storage` (Supabase or local fake), `TurnstileVerifier`, `SupabaseAdmin` (secret-key calls for user creation, ban and factor reset), `Clock` for expiry tests, `AuditWriter`. Introduce an adapter only where a real second implementation exists (test/dev or provider swap). Do not wrap SQLAlchemy in a second generic repository layer.

Next.js modules: generated API client, auth/session, admin feature modules, design system, preview, public section renderers and the enquiry form. Admin mutations use one server action shell (`Frontend/src/lib/admin/action-shell.ts`) for same-origin/session preconditions, FormData decoding, typed service calls, error-envelope mapping and success redirect/revalidation; route `actions.ts` files are small input adapters. The Frontend collection model, labels, dashboard groups, create templates and starter payloads are generated from `Backend/docs/content-collections.json` (emitted from backend collection declarations); `pnpm api:check` and a backend contract test fail on drift. The frontend does not reimplement approval, publishing or role rules; local checks stay limited to JSON syntax/discriminator parsing and browser upload preflight.

## 7. Security, privacy and compliance

- HTTPS only, HSTS, CSP, no framing, no MIME sniffing, strict referrer policy; admin and preview noindex.
- Supabase password hashing and TOTP factors; the BFF owns an HttpOnly session cookie; FastAPI verifies JWTs and never sees a password, TOTP secret or refresh token; hard 12-hour idle boundary from `last_seen_at`; last-Admin protection; BFF failed-login throttle and Supabase auth rate limits.
- Turnstile, honeypot and a server rate limit on enquiries; validation in the browser and again on the server.
- Uploads checked for type and size; public alt text required; proof evidence private and signed. Completion verifies the stored size and type; visibility moves copy, commit and remove the old copy with compensation, and `scripts/reconcile_media_storage.py` repairs an interrupted move. Editorial media references are guarded in the database against a concurrent soft delete. Media soft delete checks the Admin role or Editor uploader ownership in the lifecycle before the reference map; another or null uploader returns `403 forbidden` and referenced media returns `409 media_in_use`.
- Server-only database access; no Supabase Data API; RLS deny-by-default; the API connects as the dedicated `leafclutch_api` login role with `BYPASSRLS` and only the documented `public` DML plus `EXECUTE` on `public.revoke_user_sessions(uuid)`; migrations run as the `postgres`/owner role.
- Secrets in environment or secret manager; never in the repository, browser code or logs.
- Audit log append-only, 12 months, no message contents, note bodies, raw email addresses, hashes, tokens or secrets.
- Enquiries are personal data: 24-month retention, hard delete on request and by the job; export for access requests.
- Privacy notice published before the form collects data; consent notice version recorded; processors and Nepal access/transfer assessed; legal sign-off required.
- Three environments; production data never copied down; daily backups and a tested restore to staging before launch.

## 8. Testing and quality

- Backend: 559 pytest tests against real local PostgreSQL: database invariants and schema guards, payload/configuration/health/readiness checks, OpenAPI and collection/workflow contracts, auth/session/JWT/invites, staff lifecycle including display-name editing, public content reads, enquiries and outbox, admin content/collections/projects/proof/products, follow-up deletion ownership, indexes and keyset pagination, media references and storage adapters, audit, retention, observability, request logging and development seed including the local Docker workflow. Transactional rollback; local `auth.users` stub; no Supabase, Cloudflare, Resend or Sentry calls.
- Contract: OpenAPI validates; `tests/test_openapi_contract.py` checks the collection union, envelopes, anonymous operations, bearer/BFF security, admin MFA annotations, schema shapes and tags/responses. A Postman collection can add runnable assertions without becoming a second contract. The frontend team generates the TypeScript client from the spec.
- Frontend team: Playwright for the public enquiry and admin publish flows; axe for WCAG 2.2 AA; Lighthouse at 375px and 1366px; browser matrix from the PRD.
- CI: GitHub Actions runs backend lint, type-check, pytest, migration/drift check, contract validation, secret scanning and dependency alerts. Frontend CI belongs to the frontend team.
- Definition of done per backend slice: tests pass, role and anonymous checks pass, no PII in logs, docs/ADR updated, and the PRD acceptance check for that slice is verifiable.

## 9. Build sequence

Build vertical slices, not layers. Each slice ends in a demoable path with tests.

1. **Foundation:** API contract and OpenAPI, Pydantic collection union, contract test, environment/config skeleton, CI, error envelope, request IDs, logging baseline. No feature endpoints yet.
2. **Auth foundation:** Supabase JWT/JWKS verification, profile resolution, `aal2` gate, idle boundary, invite acceptance, BFF audit/session endpoints, admin user lifecycle; tests. Sign-in/TOTP/reset UI is the frontend team's BFF work.
3. **Public content API:** site, landing and legal payloads, cache headers, published-only queries; tests. No Next.js pages.
4. **Enquiry API:** validation, Turnstile/honeypot/rate limit, storage, outbox, confirmation/internal messages, failure/retry states; tests. No form.
5. **Admin content API:** page sections, services/categories, FAQs, settings, draft/review/publish/preview/versions/order; then projects/proof/approvals/media; then legal pages and products. Each with role checks and audit.
6. **Enquiries admin API:** list, filters, status, notes, first reply, export and hard delete.
7. **Integrations and launch:** Resend, Supabase Storage, Sentry, uptime, backups/restore, real content, legal sign-off and the backend launch checklist. Frontend team handles UI and browser checks.

Dependencies: auth before admin content; content before public read; enquiry can run in parallel with admin content after auth; launch last. The frontend team can start from the API contract in parallel.

## 10. Decisions and status

Closed decisions:

| ID | Decision | Status |
|---|---|---|
| D-HOST | FastAPI hosting | Closed by ADR 0006: self-hosted by the team for Phase 1. The frontend is host-agnostic via `API_ORIGIN`; §3.1 is the deployment contract. |
| D-APP-STRUCTURE | One Next.js app or separate public/admin apps | Closed: one app in `Frontend/` with `/admin`; `Admin/` stays a placeholder. |
| D-AUTH-PROVIDER | Identity provider | Closed by ADR 0007: Supabase Auth owns passwords, email confirmation, TOTP factors and sessions; FastAPI is a Bearer consumer. |
| D-AUTH-TRANSPORT | Cookie vs bearer | Closed: the BFF owns the HttpOnly session cookies; Supabase tokens are never exposed to browser JavaScript but live in an HttpOnly cookie rather than a server-side store; FastAPI accepts only Bearer JWTs and has no CSRF token endpoint. |
| D-3 | Products in Phase 1 | Closed: placeholder-only. PRD SV-2 (p.7) is a Must: products show only when management approves them for UK sale or demo, and entries can be switched off in admin. The minimal products table and admin API stay, but no placeholder is published; the launch checklist forbids placeholder text and unapproved claims (p.24). |
| D-RATE-LIMIT | Rate limiting | Closed: Cloudflare edge rate-limit rules plus exactly one API worker. The public enquiry limiter stays in-process behind the `RateLimiter` protocol as a per-process backstop; no durable store is added in Phase 1. FastAPI does not rate-limit `POST /auth/audit` or admin mutations, and `docs/api.md`/`docs/openapi.yaml` say so. A durable store or a second worker requires a contract change. |
| D-DB-ROLE | Database role | Closed: the running API connects as the dedicated `leafclutch_api` login role with `BYPASSRLS`, only `public` table DML and sequence use, and `EXECUTE` on `public.revoke_user_sessions(uuid)`. It has no `auth` schema or table privileges and no DDL. The `SECURITY DEFINER` function is owned by the migration role, pins `search_path` to `public, pg_temp`, deletes one user's `auth.sessions` rows and returns the count; `EXECUTE` is revoked from `PUBLIC`/`anon`/`authenticated`/`service_role` and granted only to `leafclutch_api`. Migrations run as the `postgres`/owner role. `scripts/create_runtime_role.sql` creates and rotates the role and fails closed on a missing grant or any `auth` table privilege. This closes the hosted Supabase `auth`-grant blocker; staging and production role/function creation and verification remain launch steps. |

Open decisions:

| ID | Decision | Recommendation | Needed before |
|---|---|---|---|
| D-BRAND | Brand tokens, logo and fonts | Frontend team; source from the Leafclutch brand guide, do not invent | Frontend gate (external) |
| D-HEADER | Header logo/CTA fixed or editable | Frontend team; fixed brand chrome, with a small migration if it becomes editable | Frontend gate (external) |
| D-EMAIL | Email provider | Resend, per the PRD; Postmark as fallback | Enquiry slice |
| D-ANALYTICS | Analytics | Plausible cookieless; GA4 only with consent | Launch |
| D-PUSH | Push branch | Branch stays local until the user says push | Any time |

## 11. Design approval checkpoint

- [ ] This backend design approved.
- [ ] API contract approved; OpenAPI validates; `tests/test_openapi_contract.py` passes. The generated TypeScript client is the frontend team's deliverable.
- [ ] Hosting, environments, domains, secrets, CI and backup/restore approved by the team.
- [ ] Content and legal inputs scheduled with owners.
- [ ] Backend build tickets sliced with acceptance checks.
- [ ] No backend implementation beyond the existing schema until these are met. The frontend team can start from the API contract in parallel.

## References

- PRD: `../Leafclutch UK Website — Product Requirements Document (1).pdf`
- Schema: `Backend/docs/schema.md`
- API contract: `Backend/docs/api.md`
- OpenAPI: `Backend/docs/openapi.yaml`
- Decisions: `Backend/docs/adr/`
- Supabase Auth findings: `Backend/docs/research/supabase-auth.md`
- Domain terms: `Backend/GLOSSARY.md`
- Repo rules: `AGENTS.md`, `Backend/AGENTS.md`
