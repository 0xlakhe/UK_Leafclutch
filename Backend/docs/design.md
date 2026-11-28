# Leafclutch UK website — Phase 1 application design

Status: draft for review, 28 November 2026. Backend-only build: `Frontend/` and `Admin/` are placeholders for the frontend team. Confirmed integration: one Next.js app with `/admin` and HttpOnly cookies through the same-origin Next.js proxy. FastAPI hosting is mentor-owned; the backend is host-agnostic.

This is the application-design gate between the finished database schema and the build. The PRD remains authoritative for product scope; `Backend/docs/schema.md` remains authoritative for tables, lifecycle, approval gates, retention and RLS. This document sets the architecture, the API style, the frontend/admin shape, the testing bar and the order of work. It does not replace the PRD, the schema or the ADRs.

## 1. Scope

Phase 1 is one public landing page, four legal pages, an enquiry form and an invite-only admin panel. Next.js is confirmed as the frontend (28 November 2026). FastAPI is the only database client. Postgres and object storage are in Supabase London.

In scope:

- Public landing page in the section order from the PRD, with a sticky header, mobile menu, enquiry form, legal pages and 404.
- Admin at `/admin`: staff sign-in with TOTP, content editing, preview, draft/review/publish, approvals, media, enquiries, legal pages, users and site settings.
- Enquiries stored before email; internal and visitor email through an outbox with retries.
- SEO, analytics, monitoring, backups and the PRD launch checklist.

Out of scope for Phase 1: client accounts, payments, CRM, multi-language content, marketing automation, AI assistant, blog, careers, team profiles and separate service/project pages. The schema and slugs leave room for those later.

## 2. Design gates

The build starts only when each gate has an approved artifact. No feature implementation before its contract; no staging or production deployment before gate 3. Local implementation can start once its contract and tests are agreed.

| Gate | Artifact | Done when |
|---|---|---|
| 0. Data | `Backend/docs/schema.md`, `Backend/docs/adr/` | 31 tables, 48 tests (32 schema + 16 contract), clean migration and RLS verified. Complete. |
| 1. Backend application design | this document | Architecture, API style, security and build order approved. |
| 2. API contract | `Backend/docs/api.md` plus OpenAPI 3.1 | Every endpoint has request, response, errors, auth and role rules; examples cover the critical success and failure flows in the guide and key OpenAPI operations; the OpenAPI validator and `tests/test_openapi_contract.py` pass. |
| 3. Operations | `Backend/docs/deployment.md` plus an ADR | Mentor-owned host, environments, domains, secrets, CI, backups, restore test and monitoring approved. |
| 4. Backend build tickets | Issue tracker or `to-tickets` output | Vertical backend slices with acceptance checks and tests, ordered by dependency. |
| 5. Implementation | Code and tests | Each slice passes its contract, role, anonymous-read and PII checks. |

`Frontend/` and `Admin/` are placeholders. The frontend team owns UX, components, brand tokens and the generated TypeScript client; those are not gates for this backend build.

## 3. System architecture

```mermaid
flowchart LR
    Visitor[Visitor] --> Next[Next.js public site and /admin]
    Staff[Staff] --> Next
    Next -->|/api/v1 through same-origin proxy, HttpOnly cookie| API[FastAPI]
    API --> PG[(Supabase Postgres, London)]
    API --> Storage[(Supabase Storage, London)]
    API --> Mail[Resend]
    API --> Turnstile[Cloudflare Turnstile verify]
    API --> Sentry[Sentry]
    Next --> Analytics[Plausible]
```

- **Next.js** (App Router, TypeScript, Tailwind) renders the public site and the admin. Public pages are server-rendered for SEO. Admin pages are client-heavy forms with a server-rendered shell.
- **FastAPI** owns all business rules, auth, publishing, approvals, enquiries and email outbox. It is the only database client. The browser never receives a database credential or a Supabase Data API key.
- **Postgres** is Supabase London, accessed through SQLAlchemy async. The schema and its guards are the last line of defence; services do not bypass them.
- **Storage** is Supabase Storage London: a public bucket for site images, a private bucket for proof evidence served through short-lived signed URLs.
- **Resend** sends visitor confirmations and internal enquiry alerts from the sending subdomain. Sending happens after the enquiry commit, through the outbox.
- **Cloudflare Turnstile** is verified server-side. The frontend receives only the public site key.
- **Plausible** is cookieless analytics, subject to legal confirmation. **Sentry** and an uptime checker cover errors and availability.

### 3.1 Request and deployment topology

