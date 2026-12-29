# Phase 1 security review

Status: read-only security and launch-readiness review completed 28 November 2026 against commit `8321e73` on branch `prabesh-00`, then updated for P7.1b, P7.1c and P7.1c2. P7.1a fixed L-1 to L-5, P7.1b closed M-1 by amending the contract to the enforced limits, P7.1c closed M-2 in design and with a reviewed, locally verified runtime-role script, P7.1c2 resolved the hosted Supabase `auth`-schema blocker with a `SECURITY DEFINER` session-revocation function and a runtime role with no `auth` access, and P7.1d fixed M-3 and M-4 in code with regression tests. H-1 (production configuration) and L-6/L-7 remain open or accepted as recorded; the runtime role and revocation function still need staging/production creation and evidence, and the Cloudflare rules still need production creation. This is a code and database review, not a penetration test. No staging or production environment exists yet, so production RLS, bucket policies, backups and alerting are **unverified** and listed as launch blockers.

Scope: the FastAPI backend (`app/`), Alembic migrations and guards (`migrations/`), the database contract (`docs/schema.md`), deployment and operations (`docs/deployment.md`), the API contract (`docs/api.md`, `docs/openapi.yaml`), the runtime-role script (`scripts/create_runtime_role.sql`), tests and configuration. The Next.js BFF now exists in `Frontend/`; this review covers its documented handoff and ADR 0009, not a full frontend code review. The BFF token transport is recorded as an accepted Phase 1 risk below. Supabase, Cloudflare, Resend, Turnstile and Sentry dashboards were not accessed. Tests never call Supabase. During P7.1d, one additive migration (the media-reference function and six triggers) was applied to the development Supabase database because the repository `.env` points at its pooler; no application data was read or written. The P7.1c2 migration was applied only to the local Docker database; keep every local Alembic command on the Docker database URL.

Method: code reading against the Phase 1 bar in `docs/design.md` §7 and `AGENTS.md`; the full test suite; read-only SQL on the local PostgreSQL 16 database; a local logical dump/restore rehearsal; `gitleaks` over the full history; and `uv audit` over the lockfile. P7.1c created an ephemeral local `leafclutch_api` role, ran the grant and deny smoke queries as that role over a real password login, and dropped it; P7.1c2 repeated that proof for the new grants, exercised the `SECURITY DEFINER` revocation function and denied direct `auth` access. No password is recorded. No production data or secrets were used.

## 1. Summary

| Area | Result |
|---|---|
| RLS on all 27 application tables | **Pass locally**: 27/27 enabled, 0 policies, anon denied. Production verification is a launch blocker because no production project exists. |
| Role and `aal2` gates | **Pass**: every admin route resolves a staff profile from `public.users`, requires `aal2`, and applies Admin/Editor rules; tests cover 401/403/`mfa_required`. |
| Last-Admin protection | **Pass**: service pre-check plus `protect_users` database trigger; tests cover disable, demote and delete. |
| Invite-token handling and log redaction | **Pass**: only the SHA-256 hash is stored; every invite path except the exact `/accept` route is redacted in logs; proxy access-log configuration remains operator setup. |
| Audit redaction and append-only | **Pass**: append-only trigger, write-time sanitisation with the structured failed-sign-in hash preserved, and the admin read hides it. |
| Secret handling | **Pass in the repository**: `.env` gitignored, mode 600, no leaks in the full history. Production secret-manager placement is an open infrastructure step. |
| Database role | **Closed in design, script and local proof (P7.1c/P7.1c2)**: the API uses a dedicated `leafclutch_api` `BYPASSRLS` login role with `public` DML, sequence use and only `EXECUTE` on `public.revoke_user_sessions(uuid)`; no DDL and no `auth` schema or table access. The `SECURITY DEFINER` function owns the `auth.sessions` delete. The hosted Supabase `auth`-grant blocker is resolved; staging/production creation and verification remain. |
| Rate limiting | **Closed in contract (P7.1b)**: FastAPI returns `429` only from the public enquiry limiter; `POST /auth/audit` and admin mutations are no longer described as rate-limited. Cloudflare edge rules plus exactly one API worker are the Phase 1 boundary; the enquiry limiter remains per-process. |
| Storage consistency | **Fixed in P7.1d**: copy/commit/delete compensation and the media-reference guard close the local consistency gaps; bucket policies/CORS are human setup. |
| Dependency vulnerabilities | **Pass**: `uv audit` found no known vulnerabilities in 61 packages. |
| Auth and error paths | **Pass**: ES256/JWKS checks, issuer/audience/expiry/required claims, anonymous rejection, generic error envelope and request ids are covered by tests. |
| Backups and deployment | **Not verified**: no production project, no Supabase backup restore, no London deployment. Documentation is ready; evidence is not. |

