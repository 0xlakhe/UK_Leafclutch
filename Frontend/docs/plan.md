# Frontend delivery plan

Status: F0-F6 complete in code on `prabesh-00`; F2 manual Supabase verification, the F3 visual/content review, the F4/F5 live backend verification and the F6 deploy steps remain outstanding. This plan covers the Next.js app in `Frontend/`; it does not change the backend plan or contract. The app is a local test harness for verifying the backend, not the production frontend and not part of the handover.

## Current baseline

- Backend contract: `Backend/docs/openapi.yaml`, 53 operations.
- Generated types: `src/lib/api/schema.d.ts` (openapi-typescript 7.13).
- Service layer: 12 domain modules, one typed function per operation, all returning `ApiResult<T>`.
- Tests: 398 Vitest tests across 69 files with React Testing Library and jsdom for component views; mocked `fetch` or mocked service calls, no backend or Supabase calls.
- E2E: 12 Playwright smoke tests against a deterministic stub API; no real backend, Supabase or Turnstile call.
- CI: `.github/workflows/frontend-ci.yml` runs lint, typecheck, test, api:check and build on changes to `Frontend/` or the backend contract.
- Security headers: HSTS in production, nosniff, referrer policy, frame denial, permissions policy and a CSP limited to self, Turnstile and the Supabase project origin.
- Status page: `/status`, dynamic, no build-time FastAPI request.
- Public site: `(site)` route group, landing, four legal pages, sanitised Markdown, enquiry form, metadata, sitemap and robots.
- Admin content: protected shell, collection lists, draft/published editor, version history, staff preview and the legal/product approval actions.
- Admin operations: media library with signed Storage transfers, approvals, enquiry handling and CSV export, users and invites, and the audit log, all gated server-side by role and `aal2`.

## F0 - Foundation

Status: Done.

- [x] Next.js App Router, TypeScript strict, Tailwind, ESLint, Vitest.
- [x] pnpm pinned with `packageManager` and a committed lockfile.
- [x] Scripts for dev, build, lint, typecheck, test, api:generate and api:check.
- [x] `.env.example`, `.gitignore`, README and frontend agent rules.
- [x] Minimal root page; no invented marketing copy.
- [x] `/status` server-only health check with a graceful unreachable state.

Acceptance: `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build` and `pnpm api:check` pass.

## F1 - Typed API client and service layer

Status: Done.

- [x] `openapi-typescript` generates `src/lib/api/schema.d.ts`; the file is committed.
- [x] Drift check regenerates in memory and fails on any difference.
- [x] `openapi-fetch` client with `API_ORIGIN`, typed paths and no-store reads.
- [x] Server-only authenticated factory with an injected Bearer token.
- [x] Server-only public factory with no token.
- [x] `ApiError` normalises the backend envelope, request ids, field errors, retry hints, network failures and non-envelope 5xx responses.
- [x] `ApiResult<T>` is the one return shape for all services.
- [x] BFF audit helper sends `X-BFF-Secret`.
- [x] Services for health, auth, public content, public enquiries, admin dashboard, admin content, approvals, media, admin enquiries, users, audit and preview.
- [x] Contract coverage test parses the YAML and checks all 53 path + method pairs.

Acceptance: the coverage test fails when a contract operation is added or removed without a matching service change.

## F2 - BFF auth

Status: Done in code; real Supabase end-to-end verification and dashboard settings are manual. Details are in `docs/auth.md`.

Goal: Supabase sign-in, TOTP, invite acceptance and reset stay server-side; the browser gets only HttpOnly cookies.

- [x] Server-only Supabase client using `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`; no browser Supabase client.
- [x] Password sign-in, TOTP challenge and enrolment, sign-out.
- [x] Invite acceptance using `GET /auth/invites/{token}` and `POST /auth/invites/accept`.
- [x] Password reset and recovery flow; keep `mailer_otp_exp` at one hour.
- [x] HttpOnly, Secure in production, SameSite=Lax session cookie with no `Domain`; tokens remain unreadable by browser JavaScript (see the wording note in `docs/auth.md`).
- [x] Call `POST /auth/session` after a successful `aal2` sign-in and `GET /auth/me` for the shell.
- [x] Call `POST /auth/audit` with the BFF secret for failed sign-in, sign-out and reset; hash the email with SHA-256.
- [x] Five failed attempts per 15 minutes per email + IP, then a 15-minute backoff. In-memory and per instance.
- [x] Same-origin CSRF protection on BFF form posts; no FastAPI login, MFA, logout or CSRF endpoint.
- [x] Route tests for cookie flags, aal routing, idle-session handling and the no-token-in-browser boundary.

