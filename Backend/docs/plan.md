# Phase 1 backend build plan

Status: 28 November 2026; follow-up record updated 20 December 2026. Backend-only build; `Frontend/` and `Admin/` are placeholders for the frontend team.

This is the local ticket list for the Phase 1 FastAPI backend. It turns the build sequence in `docs/design.md` §9 into checkable slices. The PRD remains authoritative for product scope; `docs/schema.md` for the data model, lifecycle, approvals, retention and RLS; `docs/api.md` and `docs/openapi.yaml` for the HTTP contract; `docs/deployment.md` for environments and operations.

## How to use this plan

- Work one ticket at a time, in the order shown unless a dependency says otherwise.
- A ticket is ticked only when its acceptance checks pass and the proof is recorded (test count, command, commit).
- Contract changes update `docs/api.md` and `docs/openapi.yaml` in the same commit.
- Schema changes need an Alembic revision, the schema doc or an ADR, and a clean `uv run alembic check`.
- Every backend slice ends with `uv run pytest -q`, `uv run alembic check` and the OpenAPI contract test.
- Work on the current branch; do not push, merge, rebase or force-push without the owner's word.
- No secrets, raw personal data or enquiry contents in the repository, logs or audit rows.

Legend: `[x]` done and proven; `[ ]` not done. A ticket marked **in progress** has a child session working on it but is not yet proven.

## Current position

- **Done:** schema and guards, API contract, application design, development Supabase project and migration, environment and keys, first Admin, liveness and readiness, error envelope and request IDs, structured logging, CI, BFF handoff, auth foundation (`P1.1`–`P1.4`), admin staff lifecycle (`P1.5`–`P1.7`), public content read API (`P2`), enquiry path (`P3`), admin content core (`P4`), media (`P5.3`, `P5.3b`), projects, proof and approvals (`P5.1`, `P5.2`, `P5.4`, `P5.4b`), placeholder products (`P5.5`), audit read, retention and observability (`P6.1`–`P6.3`), security review and hardening (`P7.1`, `P7.1a`), and follow-ups B2, B1, B4, P1/P3/P4 and P5.
- **Decisions:** rate limiting is Cloudflare edge plus one API worker; the database gets a dedicated `BYPASSRLS` role; storage move consistency and the `media_in_use` race are fixed.
- **In progress:** none; the backend code and security work are complete.
- **Next:** the remaining launch items. `P6.4`/`P6.5` are blocked on production; `P7.2`–`P7.4` need human content, legal, frontend and production work.
- **Backend follow-ups:** the 10 December 2026 feedback assessment and implemented record is in [feedback/backend-followups.md](feedback/backend-followups.md).
- **Resolved:** D-3 (PRD p.26) is closed as placeholder-only — the capability stays because SV-2 is a Must, but nothing is published without management approval and approved content.
- **Open decisions:** brand and content inputs; production Supabase project in London; BFF implementation and frontend handoff.

---

## P0 — Foundations

- [x] **P0.1 Repository and project rules** — clone, `AGENTS.md`, `GLOSSARY.md`, ADRs and backend commands. Proof: commits `a7f9a71` and `9b3a230`.
- [x] **P0.2 Schema contract and database guards** — 27 tables, RLS 27/27, pointer foreign keys, immutable versions, approval gates, append-only audit, schema/contract tests, clean downgrade/upgrade and `alembic check`. Current head `334652d7d6c9` (product version author; follow-up admin list indexes, media-reference guard and session-revocation function added in earlier slices).
- [x] **P0.3 API contract** — `docs/api.md` and OpenAPI 3.1 with request, response, error, auth and role rules; `tests/test_openapi_contract.py` (32 tests) and the OpenAPI validator pass.
- [x] **P0.4 Application design and build order** — `docs/design.md`: architecture, BFF boundary, caching, modules, testing bar and sequence. Open decisions listed in §10.
- [x] **P0.5 Development Supabase project** — fresh project, migrations through `b4e7c2a9d1f5` applied, RLS enabled. The local-only `f849fbbed994` index revision and `334652d7d6c9` product-author revision have not been applied there; apply them before exercising index or author checks there. The additive media-reference migration was applied during P7.1d; no application data was read or written. Singapore is accepted for the development/test project; staging and production remain London `eu-west-2`.
- [x] **P0.6 Environment and secrets** — `.env` uses `postgresql+asyncpg://` on the session pooler, `SUPABASE_SECRET_KEY` (Admin API, `apikey` only), `SUPABASE_PUBLISHABLE_KEY` (BFF only), `SUPABASE_JWKS_URL`, issuer, audience and `BFF_SHARED_SECRET`; `.env` is gitignored and mode `600`; legacy `service_role` naming removed from current code and docs.
- [x] **P0.7 First Admin** — first-Admin address held outside this repository (`admin@example.com` as a placeholder), display name `test`, confirmed in Supabase Auth, role `Admin` in `public.users`, IDs match, one user only.
- [x] **P0.8 Liveness** — `GET /health`.
- [x] **P0.9 Error envelope and request IDs** — contract error shape, `X-Request-ID` on every response and `Cache-Control: no-store` on auth/admin routes; tests in `cd89bcb`.
- [x] **P0.10 Structured logging baseline** — one completion line per request with request id, method, safe path, status and duration; invite tokens redacted; no bodies, query strings, headers, PII or secrets. Tests in `tests/test_request_logging.py`. Proof: `ee10265`.
  - JSON log shipping is deferred to P6.3; fields are present in `LogRecord.extra` and the plain-text line.
