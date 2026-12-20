# Frontend rules

Repo-wide rules are in `../AGENTS.md` and `../Backend/AGENTS.md`; read them first. This file adds frontend specifics only.

This Next.js app is a local test harness the owner built to verify the backend and the full user and admin flows. It is not the production frontend and is not part of the handover; the handover is the `Backend/docs/` set. Keep it runnable and tested, but do not treat it as the deliverable.

## Stack and commands

One Next.js App Router app in this folder, with `/admin` in the same app (D-APP-STRUCTURE). TypeScript strict, Tailwind, ESLint, Vitest and pnpm pinned with `packageManager`.

Run from `Frontend/`:

- `pnpm install`
- `cp .env.example .env.local`
- `pnpm dev`
- `pnpm lint`
- `pnpm typecheck`
- `pnpm test`
- `pnpm build`
- `pnpm api:generate`
- `pnpm api:check`

## Server-only boundary

- Browser code never calls FastAPI. Public and admin data goes through server components, server actions or route handlers, using `API_ORIGIN`.
- The BFF owns Supabase sign-in, TOTP, reset, invite acceptance and its own HttpOnly session cookies. Never ship a Supabase client, a Supabase key, `SUPABASE_SECRET_KEY`, `BFF_SHARED_SECRET`, a database URL or an access token to the browser.
- `src/lib/api/server.ts` and `src/lib/api/bff-audit.ts` import `server-only`. Keep it that way; do not move token or secret access into shared or client modules.
- `createServerClient` requires an injected Bearer token. Never read a token from a module-level variable or `localStorage`.
- `createBffClient` uses `X-BFF-Secret`, not a Bearer token. Its only use is `POST /auth/audit`.
- `src/lib/site/content.ts`, `config.ts`, `seo.ts` and `enquiry-submit.ts` import `server-only`. `src/lib/site/legal.ts`, `links.ts`, `format.ts` and `enquiry-state.ts` are shared with client components and must stay free of server imports.
- `src/lib/auth/` is server-only except `types.ts`, `form-state.ts` and `supabase-cookie-constants.ts`. Do not import `supabase.ts`, `deps.ts`, `api.ts`, `sign-in.ts`, `mfa.ts`, `invite.ts`, `password-reset.ts`, `guard.ts`, `session.ts`, `admin-session.ts` or `supabase-cookies.ts` from a client component. `boundary.test.ts` enforces this.
- `src/proxy.ts` refreshes the Supabase session on `/admin/:path*` because a server component cannot write cookies while rendering. Keep its cookie flags in step with `supabase-cookie-constants.ts`.

## Auth routes and cookie model

- `/admin/login`, `/admin/mfa`, `/admin/accept-invite`, `/admin/reset-password` live under `src/app/admin/(auth)/`. `/admin` and future children live under `src/app/admin/(protected)/`, whose layout calls `GET /auth/me` and requires `aal2`.
- `/auth/confirm` exchanges Supabase `code`/`token_hash`; `/auth/session-expired` clears cookies after a backend `401` because a server component cannot write cookies while rendering.
- Two host-only cookie sets: `lc-sb-auth…` carries the Supabase session (access and refresh tokens) in HttpOnly form, and `lc_admin_session`/`__Host-lc_admin_session` is an HMAC-signed opaque admin record with no Supabase token. Both are `HttpOnly; SameSite=Lax; Path=/`, `Secure` in production, and have no `Domain`. `docs/auth.md` records the wording difference from `Backend/docs/deployment.md` §4.4.2.
- The admin cookie is issued only after Supabase reports `aal2` and `POST /auth/session` returns `session.aal === "aal2"`. Never set it for `aal1`.
- The admin-cookie signing key is derived from `BFF_SHARED_SECRET`; do not add a second secret just for cookies.
- Every BFF form action calls `assertSameOrigin` before reading form data. Do not remove it because cookies are `SameSite=Lax`.
- Failed sign-ins: 5 per 15 minutes per email hash + IP, then a 15-minute lock. The counter is in memory and per Next.js instance; document it as such.
- Failed sign-in, sign-out and password reset call `POST /auth/audit` with `X-BFF-Secret` and a SHA-256 email hash. Never put a raw email, password, TOTP code or token in an audit body, log or URL.

## Admin content UI