- Next.js deploys to Vercel, London (`lhr1`), from the repository.
- FastAPI hosting is mentor-owned. The frontend does not depend on the host: it calls relative `/api/v1` and Next.js proxies to `API_ORIGIN`, set per environment. The host must provide: HTTPS, a UK/London region, `/health` and `/health/ready`, a path-preserving base URL, `Set-Cookie` and headers passed through the proxy, normal request timeouts, a worker or scheduler for the outbox and retention jobs, secrets in the environment, and Sentry/uptime. Verify external rewrites preserve `Set-Cookie`; if they do not, use a Next.js route-handler proxy. This is decision **D-HOST**, owned by the mentors.
- Supabase project and Storage buckets are London (`eu-west-2`). One project per environment.
- Cloudflare holds DNS and DNSSEC. Next.js and FastAPI sit on the approved domain; no second proxy in front of Vercel unless deliberately configured.
- Three environments: development, staging, production, each with its own Supabase project, buckets, Resend key, Turnstile key and secrets. Production data is never copied down.

### 3.2 Auth and cookies

The confirmed transport is HttpOnly cookies behind a same-origin Next.js proxy:

- The browser calls `https://<site>/api/v1/...`; Next.js rewrites `/api/*` to FastAPI. FastAPI's `Set-Cookie` passes through the proxy, so the session cookie is first-party.
- Cookie: `__Host-leafclutch_session`, `Secure`, `HttpOnly`, `SameSite=Lax`, `Path=/`. No token in `localStorage` or readable JavaScript.
- Server-side session with a 12-hour sliding idle limit and a 7-day absolute cap. Logout revokes the row; disabling a user invalidates access.
- CSRF: SameSite plus an `Origin`/`Referer` check on state-changing requests; a double-submit token for admin mutations if the API contract needs it.
- Admin and public share the origin. The public page never reads the admin session. Admin pages check `/auth/me` and the server re-checks every action.

Decision **D-AUTH-TRANSPORT** is confirmed: HttpOnly `__Host-` cookies through the same-origin Next.js proxy. A separate `api.` origin with bearer tokens is no longer planned.

### 3.3 Caching and publishing

- Public content reads return published versions only, with `Cache-Control: public, s-maxage=60, stale-while-revalidate=300` and an ETag.
- Next.js server components fetch the public landing payload with a 60-second revalidate and a `landing` cache tag. Publishing calls a private Next.js revalidate endpoint with a shared secret; the 60-second TTL is the fallback that satisfies the PRD's one-minute rule.
- Admin responses, drafts, previews and enquiries are `no-store`, `noindex`, and never cached at the edge.
- Preview is an authenticated admin route, not a public share link: `/admin/preview/{type}/{id}` renders the draft with `noindex` and `no-store`.

### 3.4 Background work

The email outbox and retention jobs are not run inside a request. A worker polls `email_outbox` with `FOR UPDATE SKIP LOCKED`, sends through Resend with exponential backoff, and records failures for Sentry. The same worker runs the enquiry 24-month deletion and audit 12-month retention. The mentor-owned host must run the worker as a separate process or scheduled job. No email is sent before the enquiry commit.

## 4. API contract

The API is REST over JSON, versioned under `/api/v1`. FastAPI generates OpenAPI 3.1; the Next.js client is generated from it (`openapi-typescript` plus `openapi-fetch` or equivalent), so the contract and the client cannot drift. A Postman collection can be generated for runnable examples and CI, but the OpenAPI document is the single maintained contract.

### 4.1 Contract rules

- **Errors:** `{ "error": { "code": "...", "message": "...", "fields": { ... }, "request_id": "..." } }`. Field errors are safe and user-facing; internal details never leave the server.
- **Status codes:** 200/201 for success, 204 for empty success, 400 malformed, 401 unauthenticated, 403 role or CSRF failure, 404 not found, 409 version/state conflict, 422 validation, 429 rate limited, 503 dependency unavailable with a direct email fallback for enquiries.
- **Pagination:** cursor-based `{ items, next_cursor }` for admin lists and enquiries; public arrays are bounded.
- **Concurrency:** drafts carry a version number; `If-Match` or an explicit version field rejects a stale save with 409.
- **Idempotency:** publish and approval are guarded by state and unique constraints. Phase 1 has no general idempotency-key store; the enquiry form prevents double-submit and rate limits apply. Add a small key table if duplicate enquiries appear in practice.
- **Auth and roles:** every admin endpoint checks Admin or Editor on the server. Enquiries are Admin-only. Public endpoints never expose drafts, users, evidence or audit rows.
- **Request identity:** every request gets a request id; logs and Sentry use it. Logs never contain enquiry contents, note bodies, tokens, TOTP secrets or password hashes.