- [x] **P0.11 Readiness** — `GET /health/ready` runs a timed `SELECT 1`, returns `{"status":"ready"}` or `503 dependency_unavailable`. Proof: `ee10265`.
- [x] **P0.12 CI** — GitHub Actions runs Ruff, mypy, pytest against PostgreSQL 16 with the local auth stub, Alembic upgrade/drift check, OpenAPI validation and a gitleaks history scan; no production secrets. Mypy shadow fixed by renaming `app/db/types.py` to `app/db/ids.py`; 38 source files clean. Proof: `ee10265`.
  - Known gap: the workflow's GitHub run has not been independently verified from this local session; the steps were verified locally. Applied migrations stay excluded from Ruff because they must not be edited.

## P1 — Auth and staff

- [x] **P1.1 Bearer JWT verification and current staff** — ES256/JWKS with issuer, audience `authenticated`, expiry and required claims; load `public.users` by `sub`; reject unknown, disabled or soft-deleted staff; role comes only from the profile; Admin operations require `aal2`. Tests for valid, expired, wrong issuer/audience, bad signature, unknown and disabled users. Proof: `cd89bcb`.
- [x] **P1.2 Session and profile** — `POST /auth/session` and `GET /auth/me`: update `last_sign_in_at`, initialise/refresh `last_seen_at`, `401 session_idle` outside 12 hours, set `mfa_enrolled_at` on the first `aal2`, sync the verified JWT email (409 on another profile), audit `auth.sign_in`. Never take `name` or role from `user_metadata`. Proof: `cd89bcb`.
- [x] **P1.3 BFF audit** — `POST /auth/audit` with `X-BFF-Secret`: accept only the contract events, SHA-256 email hashes for failures, append-only rows, no raw emails, tokens or message contents. Proof: `cd89bcb`.
  - Known gap: the contract's `429` rate limiting for `/auth/audit` is not implemented. The Phase 1 rate-limit store lands with P3.1 or before P7.1.
- [x] **P1.4 Invites** — `GET /auth/invites/{token}` and `POST /auth/invites/accept`: seven-day app-managed invites, expiry and state checks, confirmed Supabase user through the Admin API (`apikey` only), matching profile, invite marked accepted, audit row. No Supabase invite email, no password or hash stored. Proof: `cd89bcb`.
- [x] **P1.5 Admin user lifecycle** — `GET /admin/users`, `GET/PATCH /admin/users/{id}`: list, role change, display-name change, disable/enable, last active Admin guard, ban the Supabase user and delete `auth.sessions` on disable, audit every change. Admin-only and `aal2`. Proof: `0b5990a` (display-name edit added in the B2 follow-up, `6e59ea7`).
  - Known gap: `auth.sessions` is deleted by direct SQL because Supabase's admin sign-out needs a JWT, not a user id. The dev `postgres` role has `DELETE`; production must confirm the API role's permissions and keep least privilege. Covered by P7.1.
