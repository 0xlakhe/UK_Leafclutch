# Frontend delivery plan

Status: F0, F1, F2 and F3 complete on `prabesh-00`; F2 manual Supabase verification and the F3 visual/content review are outstanding. This plan covers the Next.js app in `Frontend/`; it does not change the backend plan or contract.

## Current baseline

- Backend contract: `Backend/docs/openapi.yaml`, 52 operations.
- Generated types: `src/lib/api/schema.d.ts` (openapi-typescript 7.13).
- Service layer: 11 domain modules, one typed function per operation, all returning `ApiResult<T>`.
- Tests: Vitest with React Testing Library and jsdom for component views; mocked `fetch`, no backend or Supabase calls.
- Status page: `/status`, dynamic, no build-time FastAPI request.
- Public site: `(site)` route group, landing, four legal pages, sanitised Markdown, enquiry form, metadata, sitemap and robots.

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
- [x] Services for health, auth, public content, public enquiries, admin content, approvals, media, admin enquiries, users, audit and preview.
- [x] Contract coverage test parses the YAML and checks all 52 path + method pairs.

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

Status: Not started.

- [ ] `/admin` shell behind the BFF session and `aal2`; Editor/Admin differences come from the server profile.
- [ ] Content list filters, status, pagination and reorder.
- [ ] Content editor with draft/published tabs, save, submit, publish, unpublish, rollback, version history and delete.
- [ ] Optimistic concurrency with `If-Match` / `expected_version_id`; surface `409 version_conflict`.
- [ ] Preview route using `GET /admin/preview/{collection}/{id}`.
- [ ] Legal-page and product approval actions with the correct role gate.

Acceptance: every admin content operation in the service layer is exercised through the UI, and server-side 401/403/409 responses produce recoverable states.

## F5 - Media, approvals, enquiries, users and audit

Status: Not started.

- [ ] Media library with direct upload, metadata completion, alt text, visibility, signed URLs and delete guards.
- [ ] Approval record, revoke, expiry and private evidence.
- [ ] Enquiry list, detail, status, notes, first reply, CSV export and hard delete.
- [ ] Users and invites: invite, resend, revoke, role change, disable, password reset and MFA reset.
- [ ] Audit log with filters; never render filtered sensitive values.
- [ ] Permission checks are server-side; hidden controls are not a security boundary.

Acceptance: Admin-only screens work for an `aal2` Admin, return clear `mfa_required`/`forbidden` states for other callers, and never expose enquiry contents, notes, raw emails or tokens in logs.

## F6 - End-to-end and deploy

Status: Not started.

- [ ] Playwright E2E against a running backend and a mocked or local Supabase project.
- [ ] CI: install with the pinned pnpm, lint, typecheck, test, api:check and build.
- [ ] Preview and production environments on Vercel London; FastAPI origin per environment.
- [ ] Security headers, cookie settings, CSP, rate-limit and Turnstile configuration.
- [ ] Sentry, Plausible (subject to legal confirmation), uptime checks, backups and restore test.
- [ ] Launch checklist: no placeholder copy, legal approval, accessibility review, SEO and analytics sign-off.

Acceptance: a staging deploy passes the smoke suite and the PRD launch checklist. Production data is never copied down.