### 4.2 Endpoint map

| Group | Endpoints | Notes |
|---|---|---|
| Health | `GET /health`, `GET /health/ready` | Liveness and DB readiness. |
| Auth | `GET /auth/csrf`, `GET /auth/invites/{token}`, `POST /auth/invites/accept`, `POST /auth/login`, `POST /auth/mfa/verify`, `POST /auth/mfa/recovery`, `GET /auth/me`, `POST /auth/logout`, `POST /auth/password/forgot`, `POST /auth/password/reset`, `POST /auth/password/change` | Invite sets password and TOTP; login returns an MFA challenge, not a session, until TOTP succeeds. |
| Public content | `GET /public/site`, `GET /public/landing`, `GET /public/legal/{key}` | Published only; the layout fetches `/public/site`, the page fetches landing or legal content. |
| Public enquiries | `POST /public/enquiries` | Honeypot, Turnstile, rate limit, validation, commit, outbox. |
| Admin content | `/admin/content/{collection}` and `/admin/content/{collection}/{id}` for sections, services, categories, projects, proof, FAQs, legal pages, products, settings; legal/product approve actions | List/read/create, new draft version, submit review, publish, unpublish, versions, rollback, soft delete. Collection names match the schema. |
| Admin ordering | `POST /admin/content/{collection}/order` | Collection-level Publish order. |
| Admin approvals | `GET/POST /admin/approvals`, `POST /admin/approvals/{id}/revoke` | Version-scoped client proof; private evidence. |
| Admin media | `POST /admin/media/uploads`, `POST /admin/media`, `PATCH /admin/media/{id}`, signed URL | Presigned upload, alt text, visibility; private evidence never becomes public. |
| Admin enquiries | `GET /admin/enquiries`, `GET/PATCH /admin/enquiries/{id}`, notes, export, delete | Admin only; delete is hard and cascades notes/outbox. |
| Admin users | `GET/POST /admin/users`, `PATCH /admin/users/{id}`, invite/resend/disable | Last-Admin rule enforced in service and database. |
| Admin audit | `GET /admin/audit` | Read-only, 12-month retention, no PII. |
| Preview | `GET /admin/preview/{collection}/{id}` | Authenticated draft render; noindex and no-store. |

The detailed contract is `Backend/docs/api.md`; the machine-readable schema is `Backend/docs/openapi.yaml`. This design fixes the boundary and does not duplicate the schema lifecycle.

## 5. Frontend integration (frontend team; not built here)

This section is the frontend team's scope. The backend build does not implement UI, design tokens or the TypeScript client; it is retained so the API's integration assumptions stay visible.

### 5.1 App structure

Confirmed: **one Next.js app in `Frontend/`** with route groups `(site)` and `(admin)`, plus a shared design-system module. The PRD puts the admin at `/admin` in the same app; one app gives one origin for cookies, one design system and one Vercel deploy. The `Admin/` placeholder stays for admin-only component or documentation until a separate app is justified. Decision **D-APP-STRUCTURE** is closed: do not start a second app.

### 5.2 Route map

Public: `/`, `/privacy`, `/cookies`, `/terms`, `/accessibility`, `not-found`. Phase 2 adds `/services/[slug]`, `/work/[slug]`, `/blog`, `/careers`.

Admin: `/admin/login`, `/admin/mfa`, `/admin` dashboard, `/admin/content/[collection]`, `/admin/content/[collection]/[id]`, `/admin/preview/[collection]/[id]`, `/admin/approvals`, `/admin/media`, `/admin/enquiries`, `/admin/enquiries/[id]`, `/admin/users`, `/admin/settings`, `/admin/audit`, `/admin/account`.

### 5.3 Public site

- Header: brand logo, fixed Phase 1 menu, Enquire button; sticky and keyboard/touch accessible.
- Sections in PRD order: hero, proof figures, services, "Not sure what you need?", featured work, how we work, about, testimonials, FAQs, contact.
- Proof figures and testimonials hide when empty; project cards show only approved, unexpired content.
- Contact shows email, phone only if staffed, UK working hours, reply promise and what happens next.
- Legal pages render legal-page versions; footer shows the legal company details from site settings.
- Responsive at 320, 375, 768, 1024, 1366 and 1440px; no sideways scroll; 44px tap targets.

### 5.4 Admin screens