No **Critical** finding was identified. The highest-risk items are the unprovisioned production controls; the rate-limit contract drift and the application database role are now closed in design and local proof, including the hosted session-revocation path.

## 2. Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| H-1 | High (launch blocker) | Production security configuration does not exist and cannot be verified: no London project, no bucket policies, no Data API-off proof, no backup policy, no alerting. | Open: human/infrastructure |
| M-1 | Medium (launch blocker for the contract) | `docs/api.md` promised rate limits that the code does not implement: `POST /auth/audit` and admin mutations. | Fixed: P7.1b contract amendment |
| M-2 | Medium | The application database role is planned as Supabase `postgres` (BYPASSRLS/superuser-equivalent), not a dedicated least-privilege role. | Fixed: P7.1c decision + script + local verification; production creation remains |
| M-3 | Medium | Storage move is committed after the object move; a failed commit can leave the object and row in different buckets with no repair path. Completion also trusts client-supplied MIME/size metadata. | Fixed: P7.1d; residual crash window with a repair script |
| M-4 | Medium | The non-approval `media_in_use` checks are service-level; a concurrent version creation can reference media between the check and the soft delete. | Fixed: P7.1d database guard |
| L-1 | Low | Audit redaction runs on read, not on write; a future caller could persist PII for 12 months. | Fixed: P7.1a |
| L-2 | Low | Invite-token redaction misses malformed paths such as a trailing slash or suffix; proxy access logs must also be configured. | Fixed in code: P7.1a; proxy setup remains |
| L-3 | Low | Failed `staff_invite` / `staff_password_reset` outbox rows keep the raw link indefinitely; only delivered rows are purged after 24 hours. | Fixed: P7.1a |
| L-4 | Low | A non-object JSON response from Turnstile raises `AttributeError` and returns `500` instead of the fail-closed `503`. | Fixed: P7.1a |
| L-5 | Low | Visitor-controlled names can contain control characters and are used in an email subject; HTML is escaped and the text body is not a header. | Fixed: P7.1a |
| L-6 | Low | API responses rely on the proxy for HSTS, `nosniff`, `Referrer-Policy` and frame denial; there is no `TrustedHostMiddleware`. | Open: infrastructure |
| L-7 | Low | `GET /auth/invites/{token}` and the authenticated session routes have no rate limit. Token entropy and JWT verification make brute force impractical. | Accepted |

### H-1 Production security configuration is not provisioned

**Evidence:** `docs/deployment.md` status and §8.1, §10; no staging or production project exists; staging and production are recorded as future London projects. The local review cannot assert RLS, anon denial, bucket privacy, Data API state, backup retention or alert delivery in production.

**Impact:** The code can be secure locally while production is misconfigured. A public private-bucket policy, an enabled Data API, a missing backup or a missed alert would not be detected by this repository.

**Recommendation:** Execute `docs/deployment.md` §10 in order and fill §10.12. Do not launch until §10.9 (RLS/anon), §10.4 (buckets), §10.2 (Data API off and backups) and §8.3 (restore) have recorded production-derived evidence.

### M-1 Rate-limit contract drift

**Evidence at review time:** `docs/api.md` line 438 stated "`POST /auth/audit` is rate-limited per BFF secret" and "Admin mutations: 120 per minute per profile". `app/api/routes/auth.py` and the admin routers have no limiter dependency; `get_rate_limiter` is used only by `app/api/routes/enquiries.py`. `docs/openapi.yaml` advertised `429` for `/auth/audit` and `/auth/invites/accept`, but neither route can return it.

**Fixed in P7.1b:** `docs/api.md` §5 and §7 now state that the public enquiry limiter is the only FastAPI source of `429`; `POST /auth/audit` and admin mutations are explicitly not FastAPI-rate-limited, and the BFF/Supabase controls are named. `docs/openapi.yaml` no longer advertises `429` for `/auth/audit` or `/auth/invites/accept`; the enquiry `429` and `RateLimited` component remain. `tests/test_openapi_contract.py` asserts that no other operation advertises `429`. `docs/design.md` §10 closes D-RATE-LIMIT as Cloudflare edge rules plus exactly one API worker.

**Impact after fix:** The contract matches the implementation. The edge owns volumetric and per-IP limits, and the in-process enquiry limiter is a per-process backstop inside the single worker. A caller holding the BFF secret can still write audit rows at request rate if it bypasses Cloudflare; the BFF is server-only, and the origin firewall plus edge rules are the compensating controls.