- [x] **P1.6 Invite administration** — `GET/POST /admin/users/invites`, resend and revoke: derived status `pending`/`accepted`/`expired`/`revoked`, `q` and cursor pagination, token hash never returned, seven-day expiry enforced. Proof: `0b5990a`.
  - Known gap: concurrent creates can leave two pending invites for one email; add a partial unique guard or advisory lock before P7.1.
- [x] **P1.7 Credential and MFA reset** — `POST /admin/users/{id}/password-reset` and `/mfa/reset` through the Supabase Admin API; audit the action; no secrets in responses or logs. Proof: `0b5990a`.
  - Known gap: MFA reset can partially remove factors on a `503`; retry converges. Admin mutation rate limiting is still contract-only.
- [x] **P1.8 BFF handoff** — `docs/deployment.md` §4.4 documents the BFF environment (`SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `BFF_SHARED_SECRET`, `API_ORIGIN`), HttpOnly cookie ownership, Bearer pass-through, error handling, the three redirect routes, invite/recovery link shapes, and token redaction in logs and proxies. `docs/api.md` cross-references it. Proof: `ee10265`.

## P2 — Public content API

Public reads return published content only. These slices can use seeded published rows until the admin content API lands.

- [x] **P2.1 Public site payload** — `GET /public/site`: layout, contact, legal details, SEO defaults from published site settings. Proof: `8f8f2e1`.
- [x] **P2.2 Landing payload** — `GET /public/landing`: the ten fixed sections in order; hide empty proof figures and testimonials; project cards only when approved and unexpired. Proof: `8f8f2e1`.
- [x] **P2.3 Legal pages** — `GET /public/legal/{key}` for the four fixed keys; published version only, active approval required where the contract says so. Proof: `8f8f2e1`.
- [x] **P2.4 Cache and revalidation (read side)** — `Cache-Control: public, s-maxage=60, stale-while-revalidate=300`, strong ETag, `If-None-Match`/`304`, and `no-store` errors; admin responses stay `no-store`. Proof: `8f8f2e1`.
  - The private Next.js revalidation call on publish belongs to P4.7; the 60-second TTL is the fallback until then.
- [x] **P2.5 Published-only proof** — tests that drafts, soft-deleted rows, expired approvals, private evidence and audit/user rows never appear in a public response. Proof: `8f8f2e1`.
  - Known gap: invalid stored JSON is omitted and logged rather than failing the page; admin publish validation in P4.7 must prevent it.

## P3 — Enquiries

- [x] **P3.1 Enquiry submission** — `POST /public/enquiries`: validation, consent notice version, honeypot, Turnstile server verification and rate limiting; `503` with the direct-email fallback when a dependency is unavailable. Proof: `e7c3b91`.
  - Known gap: the limiter is in-process, per FastAPI worker, and cleared on restart. Phase 1 uses Cloudflare edge limiting plus exactly one API worker (D-RATE-LIMIT, closed); a durable store or a second worker requires a contract change.
- [x] **P3.2 Persist before email** — commit the enquiry and its outbox rows in one transaction; never send before the commit; no enquiry contents or raw email in logs. Proof: `e7c3b91`.
- [x] **P3.3 Email worker** — Resend adapter, `FOR UPDATE SKIP LOCKED`, exponential backoff, recorded attempts and failure state. Proof: `e7c3b91`.
  - Sentry capture is deferred to P7; the permanent-failure path emits a safe structured log with the outbox id, kind and exception type only.
- [x] **P3.4 Visitor and internal messages** — visitor confirmation and internal alert; the internal alert omits the full message; no marketing opt-in. Proof: `e7c3b91`.
- [x] **P3.5 Admin enquiry list and detail** — `GET /admin/enquiries`, `GET/PATCH /admin/enquiries/{id}`, notes: filters, status, first reply, Admin-only. Proof: `e7c3b91`.
- [x] **P3.6 Export, hard delete and retention** — CSV export, hard delete with cascade to notes/outbox, 24-month deletion job. Proof: `e7c3b91`.
  - Audit 12-month retention and outbox link purging remain P6.2.

## P4 — Admin content core

- [x] **P4.1 Collection framework** — identity + immutable version rows + draft/published pointers; collection registry/adapter seam; list, read, create, new draft version; optimistic version checks return `409` on a stale save. Proof: `a330619`.
- [x] **P4.2 Page sections** — validated JSONB per section, fixed landing keys, draft/review/publish. Proof: `a330619`.
- [x] **P4.3 Services and categories** — one category per service on the version, optional project category, collection ordering, category dependency guards. Proof: `fd9165c`.
  - The project half is database-guarded and queried by the category adapter; project admin endpoints land in P5.1.
- [x] **P4.4 FAQs** — ordered and publishable; published-only public reads. Proof: `fd9165c`.
- [x] **P4.5 Site settings** — versioned singleton with draft and publish. Proof: `fd9165c`.
- [x] **P4.6 Legal pages and approval** — four fixed keys; approver must not be the author; active approval required to publish. Proof: `fd9165c`.
  - Known gap: approval state is not exposed in the content summary/version payload. Legal approval has no expiry or revocation columns in Phase 1; a new draft or unapproved rollback needs fresh approval.
- [x] **P4.7 Versions, publish, unpublish, rollback and order** — state guards, audit rows, stale-version conflicts and the collection-level publish order. Publish validates the stored payload before switching the pointer and calls the private Next.js revalidation hook after commit. Proof: `a330619`.
  - The generic workflow is proven on page sections and the mutable collections. Order requests may omit items; unlisted items share a position and public order falls back to id. The contract does not define a completeness rule.
- [x] **P4.8 Preview** — authenticated draft render for `/admin/preview/{collection}/{id}`, `noindex` and `no-store`. Proof: `a330619`.
- [x] **P4.9 Roles and audit** — Editor cannot publish, unpublish, roll back, reorder, change roles, or delete another owner's content, currently published or in-review content, another or null-uploader media, or media still referenced; Editor may delete their own draft that is not currently published and own unreferenced media upload. Admin-only operations require `aal2`; every mutation writes an audit row without PII. Proof: `a330619`; follow-ups `7e247c4` (B1), `78915e1` (B4).

## P5 — Projects, proof, approvals and media

- [x] **P5.1 Projects** — versioned, optional category, approval gate, published-only reads, soft delete. Proof: `9909763`.
- [x] **P5.2 Proof items** — one `proof_items` table with `kind`, typed common columns and validated JSONB; version-scoped approval; expired approval hides the item; evidence stays private. Proof: `9909763`.
  - Approval record/revoke does not call the Next.js revalidation hook; a cached landing page can lag up to the 60-second TTL.
- [x] **P5.3 Media** — presigned upload, metadata, alt text, visibility, signed URLs; public site images and private proof evidence in separate buckets; type and size checks. Proof: `13aa083`, `fd4520c`.
  - Launch checks: verify the `apikey`-only signed-upload call against staging; set bucket `file_size_limit` and `allowed_mime_types` (10 MB images, 20 MB PDF); confirm the move endpoint and retry behaviour. A storage move can succeed before a failed DB commit, leaving object and row in different buckets.
- [x] **P5.3b Media list, detail and delete** — implemented `GET /admin/media`, `GET /admin/media/{id}` and `DELETE /admin/media/{id}`, with the `media_in_use` guard and soft delete. Proof: `26b94a1`.
  - Known gap: the non-approval `media_in_use` checks are service-level; a concurrent version creation can reference media between the check and commit. Approval evidence keeps its database trigger.
- [x] **P5.4 Category dependency enforcement** — cannot unpublish a category referenced by a published service/project; cannot delete one referenced by any version. Service-layer tests plus database guards. Proof: `9909763`.
- [x] **P5.4b Project category publish gate** — a project with an optional category cannot be published while that category is unpublished, matching the service rule. Proof: `26b94a1`.
- [x] **P5.5 Products (placeholder-only)** — PRD SV-2 (p.7) requires products to be shown only when management approves them for UK sale or demo, with product entries switchable off in admin; the admin panel must create, edit, reorder, publish and unpublish them (p.10). The minimal entity and admin API exist with the UK approval gate and unpublished default. Proof: `26b94a1`.
  - No public product route or payload exists. Product approval has no expiry or revocation in Phase 1; a later draft needs fresh approval. Actual product publication still needs management approval under PRD SV-2, and the launch checklist forbids placeholder text and unapproved claims (p.24).

## P6 — Audit and operations

- [x] **P6.1 Audit read** — `GET /admin/audit`: Admin-only, 12-month window, filters and cursor pagination, defensive key/value redaction, no PII, no message contents or tokens. Proof: `c26aea7`, `4ad41f7`.
- [x] **P6.2 Retention worker** — enquiry hard delete at 24 months, audit rows at 12 months under the transaction-local retention flag, and delivered staff invite/recovery outbox rows purged after 24 hours; fixed-clock tests. Proof: `c26aea7`, `4ad41f7`.
  - Delivered invite/recovery outbox history is removed after 24 hours; delivery history is not retained beyond that.
- [x] **P6.3 Observability** — Sentry with no default PII, event scrubbing, request-id tags, permanent outbox failures; no DSN is a no-op. Proof: `c26aea7`.
  - Production Sentry project, DSN, issue alert rule, uptime monitor and alert owner remain human setup actions. Optional JSON log shipping is still not configured.
- [x] **P6.3b Admin dashboard** — `GET /api/v1/admin/dashboard?window_days=30`: staff/`aal2` aggregate with content (seven reviewed collections, exclusive pipeline buckets, seven zero-filled `by_collection` rows, newest 50 non-published `review_queue`), approvals (Europe/London civil date, active/next_expiry/expiring 0–14 days uncapped with `Project approval`/`Proof approval` and `expiring_window_days`), and media for every staff member; Admin-only enquiries totals (no PII), staff counts and uncapped pending invites, activity counts over the `window_days` window, and latest five audit rows within 12 months (summary and actor only). Editor receives the four Admin-only blocks as JSON `null` with no Admin-only query; no query parameter or header changes role. Schema, docs and OpenAPI updated with no migration. Tests in `tests/test_admin_dashboard_*.py`. Proof: `55045e1`, `a53fbf7`, `30979ce`.
- [ ] **P6.4 Backups and restore** — documented in `docs/deployment.md` §8, including the owner and procedure. No Supabase restore has been tested; blocked on the London production project.
- [ ] **P6.5 Deployment** — runbook complete in `docs/deployment.md` §10, including London staging/production, secrets, workers, smoke checks and rollback. No London deployment exists; blocked on infrastructure.

## P7 — Launch readiness

- [x] **P7.1 Security review** — `docs/security-review.md`: 27/27 local RLS, anon denial, role/`aal2`, last-Admin, secret and dependency scans, auth/error paths. No Critical code finding; launch blockers and accepted risks are recorded. Proof: `3149ca4`.
- [x] **P7.1a Low-severity hardening** — write-time audit redaction (preserving the structured `email_hash`), malformed invite-token log redaction, failed staff outbox link purge, Turnstile non-object JSON, and control characters in display names. Proof: `d3b3f7a`, `fe0ce3c`.
  - Residual: proxy/uvicorn log redaction is still an operator setting; failed staff links can remain up to seven days plus one retention interval; the audit filter is pattern-based, not full DLP.
- [x] **P7.1b Rate limiting** — Cloudflare edge limiting plus one API worker; the contract now advertises `429` only from the enquiry route, D-RATE-LIMIT is closed and the single-worker constraint is documented. Proof: `26fdd4a`.
- [x] **P7.1c Database role** — dedicated `leafclutch_api` `BYPASSRLS` role, grants and `MIGRATION_DATABASE_URL` split prepared and locally verified. Proof: `26fdd4a`.
  - Hosted Supabase `postgres` cannot grant `auth` schema usage; the role script fails closed. P7.1c2 must provide the security-definer session revocation path before the role is deployable.
- [x] **P7.1c2 Hosted session revocation** — `public.revoke_user_sessions(uuid)` is `SECURITY DEFINER` with a pinned `search_path`; execute is granted only to `leafclutch_api`; the disable flow calls it; staging/production role creation still needs verification. Proof: `11b2129`, head `b4e7c2a9d1f5`.
- [x] **P7.1d Storage consistency** — storage move/commit convergence with copy/delete compensation and the `scripts/reconcile_media_storage.py` repair tool; `guard_media_reference` migration `5f1c8a2d7b64` closes the non-approval reference race. Proof: `eef2340`.
  - Residual: a public-to-private crash between the public delete and commit shows a broken image but no leak; private-to-public can leave an orphan public copy until reconciliation; client checksum/pixel dimensions remain assertions; real Supabase HEAD/copy shapes need staging verification.
- [ ] **P7.2 Content and legal sign-off** — approved landing copy, services, projects, proof permissions, FAQs and the four legal pages; human legal sign-off recorded.
- [ ] **P7.3 BFF end-to-end** — sign-in, TOTP, invite acceptance, `POST /auth/session`, `GET /auth/me`, one Admin-only mutation and the public enquiry flow against the real BFF.
- [ ] **P7.4 Production launch** — London project, DNS/TLS, environment secrets, smoke checks, monitoring, backups and the PRD launch checklist.

---

## Dependency spine

1. P1 before P4 and P5: admin content needs verified staff and role/`aal2` checks.
2. P4 before real P2 content: P2 can start against seeded published rows, but real content needs the admin path.
3. P3 after P1: the public enquiry path is anonymous; the admin enquiry read needs P1.
4. P6 after the core slices; P7 last.
5. D-3 is closed as placeholder-only; P5.5 proceeds with an unpublished placeholder. Content and legal inputs before P7.2.

## Done log

| Date | Ticket | Proof |
|---|---|---|
| 28 Nov 2026 | P0.1–P0.8 | Schema and contract commits, 52 tests, `alembic check` clean, first Admin verified |
| 28 Nov 2026 | P0.6 key migration | Commit `ce47677`, 52 tests, Admin API `apikey`-only probe accepted |
| 28 Nov 2026 | P0.9 | Error envelope, `X-Request-ID`, no-store; tests in `cd89bcb` |
| 28 Nov 2026 | P1.1–P1.4 | Commit `cd89bcb`, 119 tests, 27 auth contract tests, Alembic clean, OpenAPI OK, Ruff clean |
| 28 Nov 2026 | P1.5–P1.7 | Commit `0b5990a`, 174 tests, 24 contract tests, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P0.10–P0.12, P1.8 | Commit `ee10265`, 180 tests, mypy 38 files clean, Ruff clean, gitleaks no leaks, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P2.1–P2.5 | Commit `8f8f2e1`, 200 tests, 42 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P3.1–P3.6 | Commit `e7c3b91`, 238 tests, 53 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P4.1, P4.2, P4.7–P4.9 | Commit `a330619`, 265 tests, 57 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P4.3–P4.6 | Commit `fd9165c`, 283 tests, 57 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P5.3 | Commits `13aa083`, `fd4520c`, 323 tests, 61 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P5.1, P5.2, P5.4 | Commit `9909763`, 337 tests, 63 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P5.3b, P5.4b, P5.5 | Commit `26b94a1`, 353 tests, 63 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P6.1–P6.3 | Commits `c26aea7`, `4ad41f7`, 372 tests, 68 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P7.1 | Commit `3149ca4`, 372 tests, security review with 27/27 local RLS, `uv audit` clean, gitleaks clean |
| 28 Nov 2026 | P7.1a | Commits `d3b3f7a`, `fe0ce3c`, 384 tests, 69 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P7.1d | Commit `eef2340`, 422 tests, migration `5f1c8a2d7b64`, 69 mypy files clean, Ruff clean, Alembic clean, OpenAPI OK |
| 28 Nov 2026 | P7.1b, P7.1c | Commit `26fdd4a`, 422 tests, contract 429 scope corrected, runtime-role script locally verified |
| 28 Nov 2026 | P7.1c2 | Commit `11b2129`, 428 tests, head `b4e7c2a9d1f5`, hosted session revocation verified locally |
| 20 Dec 2026 | Follow-ups B2, B1, B4, P1/P3/P4, P5; review fixes | Commits `6e59ea7`, `7e247c4`, `78915e1`, `014b18f` (revision `f849fbbed994`), `3bda722`; review fixes `39d8a9e`; 532 backend tests, 398 frontend tests across 69 files; final docs consistency refresh |
| 29 Dec 2026 | Local seed, B1 policy, R1/R2 approval state, limitation fixes, product author migration | Commits `8c872ea`, `53d4a76`, `93428d1`, `00ad399`, `bf6ee22`, `873842f`, `c1517c1`; revision `334652d7d6c9`; 559 backend tests; backend-only sync `55b2347`; details in `docs/handover-2026-12-29.md` |