- Sign-in, TOTP challenge, invite acceptance, password reset, account/MFA.
- Dashboard: recent enquiries, drafts in review, approvals expiring.
- Content lists with status, last changed by/when, filters and reorder.
- Content editor: draft and published tabs, section-specific forms from the Pydantic payload contract, preview, save draft, submit review, publish/unpublish, version history and rollback, delete (Admin).
- Approvals: record, evidence upload, expiry and revoke.
- Media library: upload, alt text required for public images, usage, private evidence.
- Enquiries: list, filters, status, notes, first reply, export, hard delete.
- Users: invite, role, disable, last-Admin guard.
- Settings: company, contact, hours, footer links, SEO defaults; draft and publish.
- Audit: read-only.

Every screen defines empty, loading, error, success and permission states. Editors see no publish/delete controls and the server rejects those actions anyway.

### 5.5 Design system

The brand guide and assets are required inputs. Do not invent colours, fonts or claims. The design system will define:

- Tokens: colour, typography, spacing, radius, shadow, motion, breakpoints — sourced from the Leafclutch brand guide and exposed as CSS variables plus Tailwind theme.
- Components: Button, Link, Input, Select, Textarea, Checkbox, FormField/Error, Card, Accordion, Table, Pagination, Badge/Status, Toast, Dialog, Tabs, MediaPicker.
- States: hover, focus-visible, active, disabled, loading, success, error; visible focus ring on every control.
- Accessibility: WCAG 2.2 AA, semantic headings, keyboard support, screen-reader labels, error announcement, reduced motion, 44px targets.
- Performance: server components by default, minimal client JavaScript, next/image, font subsetting, LCP < 2.5s, CLS < 0.1, TBT ≤ 200ms.
- SEO: `lang="en-GB"`, one H1, unique title and meta description, Open Graph, Organization/Service/FAQ JSON-LD, sitemap and robots, hreflang to the Nepal site.

### 5.6 Content inputs

Before public UI build: approved landing copy, service categories and services, 3–6 approved projects with screenshots, proof figures/testimonials/logos with permission records, FAQs, contact/legal details, privacy/cookie/terms/accessibility wording, brand assets and the booking link. No placeholder claims or invented numbers. This is the PRD's company-side workstream.

## 6. Modules and seams

Use deep modules: a small interface, substantial behaviour behind it, tested through the same seam. API routers stay thin; workflow sits in services; the database guards remain the last line.

FastAPI modules:

- `auth`: invite, credentials, TOTP, sessions, reset, throttling. Interface: authenticate, begin session, verify MFA, revoke.
- `content`: identity + version reads and writes, collection rules. Interface: create draft, save version, list versions, get draft/published.
- `publishing`: validate, publish, unpublish, rollback, order. Interface: publish(item, version, actor), unpublish, rollback.
- `approvals`: record, revoke, active/expired checks. Interface: require_active(subject), record, revoke.
- `media`: upload metadata, alt text, visibility, signed URLs. Adapter: storage.
- `enquiries`: validate, anti-spam, persist, export, delete. Interface: submit, list, update, delete.
- `outbox`: enqueue and deliver. Adapter: email sender.
- `settings`, `audit`, `users`: focused interfaces; no pass-through modules.

External adapters: `EmailSender` (Resend or console in development), `Storage` (Supabase or local fake), `TurnstileVerifier`, `Clock` for expiry tests, `AuditWriter`, `SessionStore`. Introduce an adapter only where a real second implementation exists (test/dev or provider swap). Do not wrap SQLAlchemy in a second generic repository layer.

Next.js modules: generated API client, auth/session, admin feature modules, design system, preview, public section renderers and the enquiry form. The frontend does not reimplement approval, publishing or role rules; it renders the API's answers and errors.

## 7. Security, privacy and compliance

- HTTPS only, HSTS, CSP, no framing, no MIME sniffing, strict referrer policy; admin and preview noindex.
- Passwords Argon2id; TOTP encrypted with Fernet; tokens hashed at rest; 12-hour idle/7-day absolute sessions; last-Admin protection; login throttling.
- Turnstile, honeypot and a server rate limit on enquiries; validation in the browser and again on the server.
- Uploads checked for type and size; public alt text required; proof evidence private and signed.
- Server-only database access; no Supabase Data API; RLS deny-by-default; least-privilege API role.
- Secrets in environment or secret manager; never in the repository, browser code or logs.
- Audit log append-only, 12 months, no message contents, note bodies, hashes, tokens or secrets.
- Enquiries are personal data: 24-month retention, hard delete on request and by the job; export for access requests.
- Privacy notice published before the form collects data; consent notice version recorded; processors and Nepal access/transfer assessed; legal sign-off required.
- Three environments; production data never copied down; daily backups and a tested restore to staging before launch.

## 8. Testing and quality