Acceptance: a staff member can sign in, enrol or verify TOTP, accept an invite, reset a password and sign out without any token, Supabase key or shared secret reaching browser code. Requires Supabase project values and redirect URLs.

Manual verification outstanding:

- [ ] Set Site URL `http://localhost:3000` and the exact redirect URLs `/auth/confirm`, `/admin/reset-password`, `/admin/accept-invite` in the development Supabase project.
- [ ] Run the real sign-in, TOTP, invite and recovery flows with a staff test account and an authenticator app.
- [x] Reconcile the cookie wording with the lead; `Backend/docs/deployment.md` §4.4.2 now documents the two-cookie HttpOnly model, and the backend design decision is updated.

## F3 - Public site

Status: Done in code. Approved copy, brand assets and legal sign-off are still outstanding; the responsive checks below need a browser.

- [x] `(site)` route group and shared layout fed by `GET /public/site`.
- [x] Landing sections in fixed order from `GET /public/landing`; omit empty sections, projects without current approval and unpublished content.
- [x] Legal pages at the four fixed keys, rendered from sanitised Markdown.
- [x] Enquiry form with Turnstile, consent version, validation, rate-limit feedback and the privacy-unavailable state.
- [x] 404, metadata, sitemap and robots. Structured data is deferred until the SEO and brand model is approved.
- [x] Responsive and accessibility rules implemented: semantic landmarks, labelled fields, error announcement, focus-visible, 44px targets and reduced motion. The browser pass is tracked below.

Implementation notes:

- `src/lib/site/content.ts` is server-only and reads the three public endpoints through `createPublicClient` with no-store. A `404` becomes an honest unpublished state; HTTP and network failures become an unavailable state.
- `src/components/site/` holds structural renderers. Section order is fixed, empty service/project/proof/testimonial/FAQ groups are omitted, and only fields present in the published payload are rendered.
- Legal Markdown uses `react-markdown` with `rehype-sanitize`; raw HTML is skipped. No site component uses raw HTML injection.
- The enquiry server action checks same origin and calls the typed `createEnquiry` service. It handles `201`, `422`, `429` with `Retry-After`, `409 privacy_unavailable`, `409 privacy_notice_changed`, `400 turnstile_failed`, `503` with `details.fallback_email`, and network failure. There is no marketing opt-in.
- Metadata uses `NEXT_PUBLIC_APP_URL` for canonicals and Open Graph URLs. `/sitemap.xml` and `/robots.txt` list only fixed public routes; admin, auth and status are excluded.

Acceptance: public reads are server-rendered, unpublished content is never rendered, and the enquiry flow handles 422, 429, 503 and network failure states. Blocked on approved copy, brand assets and legal sign-off.

Manual verification outstanding:

- [ ] Review all six breakpoints in a browser for sideways scroll and 44px targets.
- [ ] Run a keyboard and screen-reader pass on the landing page, legal pages and enquiry form.
- [ ] Approve landing copy, company details, legal text and the privacy notice version.
- [ ] Set the real Cloudflare Turnstile site key and test the widget and server-side verification.
- [ ] Confirm the social image decision; the API exposes an ID but no public URL, so Open Graph images are omitted for now.

## F4 - Admin content

Status: Done in code. Live backend/Supabase verification and a browser pass are outstanding; tests use mocked services and never call FastAPI.

- [x] `/admin` shell behind the BFF session and `aal2`; Editor/Admin differences come from the server profile.
- [x] Content list filters, status, pagination and reorder.
- [x] Content editor with draft/published tabs, save, submit, publish, unpublish, rollback, version history and delete.
- [x] Optimistic concurrency with `If-Match` / `expected_version_id`; surface `409 version_conflict` with a reload path.
- [x] Preview route using `GET /admin/preview/{collection}/{id}`.
- [x] Legal-page and product approval actions with the correct role gate.

Implementation notes:

- The shell is `src/app/admin/(protected)/layout.tsx` plus `src/components/admin/admin-nav.tsx`. Content, Media, Approvals, Enquiries, Users and Audit are separate links. Media is open to Editors; Approvals, Enquiries, Users and Audit are Admin-only and are hidden from Editors and refused on a direct visit. At the end of F4 the five non-content routes were placeholders; F5 replaced them.
- `/admin/content` lists the nine collections. `/admin/content/[collection]` handles status, `q`, category and proof-kind filters, cursor pagination, draft/published indicators, last-changed metadata, create, delete links into the editor and Admin ordering. Fixed collections show their refusal reasons and omit create, delete and reorder.
- `/admin/content/[collection]/[id]` renders draft and published tabs, a JSON payload editor for the current draft, server-side 422 field errors, version history, version inspection and all lifecycle actions the collection and role allow. Local validation catches only JSON syntax and the collection discriminator; FastAPI remains authoritative for every field.
- A seeded fixed/singleton item with no draft and no published version renders a starter payload from `src/lib/admin/starter-payload.ts` with the action "Create first draft". The starter templates come from the generated backend collection descriptor (`Backend/docs/content-collections.json`) and cover the ten page sections, the four legal pages and the site-settings singleton; they are neutral shapes, not finished copy. A published item with no draft keeps the unpublish explanation because the contract has no create-from-published save. Site settings still needs its required company details and contact email before the API accepts the draft.
- The Admin collection model (`collection-model.generated.ts`) is generated from `Backend/docs/content-collections.json`; it owns collection capability metadata, labels, keys, dashboard groups, create templates and starter payloads. `pnpm api:check` fails when the Frontend model drifts from the backend descriptor; backend tests fail when the descriptor drifts from collection declarations.
- `src/lib/admin/action-shell.ts` runs the shared action path: same-origin/session preconditions, FormData decode, typed service call, `issueFromError` mapping, then redirect/revalidation. The content route adapter sends `If-Match` and `expected_version_id` together when a draft exists and sends neither for a first draft; on `409 version_conflict` it reloads the item to expose the current draft id. It redirects `401 session_idle`/`invalid_token` to `/auth/session-expired`, `mfa_required` to `/admin/mfa`, and renders `403`, `404`, `409`, `422` and `503` with the backend request id; role and field rules stay on FastAPI.
- `src/lib/admin/access.ts` resolves the cached admin profile and injects the Supabase access token into `createServerClient` on the server only. No admin client component imports the services, server client or auth runtime.
- Fixed collections, the site-settings singleton, the four legal keys, service-category selection, proof kinds, media ids and client-approval gates have collection-specific affordances. Projects and proof items never fabricate an approval; legal and product approval call their typed endpoints and remain Admin-only.
- `/admin/preview/[collection]/[id]` reads `GET /admin/preview/{collection}/{id}`, renders the stored draft with a clear staff-preview banner, and is covered by `next.config.ts` headers for `Cache-Control: no-store` and `X-Robots-Tag: noindex, nofollow`.
- Tests at F4 completion: 229 Vitest tests, including list filters/pagination, draft save conflict, publish/unpublish/rollback, role-gated controls, fixed refusals, legal/product approval, preview headers and local JSON validation.

Remaining typing and UX gap:

- The editor is a JSON payload editor, not typed forms. Category labels use the live category slug until a typed picker exists. Media references are pasted ids from the F5 Media library; the JSON editor still has no picker. Client approvals are recorded in the F5 Approvals screen before a project or proof item can publish. The order panel loads the full collection (up to ten 100-item pages) and refuses to submit if the collection is larger, rather than making a partial order.
- A live run against FastAPI and a real Supabase project still needs to prove token refresh, the aal2 redirects and every lifecycle transition end to end.

Acceptance: every admin content operation in the service layer is exercised through the UI, and server-side 401/403/409 responses produce recoverable states.

## F5 - Media, approvals, enquiries, users and audit

Status: Done in code. Live FastAPI/Supabase verification, a browser pass and the Storage CORS check remain outstanding; tests use mocked services and never call FastAPI.

- [x] Media library with direct upload, metadata completion, alt text, visibility, signed URLs and delete guards.
- [x] Approval record, revoke, expiry and private evidence.
- [x] Enquiry list, detail, status, notes, first reply, CSV export and hard delete.
- [x] Users and invites: invite, resend, revoke, role change, disable, password reset and MFA reset.
- [x] Audit log with filters; never render filtered sensitive values.
- [x] Permission checks are server-side; hidden controls are not a security boundary.