- `src/app/admin/(protected)/` holds the shell, `/admin/content`, the dynamic collection list/editor, `/admin/preview/[collection]/[id]` and the Media, Approvals, Enquiries, Users and Audit screens.
- `src/lib/admin/access.ts` is server-only and injects the Supabase access token into `createServerClient`. Never import it, the typed services or `src/lib/api/server.ts` from a client component. `src/lib/admin/boundary.test.ts` enforces the split.
- `src/lib/admin/collections.ts`, `query.ts`, `payload.ts`, `issue.ts` and `action-state.ts` are shared with the client and must stay free of tokens, server clients, auth runtime imports and direct `fetch`.
- Server actions call `beginContentAction` before reading `FormData`: same-origin first, then the cached admin profile and Bearer client. `finishAction` handles `401`/`mfa_required` redirects and revalidation. Keep both paths.
- The editor is intentionally a JSON payload editor with local syntax/required-field checks; FastAPI remains authoritative and `422` field errors must be shown. Save draft sends both `If-Match` and `expected_version_id` when a draft exists. A seeded fixed/singleton item with no version has no draft to match: the editor offers a starter payload from `src/lib/admin/starter-payload.ts` as "Create first draft", sends no `If-Match` and `expected_version_id: null`, and the first save creates version 1. A `409 version_conflict` must offer the current draft/reload state.
- Role rules in the UI mirror the backend: Editor can draft and submit, delete their own unreviewed draft, and delete their own unreferenced media upload; Admin can publish, unpublish, rollback, delete any unpublished non-fixed item, delete any live unreferenced media, order, approve legal and approve products. Hiding a control is never the security boundary.
- Fixed collections (`page-sections`, `legal-pages`, `site-settings`) expose no create, delete or reorder control and must show the refusal reason. A legal or product approval must call the contract endpoint and be Admin-only; projects/proof items must show the client-approval gate without fabricating an approval.
- The preview route reads `GET /admin/preview/{collection}/{id}`, stays dynamic, and keeps the `next.config.ts` `Cache-Control: no-store` and `X-Robots-Tag: noindex, nofollow` headers.

## API contract and generated client

- `../Backend/docs/openapi.yaml` is the source of truth. `src/lib/api/schema.d.ts` is generated by `openapi-typescript`; never edit it by hand.
- Run `pnpm api:generate` after a contract change, commit the generated file, and run `pnpm api:check` before reporting.
- One typed function per path + method lives under `src/lib/api/services/`, grouped by domain. Every function returns `ApiResult<T>`; it must not throw for HTTP or network failures.
- `src/lib/api/services/index.ts` holds `serviceCoverage`. `coverage.test.ts` parses the OpenAPI spec and fails when an operation is missing or the map drifts.
- Add a service function and its coverage entry together. Do not bypass the typed client with ad-hoc `fetch` calls to FastAPI.

## Public site

- `src/app/(site)/` holds `/`, the four legal routes, `not-found`, `error`, `sitemap.xml` and `robots.txt`. Do not re-add `src/app/page.tsx`; the route group layout owns the public shell.
- `src/lib/site/content.ts` reads `GET /public/site`, `/public/landing` and `/public/legal/{key}` through `createPublicClient` with no-store. A `404` is an unpublished state; HTTP, network and configuration failures are an unavailable state. Never turn either into a render crash.
- `src/components/site/` contains structural renderers. `LandingView` keeps the fixed section order, omits empty service/project/proof/testimonial/FAQ groups, and renders only fields present in the published payload. Do not render drafts, admin endpoints or unpublished media.
- Legal Markdown uses `react-markdown` with `rehype-sanitize` and `skipHtml`. Never add raw HTML injection to the public site; the only allowed exception would need a written decision and an updated boundary test.
- `src/lib/site/enquiry-state.ts` is shared with the client. `src/app/(site)/enquiry-actions.ts` checks same origin and calls `submitEnquiry`, which validates and uses the typed `createEnquiry` service. The browser never calls FastAPI.
- The enquiry form handles `201`, `422`, `429` with `Retry-After`, `409 privacy_unavailable`, `409 privacy_notice_changed`, `400 turnstile_failed`, `503` with `details.fallback_email`, and network failure. The consent version comes from `site.privacy_notice`; when absent the form is replaced by an unavailable state. There is no marketing opt-in.
- Metadata and canonicals use `NEXT_PUBLIC_APP_URL`. The sitemap and robots list fixed public routes only; do not expose admin, auth or status. Do not invent SEO copy or social images.
- The Turnstile site key is `NEXT_PUBLIC_TURNSTILE_SITE_KEY` and is browser-safe. When it is unset, say so; do not pretend the form can send.

## Tests

- Vitest runs against mocked `fetch`; tests never call the real backend or Supabase.
- Component view tests use `// @vitest-environment jsdom` and the helpers in `src/test/react.tsx`; `src/test/site.ts` holds neutral fixtures. Mock `next/link` and client-only widgets at the test boundary.
- Cover error normalisation, auth header injection, public no-token reads, BFF secret handling and endpoint coverage.
- Auth tests use a fake Supabase client and mocked backend `fetch`: cookie flags, aal1/aal2 routing, throttle, audit email hash, invite error states, reset callback, CSRF rejection, idle-session handling and the no-token-in-client boundary.
- Public site tests cover published, empty, 404 and unavailable states, legal Markdown sanitisation, enquiry validation and the 422/429/503/409/network states, and the no-token/no-secret boundary. A new service or error path needs a test. Keep the suite fast and deterministic.

## UI standards

- No invented brand assets, prices, client names, logos, figures, testimonials, certifications or marketing claims. Brand tokens and copy are external decisions (D-BRAND, D-HEADER).
- Public pages are server-rendered and read published content only. Admin UI hides nothing as a security measure: FastAPI checks the role and `aal2` on every request.
- Meet the accessibility, responsive and UK GDPR rules in the design document and PRD. Legal wording needs human sign-off.
- Public components use semantic landmarks, labelled fields, announced errors, `focus-visible` styles, 44px minimum targets and reduced-motion handling. Do not introduce sideways scroll between 320px and 1440px.
- Phase 1 scope is the public landing page, four legal pages, the enquiry form and the admin panel. Do not start Phase 2 routes early.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