- Backend: 48 tests (32 schema + 16 contract) plus future API tests with `httpx.AsyncClient`, service tests, role checks, anonymous-read denial, auth/MFA/session flows, enquiry validation/spam/rate limits, outbox retry and retention. Real Postgres; transactional rollback.
- Contract: OpenAPI validates; `tests/test_openapi_contract.py` checks the collection union, envelopes, anonymous operations and tags/responses. A Postman collection can add runnable assertions without becoming a second contract. The frontend team generates the TypeScript client from the spec.
- Frontend team: Playwright for the public enquiry and admin publish flows; axe for WCAG 2.2 AA; Lighthouse at 375px and 1366px; browser matrix from the PRD.
- CI: GitHub Actions runs backend lint, type-check, pytest, migration/drift check, contract validation, secret scanning and dependency alerts. Frontend CI belongs to the frontend team.
- Definition of done per backend slice: tests pass, role and anonymous checks pass, no PII in logs, docs/ADR updated, and the PRD acceptance check for that slice is verifiable.

## 9. Build sequence

Build vertical slices, not layers. Each slice ends in a demoable path with tests.

1. **Foundation:** API contract and OpenAPI, Pydantic collection union, contract test, environment/config skeleton, CI, error envelope, request IDs, logging baseline. No feature endpoints yet.
2. **Auth API:** invite acceptance, login, TOTP, session cookie, logout, reset, role checks; tests. No admin shell.
3. **Public content API:** site, landing and legal payloads, cache headers, published-only queries; tests. No Next.js pages.
4. **Enquiry API:** validation, Turnstile/honeypot/rate limit, storage, outbox, confirmation/internal messages, failure/retry states; tests. No form.
5. **Admin content API:** page sections, services/categories, FAQs, settings, draft/review/publish/preview/versions/order; then projects/proof/approvals/media; then legal pages and products. Each with role checks and audit.
6. **Enquiries admin API:** list, filters, status, notes, first reply, export and hard delete.
7. **Integrations and launch:** Resend, Supabase Storage, Sentry, uptime, backups/restore, real content, legal sign-off and the backend launch checklist. Frontend team handles UI and browser checks.

Dependencies: auth before admin content; content before public read; enquiry can run in parallel with admin content after auth; launch last. The frontend team can start from the API contract in parallel.

## 10. Open decisions

| ID | Decision | Recommendation | Needed before |
|---|---|---|---|
| D-HOST | FastAPI hosting | Mentor-owned. The frontend is host-agnostic via `API_ORIGIN` and the Next.js proxy; §3.1 is the deployment contract. | Deployment gate (mentors) |
| D-APP-STRUCTURE | One Next.js app or separate public/admin apps | Closed: one app in `Frontend/` with `/admin`; `Admin/` stays a placeholder. | Closed |
| D-AUTH-TRANSPORT | Cookie vs bearer | Closed: HttpOnly `__Host-` cookie through a same-origin Next.js `/api` proxy. | Closed |
| D-BRAND | Brand tokens, logo and fonts | Frontend team; source from the Leafclutch brand guide, do not invent | Frontend gate (external) |
| D-3 | Products in Phase 1 | The schema already has a minimal products table; decide whether any product is published | Content/API |
| D-HEADER | Header logo/CTA fixed or editable | Frontend team; fixed brand chrome, with a small migration if it becomes editable | Frontend gate (external) |
| D-EMAIL | Email provider | Resend, per the PRD; Postmark as fallback | Enquiry slice |
| D-ANALYTICS | Analytics | Plausible cookieless; GA4 only with consent | Launch |
| D-RATE-LIMIT | Enquiry rate-limit store | Cloudflare edge limit plus a small Postgres throttle table or managed Redis | Enquiry slice |
| D-PUSH | Push branch | Branch stays local until the user says push | Any time |

## 11. Design approval checkpoint

- [ ] This backend design approved.
- [ ] API contract approved; OpenAPI validates; `tests/test_openapi_contract.py` passes. The generated TypeScript client is the frontend team's deliverable.
- [ ] Hosting, environments, domains, secrets, CI and backup/restore approved with the mentors.
- [ ] Content and legal inputs scheduled with owners.
- [ ] Backend build tickets sliced with acceptance checks.
- [ ] No backend implementation beyond the existing schema until these are met. The frontend team can start from the API contract in parallel.

## References

- PRD: `../Leafclutch UK Website — Product Requirements Document (1).pdf`
- Schema: `Backend/docs/schema.md`
- API contract: `Backend/docs/api.md`
- OpenAPI: `Backend/docs/openapi.yaml`
- Decisions: `Backend/docs/adr/`
- Domain terms: `Backend/GLOSSARY.md`
- Repo rules: `AGENTS.md`, `Backend/AGENTS.md`