Implementation notes:

- Routes: `/admin/media`, `/admin/media/[id]`, `/admin/approvals`, `/admin/enquiries`, `/admin/enquiries/[id]`, `/admin/enquiries/export` (route handler), `/admin/users` and `/admin/audit`. All are dynamic and keep the existing `noindex` headers. `src/app/admin/(protected)/loading.tsx` and `error.tsx` give the section screens consistent loading and unexpected-failure states.
- Upload is three steps: a same-origin server action (`presignMediaUploadAction`) asks FastAPI for a two-hour Storage upload URL; the browser PUTs the bytes to that URL with `src/lib/admin/media-upload.ts`; a second server action completes the record with the bucket, object key, checksum and dimensions. No file passes through Next.js and no Supabase secret reaches the browser. Public uploads require a JPEG/PNG/WebP/AVIF image and alt text; private uploads are PDFs only. Byte caps stay a backend setting.
- Every F5 mutation route uses `src/lib/admin/action-shell.ts`: it checks same origin and session, decodes the form, calls the typed service and maps `403`, `409 media_in_use`, `last_admin`, `email_conflict` and `422` field errors through `issueFromError`. No client role gate or mirrored field validator remains; `service-data.ts` holds the server-only loaders and each route `actions.ts` is a small input adapter.
- Approvals record a project or proof-item version with a London civil approval date, an optional expiry and live private evidence. The picker offers the current draft and published version of each item plus a manual id for older versions. States come from the API's `active` flag and `revoked_at`; a new approval supersedes the previous unrevoked row. The screen is Admin-only because both mutations are.
- Enquiries show status, `q`, from/to filters and cursor pagination. Detail adds notes, status, first-replied-at (entered in Europe/London and converted to UTC) and a confirmed hard delete. The CSV button points at the Next.js route handler, which uses the Bearer client and returns the backend CSV as a `text/csv` attachment with `no-store`; the browser never calls FastAPI. Editors are refused by the route as well as the page.
- Users covers invite creation, invite status tabs (`pending`/`accepted`/`expired`/`revoked`), resend, revoke, display-name change, role change, disable/enable, password reset and MFA reset. `409 last_admin` and `email_conflict` render as state messages; staff are never deleted. Name validation stays on FastAPI and its `422` field errors render through the shared action shell.
- Audit renders action, entity, actor, summary and metadata only. The API already filters sensitive `changes` keys and masks summaries; `src/lib/admin/audit-safety.ts` repeats the filter and drops non-scalar values, so an unexpected payload still cannot print an email, token, hash or note body.
- Editors get `AdminForbidden` on a direct Admin-only visit and the list loaders are never called. Media stays open to Editors for upload, metadata edits and deletion of their own unreferenced uploads; Admin can delete any live unreferenced upload.
- Tests at F5 completion: 333 Vitest tests. The F5 additions cover media metadata/upload/visibility/delete guards, approval record/revoke/expiry and evidence dependency, enquiry filters/notes/export/delete, invite/reset/last-Admin, audit redaction, the CSV route headers and refusals, and Editor refusals for every Admin-only page. `src/lib/admin/boundary.test.ts` also checks that the browser upload helper carries no API path, token or secret.

Remaining gaps:

- Supabase Storage must allow the admin origin on the private and public buckets for the signed `PUT`; this needs a staging browser check. No live upload or signed-URL download has run.
- The approval picker lists the current draft and published version only; older versions need an id, and the manual fields are the fallback. Duplicate draft/published ids are not de-duplicated.
- `GET /admin/users/invites` does not return a derived status per invite, so the UI relies on the selected status tab and the API still returns `409` for a stale action.
- Enquiry `q` is a backend contains match on name, email and company. The list therefore omits message contents and notes; detail loads them. Date filters are UTC days, while `first_replied_at` is entered in Europe/London and stored as UTC.
- The CSV response is proxied as one `text/csv` body because the typed service parses text; it is not a chunk-by-chunk stream. The audit count and retention behaviour stay backend-side.

## F6 - End-to-end, CI and deploy hardening

Status: Done in code. Deployment, third-party dashboards and launch sign-off remain human-only.