**Remaining:** Create and record the Cloudflare rate-limit rules (`docs/deployment.md` §9 and §10.7) and keep the API at one worker. Both are launch steps, not code changes.

### M-2 Application database role is not least privilege

**Evidence at review time:** `docs/schema.md` §"Supabase and RLS setup" allowed Supabase `postgres` or a dedicated `BYPASSRLS` role; `.env.example` used `postgres.<project-ref>`; `app/services/admin_users.py` deletes `auth.sessions` with direct SQL. RLS is enabled but not forced; the local `leafclutch` role is a superuser.

**Fixed in P7.1c and P7.1c2:** the design decision is recorded in `docs/design.md` §10 (D-DB-ROLE) and the reviewed script is `scripts/create_runtime_role.sql`. The running API, email worker and retention job use `leafclutch_api` through `DATABASE_URL`; Alembic uses the `postgres`/owner role through `MIGRATION_DATABASE_URL` and falls back to `DATABASE_URL` only for local Docker. The role is `LOGIN`, `BYPASSRLS`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`; it has `CONNECT` through PostgreSQL's `PUBLIC` grant, `USAGE` on `public` only, DML on all `public` tables, `USAGE`/`SELECT` on all `public` sequences, `EXECUTE` on `public.revoke_user_sessions(uuid)` and default privileges for future `public` tables/sequences. It has no `CREATE` on the database or either schema, no persistent DDL, no `auth` schema usage and no privilege on any `auth` table.

Revision `b4e7c2a9d1f5` adds `public.revoke_user_sessions(target_user uuid) RETURNS integer`. It is `SECURITY DEFINER`, owned by the migration role, with `SET search_path = public, pg_temp`; it deletes that user's `auth.sessions` rows and returns the count. The revision revokes `EXECUTE` from `PUBLIC` and, where present, `anon`, `authenticated` and `service_role`, and does not depend on `leafclutch_api` existing. The role script grants `EXECUTE` only to `leafclutch_api` and fails closed if the function is absent or not `SECURITY DEFINER` with the pinned path, if `PUBLIC` can execute it, if the grant is missing, or if the role can `SELECT`/`INSERT`/`UPDATE`/`DELETE` any `auth` table. `app/features/users/service.py` calls the function instead of deleting `auth.sessions` directly.

**Local verification (28 November 2026, PostgreSQL 16 in Docker):** the P7.1c run created the role with an ephemeral password, used it over a real password login, and dropped it. All 28 `public` tables (27 application + `alembic_version`) allowed `SELECT`/`INSERT`/`UPDATE`/`DELETE` (28/28); a scratch table created after the grants also allowed the same DML, proving the default privileges, and no table allowed `TRUNCATE`. A scratch sequence allowed `nextval` through the default privileges. `public.faqs` insert/delete and a rolled-back `public.users` insert referencing `auth.users` succeeded, so the profile FK needs no `auth.users` `SELECT`. `SELECT`/`INSERT`/`UPDATE`/`DELETE` on `auth.users` were denied. `CREATE TABLE` in `public` and `auth`, `ALTER TABLE`, `DROP TABLE` and `TRUNCATE` were denied. `CREATE TEMP TABLE` succeeded through PostgreSQL's `PUBLIC` `TEMPORARY` grant; temporary tables are session-local. The test role, default ACLs, scratch objects and auth rows were removed afterwards; no password is recorded.

**P7.1c2 local verification:** the new revision was applied only to the local Docker database. The reviewed script created `leafclutch_api`; a real password login then reported `can_execute = t` and `auth_usage = f`. `SELECT public.revoke_user_sessions(...)` deleted two session rows and returned `2`, and a second call returned `0`; direct `SELECT count(*)`, `SELECT user_id` and `DELETE` on `auth.sessions` all failed with `permission denied for schema auth`, and `CREATE TABLE` in `public` failed. The role, default ACLs and test rows were removed afterwards. Six automated tests cover the function count and target isolation, `SECURITY DEFINER` with pinned `search_path`, `PUBLIC`/anon denial, runtime-role execute with auth-table denial, the role-script contract and the disable flow's function call. No password is recorded.

**Impact after fix:** a leaked runtime URL can read and write the application's public data by design and can revoke sessions for a supplied user id, but it cannot read password hashes, staff identities or session tokens, and it cannot delete or read `auth` rows directly. The revocation function deletes only the requested user's sessions and returns the count. `BYPASSRLS` remains because RLS is the anonymous-access backstop, not the Admin/Editor authorisation model.

**Hosted Supabase:** the old blocker is resolved. The function lives in `public`, which the migration role owns, so it can be created there without granting `USAGE` on `auth`; because it is `SECURITY DEFINER` and owned by the migration role, its `auth.sessions` delete runs with that role's access. The runtime role needs only `EXECUTE`. Staging and production must still apply `b4e7c2a9d1f5`, run the script and verify the grants in `docs/deployment.md` §10.2.1, then exercise a disable. If an older role still has `auth` grants, remove them as `supabase_admin` or recreate the role; the new script does not touch `auth`. Do not mark the production step complete until that evidence is recorded.

**Remaining:** create and verify the role and function in London staging and production (`docs/deployment.md` §10.2 and §10.2.1), keep `MIGRATION_DATABASE_URL` out of the API process, and reset the runtime password after an in-place restore.

### M-3 Storage move and completion metadata

**Evidence:** `app/services/media.py` updates `media.bucket` in the transaction, calls `adapter.move_object`, then commits. A storage failure rolls back; a commit failure after a successful move leaves the row pointing at the old bucket while the object is in the new one. `complete_upload` trusts the client's `mime_type`, `byte_size`, `checksum`, `width` and `height`; it checks them against the declared values but does not HEAD the object or read its size/type. `app/services/storage.py` sends the secret on `apikey` only and returns Storage-issued URLs.

**Impact:** A failed PATCH can strand an object, and a retry attempts to move from a bucket that no longer holds it. A caller with Editor access can register metadata that does not match the stored object; the bucket `allowed_mime_types` and `file_size_limit` are the effective controls. If those bucket settings are missing, a public object could be served with an unexpected type or size.

**Recommendation:** Set and verify both bucket policies before launch (the deployment runbook now requires this). Prefer a move-after-commit or an explicit compensating/repair job, and add a HEAD/object-info check on completion if the Storage API supports it. Record the residual risk if the move order is kept.

### M-4 `media_in_use` service race

**Evidence:** `app/services/media.py` performs reference checks before `session.delete`/soft delete; the approval evidence path has a database trigger (`guard_evidence_media` in `migrations/guards.py`), but project media, page-section payloads, service icons, product covers and SEO images are checked only in the service. A concurrent version insert can add a reference after the check and before the commit.

**Impact:** A soft-deleted media row can be referenced by a newly committed version, producing a broken public image or an inconsistent admin record. This is not a data leak.

**Recommendation:** Add a database guard or a serialisable/locking check for media references, or accept the race with a repair query and an admin warning. The plan already records this as a known gap; keep it visible in the launch checklist.

### L-1 Audit redaction was read-time only

**Fixed in P7.1a:** `record_audit` now applies `_redact_text` and `_redact_metadata` before insert. Sensitive keys and email, bearer-token, non-email hash and `key=value` values are filtered, while ids, roles, dates, counts and status metadata are preserved. A structured `email_hash` that is exactly a 64-character lowercase SHA-256 digest is stored on write so failed sign-in rows retain their correlation value; the admin read still filters `email_hash` and direct database access remains the investigation boundary. `tests/test_audit_write_redaction.py` and `tests/test_auth_audit.py` assert the stored digest, the filtered raw email and the filtered invalid hashes, passwords, message and note bodies and secret keys.

### L-2 Invite-token redaction edge

**Fixed in P7.1a:** `_safe_path` redacts every `/api/v1/auth/invites/` path except the exact `/accept` route, including trailing-slash and extra-segment forms. `tests/test_request_logging.py` covers those malformed paths. Proxy access logs still need the redaction rule in `docs/deployment.md` §4.4.6; uvicorn must keep `--no-access-log`.

### L-3 Failed staff outbox rows retained raw links

**Fixed in P7.1a:** the retention pass deletes delivered staff rows after 24 hours and permanently failed `staff_invite` / `staff_password_reset` rows after seven days, the invite expiry window. Recent failed rows stay available for inspection and resend; pending rows stay for the worker. Fixed-clock tests in `tests/test_retention_worker.py` cover the cutoff and idempotence.

### L-4 Turnstile response shape

**Fixed in P7.1a:** a JSON response that is not an object raises `TurnstileUnavailable`, so the enquiry route returns `503 dependency_unavailable` with `details.fallback_email` instead of `500`. `tests/test_enquiries_worker.py` covers list, string and number shapes; `tests/test_enquiries_public.py` covers the route response and confirms no enquiry or outbox row is stored.

### L-5 Visitor name in email subject

**Fixed in P7.1a:** `EnquiryCreate.name` and `InviteCreate.name` trim, reject C0 control characters and DEL, and accept normal Unicode names. Endpoint tests cover NUL, CR/LF, tab and Unicode names and check the stored row, internal subject and greeting. HTML escaping is unchanged. The same shared display-name rule now applies to `UserPatch.name` for staff display-name changes; `user.name_change` audit rows contain no old or new name.

### L-6 API security headers and host validation

**Evidence:** `docs/design.md` §7 requires HSTS, CSP/frame denial, `nosniff` and a strict referrer policy. FastAPI returns JSON and sets `Cache-Control`, `X-Request-ID` and `X-Robots-Tag` but not those headers; there is no `TrustedHostMiddleware`. The deployment runbook now puts them at the proxy.

**Impact:** A direct client or a misconfigured proxy can see weaker browser protections. Host-header attacks are limited because the app builds URLs from configured values, not the request host.

**Recommendation:** Enforce the headers at Caddy/Nginx/Cloudflare and verify with `curl -I`. Add `TrustedHostMiddleware` only if the host set is stable; the proxy is the primary control.

### L-7 Unthrottled invite lookup and session reads

**Evidence:** `GET /api/v1/auth/invites/{token}` is public with no limiter; `/auth/session` and `/auth/me` require a valid JWT and update `last_seen_at` per call. Invite tokens are 32 random bytes (`app/services/invites.py`) and only the SHA-256 hash is stored.

**Impact:** Brute force is infeasible at 256 bits. A valid token holder can generate database writes at request rate, but the BFF and Supabase limits apply. Low.

**Recommendation:** Leave as accepted, or cover the invite route with the Cloudflare edge rule. Do not add a FastAPI lock table in Phase 1; D-RATE-LIMIT is closed on the edge plus one worker.

## 3. RLS and anonymous-access proof

Local read-only checks on 28 November 2026, PostgreSQL 16 in Docker:

```text
application tables (excluding alembic_version): 27
RLS enabled: 27
RLS forced: 0
policies in public: 0
anon table grants: none locally
anon SELECT on enquiries/users/audit_log/media/email_outbox/invites: permission denied
```

`tests/test_invariants.py::test_rls_enabled_on_every_app_table_and_anon_denied` goes further than the local manual check: it grants `SELECT` on `users` to `anon`, sets the role and asserts `count(*) = 0`. That proves RLS denial, not merely missing privileges. The same test asserts 27 application tables. `tests/test_invariants.py::test_application_table_count_is_27` covers the count.

RLS is **not forced**. The table owner and a `BYPASSRLS` role bypass it; the service uses a privileged role by design. RLS is a backstop for `anon`/`authenticated`, not the Admin/Editor authorisation model. The Data API must stay disabled; if it is enabled, RLS with zero policies still denies rows, but the hidden surface should not exist.

Production proof is a launch blocker (H-1): run §10.9 of `docs/deployment.md` on the London project and record the output. The local result does not prove the production project.

## 4. Auth, role and MFA gates

| Control | Evidence |
|---|---|
| ES256 only, signature verified against JWKS | `app/core/security.py`; `ALLOWED_ALGORITHMS = ("ES256",)`, `PyJWK` for EC P-256, 10-minute cache and one forced refresh on an unknown `kid`. |
| Issuer, audience, expiry, required claims | `jwt.decode` with issuer, audience, leeway and `REQUIRED_CLAIMS` including `sub`, `email`, `aal`, `session_id`, `iat`, `exp`. Tests in `tests/test_jwt_verifier.py` cover wrong issuer/audience, bad signature, expired and invalid `aal`. |
| Anonymous Supabase users rejected | `is_anonymous is True` is rejected in `_validated`. Test `test_invalid_aal_and_anonymous_tokens_are_rejected`. |
| Profile identity and status | `load_profile` selects `public.users` by `sub`; missing or disabled profiles return `403 forbidden`. Role is read only from `public.users`, never `user_metadata`. |
| `aal2` for every admin route | `require_staff` returns `403 mfa_required` for `aal1`; `require_admin` additionally requires `role == "Admin"`. Every admin router dependency was enumerated in this review. |
| Editor limits | Publish, unpublish, rollback, order, legal/product approval, approvals record/revoke and all user/invite/enquiry/audit routes use `require_admin`; Editor tests assert `403 forbidden` and `mfa_required`. Content DELETE uses `require_staff` with service policy: Editor may delete only an own `draft_state = 'draft'` item that is not currently published (no `published_version_id`, including after an Admin unpublish clears it); another/null creator returns `403 forbidden`, and fixed/currently published/in-review items return `409 invalid_state`. Media DELETE uses `require_staff` with service policy: Editor may delete only a live row whose `uploader_user_id` matches the caller; another or null uploader returns `403 forbidden`, and referenced media returns `409 media_in_use` and stays live. Admin may delete any live unreferenced media. |
| 12-hour idle boundary | `is_idle` uses `last_seen_at >= now - 12h`; `/auth/session` starts a fresh window, `/auth/me` and staff requests refresh it. Tests in `tests/test_auth_session.py`. |
| BFF shared secret | `require_bff_secret` uses `secrets.compare_digest`, returns `503` when unconfigured and `401 unauthorized` on mismatch; tests in `tests/test_auth_audit.py`. |
| Last Admin | Service pre-check returns `409 last_admin`; `protect_users` trigger rejects disable/demote/delete of the last active Admin. Tests `test_last_admin_cannot_be_disabled_demoted_or_deleted`, `test_another_active_admin_allows_disabling`, `test_database_guard_is_the_final_last_admin_check`. |
| Invite acceptance | Seven-day expiry, revoked/accepted checks, lock on the invite row, confirmed Supabase user through the Admin API, profile insert, compensating delete on failure. Tests in `tests/test_auth_invites.py`. |

Residual: the last-Admin trigger locks another Admin row, so two simultaneous cross-demotions can deadlock; PostgreSQL aborts one, which preserves the invariant but can surface a database error instead of a clean `409`. No concurrent test exists. This is a robustness gap, not an authorisation bypass.

## 5. Secrets, logs and redaction

- **Repository:** `.env` is gitignored (`Backend/.gitignore`) and mode `600`; `.env.example` contains placeholders only. `gitleaks` v8.28.0 scanned the full branch history and more than 3 MB with no leaks.
- **Configuration:** `app/core/config.py` reads secrets from the environment or `.env`. Production must not ship `.env`; use the secret manager or a root-owned `EnvironmentFile` (§10.6). `SUPABASE_SECRET_KEY` is used only server-side for the Admin API and Storage, never returned to the browser or BFF.
- **Logs:** one completion line per request with `request_id`, method, safe path, status and duration; query strings, headers and bodies are never logged. Every `/api/v1/auth/invites/` path except the exact `/accept` route is redacted, including malformed forms. `--no-access-log` is required.
- **Sentry:** `send_default_pii=False`, no request bodies, no local variables, FastAPI-only integration; `before_send` removes headers, cookies, query strings, bodies, email addresses, bearer tokens and `key=value` secrets and keeps only the user id. Tests in `tests/test_observability.py`.
- **Audit:** append-only trigger; only the retention job can delete, under `SET LOCAL leafclutch.audit_retention = 'on'` and older than 12 months. `record_audit` filters sensitive keys and values before insert, except a structured `email_hash` that is exactly a lowercase 64-character SHA-256 digest. That digest remains available to direct database investigation for failed sign-in correlation; the admin read hides it. Audit rows contain no enquiry message, note body, raw email, other hash, password, TOTP secret or token.
- **Email/outbox:** raw invite and recovery links are stored in `email_outbox.text_body` until delivery, then purged after 24 hours if delivered or after seven days if permanently failed. Pending rows stay for the worker. Logs and Sentry report outbox ids, kinds and exception types only.
- **Error envelope:** `APIError`, validation, HTTP and unhandled exceptions all return `{error: {code, message, request_id}}`; a 500 exposes no exception, SQL or stack trace. `tests/test_request_logging.py` covers the unhandled path.

## 6. Rate limits and abuse controls

Implemented: the public enquiry path has a 3-per-10-minute IP window and a 10-per-24-hour hashed-email window, after Turnstile; a filled honeypot returns the success shape without writing. Turnstile fails closed when unconfigured, unreachable, returning invalid JSON or returning a non-object payload, and the enquiry route returns `503` with the direct-email fallback. Display names reject ASCII control characters before an email subject or body is built. CSV export neutralises formula-like cells.

Phase 1 boundary (D-RATE-LIMIT closed): Cloudflare edge rate-limit rules plus exactly one API worker. FastAPI returns `429` only from the public enquiry limiter; `POST /auth/audit` and admin mutations have no FastAPI limiter and the contract says so (M-1 fixed). The enquiry limiter is an in-process `FixedWindowRateLimiter`: it is per worker and cleared on restart, and it is a backstop inside the single worker rather than a durable store. Do not run a second API worker without a durable store and a contract change.

Residual controls and limits:

- `client_ip` trusts `CF-Connecting-IP` up to 64 characters. If the origin is reachable directly, a caller can rotate the header and bypass the IP window; the origin firewall and Cloudflare proxy are required (§10.7).
- Supabase's built-in auth limits and the BFF failed-login throttle are external controls; this repository cannot verify them.
- The Cloudflare rules and the one-worker setting are infrastructure steps and remain part of H-1 until recorded in `docs/deployment.md` §10.12.

## 7. Storage consistency

- Public `site-media` and private `proof-evidence` buckets are selected from visibility; presign checks MIME, size and alt text; completion HEADs the stored object and rejects a missing object or a stored size/MIME type that differs from the declaration.
- Approval evidence can never become public: `guard_evidence_media` keeps referenced evidence private and undeleted; `guard_public_transition`/the service rejects a non-image private object becoming public.
- Signed private URLs are 30–300 seconds; public media uses a stable public URL. The secret key is sent on `apikey`, never as a browser credential.
- **M-3 fixed in P7.1d.** A visibility change copies the object, commits the row and removes the old copy; public-to-private deletes the public object before the commit, so no public object stays readable behind a private row. Storage and commit failures are compensated and retried idempotently. A crash in the residual window is repaired by `scripts/reconcile_media_storage.py`, which treats the row as authoritative. Client checksum and pixel dimensions remain unverified; bucket `file_size_limit` and `allowed_mime_types` are the backstop.
- **M-4 fixed in P7.1d.** `guard_media_reference` takes `FOR SHARE` on the media row for every editorial reference insert and rejects a soft-deleted row; media soft deletion locks the row `FOR UPDATE` before its reference check. A deletion and a concurrent version insert serialise in either order. `tests/test_media_references.py` includes the real two-connection race; the approval-evidence triggers are unchanged and tested. Media DELETE uses `require_staff`; `lifecycle.delete_media` checks Editor uploader ownership (`uploader_user_id == actor.id`; null/other returns `403 forbidden`) before the reference map, while Admin may delete any live unreferenced row.
- Bucket `file_size_limit`, `allowed_mime_types`, private-bucket policies and CORS are operator setup. They are not in the migration and cannot be verified from this repository. This is part of H-1.

## 8. Dependency and secret scan

| Check | Result |
|---|---|
| `uv run pytest -q` | 428 passed |
| `uv run alembic check` | No new upgrade operations detected; head `b4e7c2a9d1f5` |
| `uv run openapi-spec-validator docs/openapi.yaml` | OK |
| `uv run ruff check` | All checks passed |
| `uv run mypy app` | Success: no issues found in 69 source files |
| `uv audit` | 61 packages, no known vulnerabilities and no adverse project statuses (experimental command) |
| `gitleaks detect` v8.28.0 | Full branch history, more than 3 MB, no leaks |
| Local runtime-role verification | Ephemeral `leafclutch_api` role: 28/28 public-table DML, scratch-table/sequence default privileges, `EXECUTE` on `public.revoke_user_sessions(uuid)`, persistent DDL and direct `auth.sessions`/`auth.users` access denied; role dropped |
| Local session-revocation proof | Local Docker migration `b4e7c2a9d1f5`: `SECURITY DEFINER`, pinned `search_path`, `EXECUTE` revoked from `PUBLIC`; function returned 2 then 0; six tests |
| Local dump/restore rehearsal | Alembic head, 27/27 RLS, `auth.users` present; not a Supabase backup test |

Python target is `>=3.13`; the local run used 3.14.6 and CI pins 3.13. Dependency versions are locked in `uv.lock`; deploy with `uv sync --frozen`. No `pip-audit` was installed; `uv audit` is the dependency audit used here.

## 9. Privacy and retention

- Enquiries are hard-deleted at 24 months by the retention worker, cascading notes and outbox rows; an Admin can hard-delete earlier. Tests in `tests/test_admin_enquiries.py` and `tests/test_retention_worker.py`.
- Audit rows are deleted at 12 months only under the transaction-local retention flag; ordinary update/delete is blocked. Tests in `tests/test_invariants.py` and `tests/test_retention_worker.py`.
- Delivered `staff_invite` / `staff_password_reset` outbox rows are purged after 24 hours and permanently failed staff rows after seven days; recent failed rows remain for inspection and resend.
- Public reads return published content only; drafts, deleted rows, expired approvals, private evidence and audit/user rows never appear. Tests in `tests/test_public_content.py`.
- A production backup and a staging restore contain personal data. Restrict access, do not copy to development and delete the restored staging project after verification (§8.2).
- The privacy notice must be published and approved before the enquiry form can collect data; the database trigger requires a privacy-page consent version. Legal wording still needs human sign-off (P7.2).

## 10. Accepted risks

These are accepted for Phase 1 only with the compensating controls shown. Each needs an owner and a review date before launch.

| Risk | Compensating control | Owner |
|---|---|---|
| Development Supabase is in Singapore | Test data only; no production data; staging and production are London | Backend lead |
| In-process enquiry limiter and a single API worker | Turnstile, honeypot, hashed-email window, Cloudflare edge rules and origin firewall before launch; D-RATE-LIMIT closed on these controls | Team |
| Runtime role keeps `BYPASSRLS` | No persistent DDL, no `auth` schema/table privileges, only `EXECUTE` on the session-revocation function, public data only by design, secret manager and rotation plan | Backend lead |
| No WAF or third-party penetration test in Phase 1 | Cloudflare managed rules, rate limits and the controls in this review | Team |
| No recovery beyond the daily backup if PITR is not bought | Documented 24-hour RPO and 4-hour RTO; owner accepts | Backend lead |
| Supabase tokens live in HttpOnly BFF cookies, not a server-side store (ADR 0009) | Tokens are never exposed to browser JavaScript, client components or `localStorage`; host-only cookies, `Secure` in production, `SameSite=Lax`; signed 12-hour admin cookie; same-origin CSRF checks; a dedicated server-side store is future hardening | Frontend/BFF lead |

## 11. Human verifications still required

1. Create the London staging and production projects; run §10.9 and record 27/27 RLS and anon denial.
2. Verify the Data API is off with the publishable key.
3. Verify the private bucket has no anon policy, the public bucket has no write/list policy, both size/MIME limits are set and CORS is configured.
4. Configure Auth (sign-ups off, OTP 3600, password 12, sessions 43200/604800, JWT 3600, ES256, exact redirects, SMTP) and test password reset, confirmation and invite acceptance.
5. Configure daily backups or PITR, copy both buckets, run a production-derived restore to staging and fill §8.3. **No Supabase restore has been tested.**
6. Configure Sentry, the uptime monitor and the alert owner; send a test event and trigger an alert.
7. Create and verify the `leafclutch_api` runtime role and `public.revoke_user_sessions(uuid)` in London staging and production with `scripts/create_runtime_role.sql` and §10.2.1, and record the output. The hosted `auth`-grant blocker is resolved by the function (M-2 is closed in design and local proof; production creation and a disable smoke test remain).
8. Create and record the Cloudflare edge rate-limit rules and keep the API at one worker (M-1 contract drift is fixed; the edge rule and single-worker setting are infrastructure steps).
9. Verify HEAD/copy/delete and `scripts/reconcile_media_storage.py` against staging Storage once the buckets exist; M-3/M-4 are fixed and locally tested, but the real Storage API shape is unverified here.
10. Complete the BFF end-to-end flow (P7.3) and legal/content sign-off (P7.2).

## 12. Ticket status

- **P6.4 Backups and restore:** documentation is complete in `docs/deployment.md` §8, but the restore has **not** been tested against a Supabase backup. Do not tick P6.4 until §8.3 has a production-derived row.
- **P6.5 Deployment:** the production runbook is complete in `docs/deployment.md` §10, but no London staging or production deployment exists. Do not tick P6.5 until §10.12 is filled for staging and production.
- **P7.1 Security review:** the review is complete with this document and the proof in §8. It can be ticked once committed; the launch blockers above remain open and are the gates for P7.4.
- **P7.1b Rate-limit contract:** complete. `docs/api.md`, `docs/openapi.yaml` and `docs/design.md` state the enforced limits and close D-RATE-LIMIT; `tests/test_openapi_contract.py` guards the `429` scope. The Cloudflare rule and one-worker setting remain launch steps.
- **P7.1c Database role:** complete locally. The decision is recorded, `scripts/create_runtime_role.sql` is reviewed, and the grants were verified against Docker PostgreSQL 16 with an ephemeral role. The hosted `auth`-schema blocker is resolved by P7.1c2; creating and verifying the role and function on hosted Supabase remains a launch step.
- **P7.1c2 Hosted session revocation:** complete locally. Revision `b4e7c2a9d1f5` adds the `SECURITY DEFINER` function with pinned `search_path`; the disable flow calls it; the role script grants only `EXECUTE` and fails closed on auth-table access; six tests and a real-login local proof pass. Staging and production creation, verification and a disable smoke test remain launch steps.