- [x] Playwright E2E with a small deterministic stub FastAPI server; no real backend or Supabase project.
- [x] Smoke coverage: published landing, legal page, enquiry success and `422` validation, unknown-route `404`, sitemap/robots, admin unauthenticated redirect, login render, `/status` reachable/unreachable and security headers.
- [x] CI: install with the pinned pnpm, lint, typecheck, test, api:check and build.
- [x] Security headers and a conservative CSP, with HSTS in production and no `'unsafe-eval'` in the production policy.
- [ ] **[HUMAN]** Preview and production environments on Vercel London; FastAPI origin per environment.
- [ ] **[HUMAN]** Sentry, Plausible (subject to legal confirmation), uptime checks, backups and a restore test.
- [ ] **[HUMAN]** Launch checklist: no placeholder copy, legal approval, accessibility review, SEO and analytics sign-off.

Implementation notes:

- `e2e/stub-api.mjs` is a dependency-free Node HTTP server standing in for FastAPI. It serves `GET /health`, `GET /api/v1/public/site`, `GET /api/v1/public/landing`, `GET /api/v1/public/legal/{key}` and `POST /api/v1/public/enquiries` with neutral fixtures, plus test-only health toggles. It returns the contract error envelope for `404`, `422`, `503` and unknown routes.
- `playwright.config.ts` starts the stub on `127.0.0.1:4010` and, in a second `webServer`, builds and starts the app on `127.0.0.1:3100` with `API_ORIGIN` overridden and explicit fake Supabase/BFF/Turnstile values. The spec replaces `window.turnstile` with a local callback, so the enquiry flow never contacts Cloudflare, FastAPI or Supabase. Run it with `pnpm test:e2e:install` once, then `pnpm test:e2e`.
- `src/lib/security-headers.ts` builds the CSP and the header set used by `next.config.ts`. `script-src` and `style-src` allow `'unsafe-inline'` because the App Router hydrates from inline bootstrap scripts and inline style attributes; replacing that with a nonce needs request-time proxy plumbing and is documented as the exception. `'unsafe-eval'` is development-only. Turnstile is the only third-party script/frame; `img-src` and `connect-src` add the exact origin from `SUPABASE_URL` for public media and signed Storage transfers. Rebuild after changing `SUPABASE_URL`.
- The CI workflow is `.github/workflows/frontend-ci.yml`. It triggers on `Frontend/**`, `Backend/docs/openapi.yaml` and the workflow file, uses pnpm `12.23.0` and Node 24, and keeps each gate as its own step. It contains no real secret and does not deploy. Playwright is not a CI gate because it needs a browser download and a production build; it stays a documented local pre-deploy command.
- Local run: from `Backend/`, `uv sync`, `uv run alembic upgrade head`, `uv run uvicorn app.main:app --reload`; from `Frontend/`, `pnpm install`, `cp .env.example .env.local`, `pnpm dev`. The app is at `http://localhost:3000` and `API_ORIGIN` defaults to `http://127.0.0.1:8000`.
- Exact Supabase Auth settings per environment: Site URL `https://<environment-origin>`; exact redirect URLs `https://<environment-origin>/auth/confirm`, `https://<environment-origin>/admin/reset-password` and `https://<environment-origin>/admin/accept-invite`. No wildcard. TOTP enabled; password minimum 12. Local values use `http://localhost:3000`.
- Deployment prerequisites: set `API_ORIGIN`, `NEXT_PUBLIC_APP_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `BFF_SHARED_SECRET` and `NEXT_PUBLIC_TURNSTILE_SITE_KEY` per environment. `BFF_SHARED_SECRET` must match the backend. Never add `SUPABASE_SECRET_KEY`, a database URL, `TURNSTILE_SECRET_KEY` or `RESEND_API_KEY` to the frontend. Create the Storage buckets and add the frontend origin to their `PUT` CORS rule. The production Turnstile widget needs the deployed hostname.
- Remaining manual checks: real sign-in, TOTP, invite, reset and token refresh; a media upload and signed download against Storage; enquiry `429`, Turnstile failure, privacy-notice-changed and fallback-email states; the six-breakpoint and keyboard/screen-reader pass; legal and copy sign-off; a staging run of the smoke list; Sentry/Plausible/uptime wiring; a backup and restore test.

Acceptance: a staging deploy passes the smoke suite and the PRD launch checklist. Production data is never copied down.
