# Phase 1 security review

Status: read-only security and launch-readiness review completed 28 November 2026 against commit `8321e73` on branch `prabesh-00`. This is a code and database review, not a penetration test. No staging or production environment exists yet, so production RLS, bucket policies, backups and alerting are **unverified** and listed as launch blockers.

Scope: the FastAPI backend (`app/`), Alembic migrations and guards (`migrations/`), the database contract (`docs/schema.md`), deployment and operations (`docs/deployment.md`), the API contract (`docs/api.md`, `docs/openapi.yaml`), tests and configuration. The Next.js BFF is a placeholder and was reviewed only through its documented handoff. Supabase, Cloudflare, Resend, Turnstile and Sentry dashboards were not accessed; the development Supabase project was not modified.

Method: code reading against the Phase 1 bar in `docs/design.md` §7 and `AGENTS.md`; the full test suite; read-only SQL on the local PostgreSQL 16 database; a local logical dump/restore rehearsal; `gitleaks` over the full history; and `uv audit` over the lockfile. No production data or secrets were used.

## 1. Summary

| Area | Result |
|---|---|
| RLS on all 27 application tables | **Pass locally**: 27/27 enabled, 0 policies, anon denied. Production verification is a launch blocker because no production project exists. |
| Role and `aal2` gates | **Pass**: every admin route resolves a staff profile from `public.users`, requires `aal2`, and applies Admin/Editor rules; tests cover 401/403/`mfa_required`. |
| Last-Admin protection | **Pass**: service pre-check plus `protect_users` database trigger; tests cover disable, demote and delete. |
| Invite-token handling and log redaction | **Pass with a low-severity edge gap**: only the SHA-256 hash is stored; the exact route is redacted in logs; malformed token paths can still be logged. |
| Audit redaction and append-only | **Pass with a low-severity gap**: append-only trigger and read-time redaction work; `record_audit` does not sanitise at write time. |
| Secret handling | **Pass in the repository**: `.env` gitignored, mode 600, no leaks in the full history. Production secret-manager placement is an open infrastructure step. |
| Rate limiting | **Gap**: the enquiry limiter is in-process; `POST /auth/audit` and admin mutations are documented as rate-limited but are not. This is a contract and defence-in-depth gap. |
| Storage consistency | **Gap**: object move happens before the database commit, completion trusts client metadata, and bucket policies/CORS are human setup. |
| Dependency vulnerabilities | **Pass**: `uv audit` found no known vulnerabilities in 61 packages. |
| Auth and error paths | **Pass**: ES256/JWKS checks, issuer/audience/expiry/required claims, anonymous rejection, generic error envelope and request ids are covered by tests. |
| Backups and deployment | **Not verified**: no production project, no Supabase backup restore, no London deployment. Documentation is ready; evidence is not. |

No **Critical** finding was identified. The highest-risk items are the unprovisioned production controls and the rate-limit contract drift.

## 2. Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| H-1 | High (launch blocker) | Production security configuration does not exist and cannot be verified: no London project, no bucket policies, no Data API-off proof, no backup policy, no alerting. | Open: human/infrastructure |
| M-1 | Medium (launch blocker for the contract) | `docs/api.md` promises rate limits that the code does not implement: `POST /auth/audit` and admin mutations. | Open |
| M-2 | Medium | The application database role is planned as Supabase `postgres` (BYPASSRLS/superuser-equivalent), not a dedicated least-privilege role. | Open: decision + infrastructure |
| M-3 | Medium | Storage move is committed after the object move; a failed commit can leave the object and row in different buckets with no repair path. Completion also trusts client-supplied MIME/size metadata. | Open |
| M-4 | Medium | The non-approval `media_in_use` checks are service-level; a concurrent version creation can reference media between the check and the soft delete. | Open |
| L-1 | Low | Audit redaction runs on read, not on write; a future caller could persist PII for 12 months. | Accepted for now |
| L-2 | Low | Invite-token redaction misses malformed paths such as a trailing slash or suffix; proxy access logs must also be configured. | Open: hardening |
| L-3 | Low | Failed `staff_invite` / `staff_password_reset` outbox rows keep the raw link indefinitely; only delivered rows are purged after 24 hours. | Accepted with controls |
| L-4 | Low | A non-object JSON response from Turnstile raises `AttributeError` and returns `500` instead of the fail-closed `503`. | Open: hardening |
| L-5 | Low | Visitor-controlled names can contain control characters and are used in an email subject; HTML is escaped and the text body is not a header. | Open: hardening |
| L-6 | Low | API responses rely on the proxy for HSTS, `nosniff`, `Referrer-Policy` and frame denial; there is no `TrustedHostMiddleware`. | Open: infrastructure |
| L-7 | Low | `GET /auth/invites/{token}` and the authenticated session routes have no rate limit. Token entropy and JWT verification make brute force impractical. | Accepted |

### H-1 Production security configuration is not provisioned

**Evidence:** `docs/deployment.md` status and §8.1, §10; no staging or production project exists; staging and production are recorded as future London projects. The local review cannot assert RLS, anon denial, bucket privacy, Data API state, backup retention or alert delivery in production.

**Impact:** The code can be secure locally while production is misconfigured. A public private-bucket policy, an enabled Data API, a missing backup or a missed alert would not be detected by this repository.

**Recommendation:** Execute `docs/deployment.md` §10 in order and fill §10.12. Do not launch until §10.9 (RLS/anon), §10.4 (buckets), §10.2 (Data API off and backups) and §8.3 (restore) have recorded production-derived evidence.

### M-1 Rate-limit contract drift

**Evidence:** `docs/api.md` line 438 states "`POST /auth/audit` is rate-limited per BFF secret" and "Admin mutations: 120 per minute per profile". `app/api/routes/auth.py` and the admin routers have no limiter dependency; `get_rate_limiter` is used only by `app/api/routes/enquiries.py`. `docs/openapi.yaml` advertises `429` for `/auth/audit` and `/auth/invites/accept`, but neither route can return it. The in-process limiter is documented as per-process in `app/core/rate_limit.py` and `docs/deployment.md` §7.

**Impact:** A caller holding the BFF secret, or a compromised BFF, can write audit rows without a FastAPI throttle. A multi-worker API multiplies the enquiry limit and splits counters. The contract gives false assurance to the frontend and to reviewers.

**Recommendation:** Before launch, either implement the documented limits (durable store or a reviewed in-process limit with an explicit per-process note) or amend `docs/api.md` and the OpenAPI `429` entries to match what is actually enforced. Keep Cloudflare edge limiting as the production boundary and run one API worker until D-RATE-LIMIT is closed.

### M-2 Application database role is not least privilege

**Evidence:** `docs/schema.md` §"Supabase and RLS setup" says the FastAPI connection must use Supabase `postgres` or a dedicated `BYPASSRLS` role; `.env.example` uses `postgres.<project-ref>`; `app/services/admin_users.py` deletes `auth.sessions` with direct SQL. RLS is enabled but not forced; the table owner bypasses it. The local `leafclutch` role is a superuser.

**Impact:** A leaked `DATABASE_URL` gives full schema and `auth` schema access, including password hashes and all personal data. RLS does not constrain the application role by design, so this is blast-radius reduction rather than an authorisation bypass.

**Recommendation:** Decide and record one of: (a) create a dedicated login role with `BYPASSRLS`, only the required `public` table/sequence privileges and `DELETE` on `auth.sessions`, then verify migrations and smoke tests with it; or (b) formally accept the `postgres` role with host isolation, a secret-manager-only credential and an incident rotation procedure. Either way, do not use `anon` or `authenticated` for FastAPI.

### M-3 Storage move and completion metadata

**Evidence:** `app/services/media.py` updates `media.bucket` in the transaction, calls `adapter.move_object`, then commits. A storage failure rolls back; a commit failure after a successful move leaves the row pointing at the old bucket while the object is in the new one. `complete_upload` trusts the client's `mime_type`, `byte_size`, `checksum`, `width` and `height`; it checks them against the declared values but does not HEAD the object or read its size/type. `app/services/storage.py` sends the secret on `apikey` only and returns Storage-issued URLs.

**Impact:** A failed PATCH can strand an object, and a retry attempts to move from a bucket that no longer holds it. A caller with Editor access can register metadata that does not match the stored object; the bucket `allowed_mime_types` and `file_size_limit` are the effective controls. If those bucket settings are missing, a public object could be served with an unexpected type or size.

**Recommendation:** Set and verify both bucket policies before launch (the deployment runbook now requires this). Prefer a move-after-commit or an explicit compensating/repair job, and add a HEAD/object-info check on completion if the Storage API supports it. Record the residual risk if the move order is kept.

### M-4 `media_in_use` service race

**Evidence:** `app/services/media.py` performs reference checks before `session.delete`/soft delete; the approval evidence path has a database trigger (`guard_evidence_media` in `migrations/guards.py`), but project media, page-section payloads, service icons, product covers and SEO images are checked only in the service. A concurrent version insert can add a reference after the check and before the commit.

**Impact:** A soft-deleted media row can be referenced by a newly committed version, producing a broken public image or an inconsistent admin record. This is not a data leak.

**Recommendation:** Add a database guard or a serialisable/locking check for media references, or accept the race with a repair query and an admin warning. The plan already records this as a known gap; keep it visible in the launch checklist.

### L-1 Audit redaction is read-time only

**Evidence:** `record_audit` in `app/services/audit.py` inserts `summary` and `changes` as supplied. Redaction (`_redact_text`, `_redact_metadata`) runs in `list_audit_entries` and in the Sentry scrubber. Current callers were reviewed and pass only ids, roles, dates, counts and status metadata.

**Impact:** A future caller could persist an email, message body, token or hash in the audit table for 12 months, even though the admin read and Sentry would hide it.

**Recommendation:** Apply the same filter in `record_audit` before insert, or add a database check/trigger for prohibited patterns. Keep the read-time filter as defence in depth.

### L-2 Invite-token redaction edge

**Evidence:** `app/core/middleware.py` redacts `/api/v1/auth/invites/<token>` only when the path ends at the token; `/api/v1/auth/invites/<token>/` and `/api/v1/auth/invites/<token>/extra` are logged in full. `app/core/observability.py` uses a broader pattern and redacts those paths in Sentry. Uvicorn must run with `--no-access-log`; proxy logs must be configured separately.

**Impact:** A malformed request or scanner can put a live invite token in the API completion line or proxy log. The token expires in seven days and is single-use on acceptance, but it is credential material.

**Recommendation:** Broaden `_safe_path` to redact any path beginning `/api/v1/auth/invites/` except `/accept`, preserving only the suffix; add a regression test for trailing slash and suffix. Keep `--no-access-log` and the proxy redaction rule.

### L-3 Failed staff outbox rows retain raw links

**Evidence:** `app/services/retention.py` deletes delivered `staff_invite` / `staff_password_reset` rows after 24 hours. Failed rows stay for inspection, and their `text_body` contains the raw invite or recovery link. `docs/schema.md` and `docs/deployment.md` already say not to dump outbox rows.

**Impact:** A database reader or backup can recover a live invite/recovery link from a failed row. Database access is restricted, the invite expires in seven days and the recovery link is single-use and short-lived.

**Recommendation:** Purge failed staff rows after the invite expiry or a fixed 7-day window, or redact the link in the stored body after failure. Do not log the link.

### L-4 Turnstile response shape

**Evidence:** `app/services/turnstile.py` calls `payload.get("success")` after `response.json()` without checking that the payload is a dict. A JSON array or scalar raises `AttributeError`, which the middleware maps to `500 internal_error`.

**Impact:** A malformed Cloudflare response produces a 500 rather than the documented `503 dependency_unavailable` with the fallback email. No personal data is stored.

**Recommendation:** Check `isinstance(payload, dict)` and raise `TurnstileUnavailable` otherwise; add a test. This is a small hardening fix, not a launch blocker.

### L-5 Visitor name in email subject

**Evidence:** `app/services/email_templates.py` puts `enquiry.name` in the internal subject and text body; HTML is escaped. `EnquiryCreate` trims but does not reject embedded control characters. `ResendEmailSender` sends the subject as a JSON field, and the visitor email is validated against `EMAIL_PATTERN`.

**Impact:** A name containing CR/LF or a very long value can produce an invalid subject or a provider rejection. Modern email APIs construct headers from JSON and are expected to reject newlines; this is not a demonstrated header-injection path.

**Recommendation:** Reject control characters in display names (enquiry name, invite name) or normalise them to spaces before building a subject. Keep HTML escaping.

### L-6 API security headers and host validation

**Evidence:** `docs/design.md` §7 requires HSTS, CSP/frame denial, `nosniff` and a strict referrer policy. FastAPI returns JSON and sets `Cache-Control`, `X-Request-ID` and `X-Robots-Tag` but not those headers; there is no `TrustedHostMiddleware`. The deployment runbook now puts them at the proxy.

**Impact:** A direct client or a misconfigured proxy can see weaker browser protections. Host-header attacks are limited because the app builds URLs from configured values, not the request host.

**Recommendation:** Enforce the headers at Caddy/Nginx/Cloudflare and verify with `curl -I`. Add `TrustedHostMiddleware` only if the host set is stable; the proxy is the primary control.

### L-7 Unthrottled invite lookup and session reads

**Evidence:** `GET /api/v1/auth/invites/{token}` is public with no limiter; `/auth/session` and `/auth/me` require a valid JWT and update `last_seen_at` per call. Invite tokens are 32 random bytes (`app/services/invites.py`) and only the SHA-256 hash is stored.

**Impact:** Brute force is infeasible at 256 bits. A valid token holder can generate database writes at request rate, but the BFF and Supabase limits apply. Low.

**Recommendation:** Leave as accepted, or add the edge limit to the invite route. Do not add a FastAPI lock table without the D-RATE-LIMIT decision.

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
| Editor limits | Publish, unpublish, rollback, order, delete, legal/product approval, approvals record/revoke and all user/invite/enquiry/audit routes use `require_admin`; Editor tests assert `403 forbidden` and `mfa_required`. |
| 12-hour idle boundary | `is_idle` uses `last_seen_at >= now - 12h`; `/auth/session` starts a fresh window, `/auth/me` and staff requests refresh it. Tests in `tests/test_auth_session.py`. |
| BFF shared secret | `require_bff_secret` uses `secrets.compare_digest`, returns `503` when unconfigured and `401 unauthorized` on mismatch; tests in `tests/test_auth_audit.py`. |
| Last Admin | Service pre-check returns `409 last_admin`; `protect_users` trigger rejects disable/demote/delete of the last active Admin. Tests `test_last_admin_cannot_be_disabled_demoted_or_deleted`, `test_another_active_admin_allows_disabling`, `test_database_guard_is_the_final_last_admin_check`. |
| Invite acceptance | Seven-day expiry, revoked/accepted checks, lock on the invite row, confirmed Supabase user through the Admin API, profile insert, compensating delete on failure. Tests in `tests/test_auth_invites.py`. |

Residual: the last-Admin trigger locks another Admin row, so two simultaneous cross-demotions can deadlock; PostgreSQL aborts one, which preserves the invariant but can surface a database error instead of a clean `409`. No concurrent test exists. This is a robustness gap, not an authorisation bypass.

## 5. Secrets, logs and redaction

- **Repository:** `.env` is gitignored (`Backend/.gitignore`) and mode `600`; `.env.example` contains placeholders only. `gitleaks` v8.28.0 scanned the full branch history and more than 3 MB with no leaks.
- **Configuration:** `app/core/config.py` reads secrets from the environment or `.env`. Production must not ship `.env`; use the secret manager or a root-owned `EnvironmentFile` (§10.6). `SUPABASE_SECRET_KEY` is used only server-side for the Admin API and Storage, never returned to the browser or BFF.
- **Logs:** one completion line per request with `request_id`, method, safe path, status and duration; query strings, headers and bodies are never logged. The exact invite route is redacted; L-2 covers malformed paths. `--no-access-log` is required.
- **Sentry:** `send_default_pii=False`, no request bodies, no local variables, FastAPI-only integration; `before_send` removes headers, cookies, query strings, bodies, email addresses, bearer tokens and `key=value` secrets and keeps only the user id. Tests in `tests/test_observability.py`.
- **Audit:** append-only trigger; only the retention job can delete, under `SET LOCAL leafclutch.audit_retention = 'on'` and older than 12 months. The admin read redacts sensitive keys and values; L-1 covers write-time sanitisation. Audit rows contain no enquiry message, note body, password, TOTP secret or token.
- **Email/outbox:** raw invite and recovery links are stored in `email_outbox.text_body` until delivery, then purged after 24 hours if delivered. L-3 covers failed rows. Logs and Sentry report outbox ids, kinds and exception types only.
- **Error envelope:** `APIError`, validation, HTTP and unhandled exceptions all return `{error: {code, message, request_id}}`; a 500 exposes no exception, SQL or stack trace. `tests/test_request_logging.py` covers the unhandled path.

## 6. Rate limits and abuse controls

Implemented: the public enquiry path has a 3-per-10-minute IP window and a 10-per-24-hour hashed-email window, after Turnstile; a filled honeypot returns the success shape without writing. Turnstile fails closed when unconfigured or unreachable and the enquiry route returns `503` with the direct-email fallback. CSV export neutralises formula-like cells.

Not implemented or not durable:

- `POST /auth/audit` and admin mutations have no FastAPI limiter (M-1).
- The enquiry limiter is an in-process `FixedWindowRateLimiter`; it is per worker and cleared on restart. A multi-worker deployment needs the Cloudflare edge limit and a durable store (D-RATE-LIMIT).
- `client_ip` trusts `CF-Connecting-IP` up to 64 characters. If the origin is reachable directly, a caller can rotate the header and bypass the IP window; the origin firewall and Cloudflare proxy are required (§10.7).
- Supabase's built-in auth limits and the BFF failed-login throttle are external controls; this repository cannot verify them.

## 7. Storage consistency

- Public `site-media` and private `proof-evidence` buckets are selected from visibility; presign checks MIME, size and alt text; completion rechecks and rejects a bucket/visibility mismatch and duplicate object keys.
- Approval evidence can never become public: `guard_evidence_media` keeps referenced evidence private and undeleted; `guard_public_transition`/the service rejects a non-image private object becoming public.
- Signed private URLs are 30–300 seconds; public media uses a stable public URL. The secret key is sent on `apikey`, never as a browser credential.
- M-3: move before commit and client-asserted completion metadata. M-4: service-level `media_in_use` race. Both are documented and need either a fix or a recorded acceptance before launch.
- Bucket `file_size_limit`, `allowed_mime_types`, private-bucket policies and CORS are operator setup. They are not in the migration and cannot be verified from this repository. This is part of H-1.

## 8. Dependency and secret scan

| Check | Result |
|---|---|
| `uv run pytest -q` | 372 passed |
| `uv run alembic check` | No new upgrade operations detected; head `9b7d2e4a6c1f` |
| `uv run openapi-spec-validator docs/openapi.yaml` | OK |
| `uv run ruff check` | All checks passed |
| `uv run mypy app` | Success: no issues found in 68 source files |
| `uv audit` | 61 packages, no known vulnerabilities and no adverse project statuses (experimental command) |
| `gitleaks detect` v8.28.0 | Full branch history, more than 3 MB, no leaks |
| Local dump/restore rehearsal | Alembic head, 27/27 RLS, `auth.users` present; not a Supabase backup test |

Python target is `>=3.13`; the local run used 3.14.6 and CI pins 3.13. Dependency versions are locked in `uv.lock`; deploy with `uv sync --frozen`. No `pip-audit` was installed; `uv audit` is the dependency audit used here.

## 9. Privacy and retention

- Enquiries are hard-deleted at 24 months by the retention worker, cascading notes and outbox rows; an Admin can hard-delete earlier. Tests in `tests/test_admin_enquiries.py` and `tests/test_retention_worker.py`.
- Audit rows are deleted at 12 months only under the transaction-local retention flag; ordinary update/delete is blocked. Tests in `tests/test_invariants.py` and `tests/test_retention_worker.py`.
- Delivered `staff_invite` / `staff_password_reset` outbox rows are purged after 24 hours; L-3 covers failed rows.
- Public reads return published content only; drafts, deleted rows, expired approvals, private evidence and audit/user rows never appear. Tests in `tests/test_public_content.py`.
- A production backup and a staging restore contain personal data. Restrict access, do not copy to development and delete the restored staging project after verification (§8.2).
- The privacy notice must be published and approved before the enquiry form can collect data; the database trigger requires a privacy-page consent version. Legal wording still needs human sign-off (P7.2).

## 10. Accepted risks

These are accepted for Phase 1 only with the compensating controls shown. Each needs an owner and a review date before launch.

| Risk | Compensating control | Owner |
|---|---|---|
| Development Supabase is in Singapore | Test data only; no production data; staging and production are London | Backend lead |
| In-process enquiry limiter (D-RATE-LIMIT open) | Turnstile, honeypot, email hash window, one API worker, Cloudflare edge limit and origin firewall before launch | Team |
| `postgres` database role if M-2 is accepted rather than fixed | Server-only credential, secret manager, origin/firewall isolation, rotation plan | Backend lead |
| Audit redaction on read only (L-1) | Current callers reviewed; admin read and Sentry redact; future callers must use metadata only | Backend lead |
| Failed staff outbox rows keep links (L-3) | Restricted database access; invite expiry and single-use recovery; no dumping or logging | Backend lead |
| No WAF or third-party penetration test in Phase 1 | Cloudflare managed rules, rate limits and the controls in this review | Team |
| No recovery beyond the daily backup if PITR is not bought | Documented 24-hour RPO and 4-hour RTO; owner accepts | Backend lead |

## 11. Human verifications still required

1. Create the London staging and production projects; run §10.9 and record 27/27 RLS and anon denial.
2. Verify the Data API is off with the publishable key.
3. Verify the private bucket has no anon policy, the public bucket has no write/list policy, both size/MIME limits are set and CORS is configured.
4. Configure Auth (sign-ups off, OTP 3600, password 12, sessions 43200/604800, JWT 3600, ES256, exact redirects, SMTP) and test password reset, confirmation and invite acceptance.
5. Configure daily backups or PITR, copy both buckets, run a production-derived restore to staging and fill §8.3. **No Supabase restore has been tested.**
6. Configure Sentry, the uptime monitor and the alert owner; send a test event and trigger an alert.
7. Decide and implement the least-privilege database role (M-2), or record the acceptance.
8. Resolve the rate-limit contract drift (M-1) and add the Cloudflare edge rule.
9. Fix or accept the storage move/`media_in_use` risks (M-3, M-4) before the first real media upload.
10. Complete the BFF end-to-end flow (P7.3) and legal/content sign-off (P7.2).

## 12. Ticket status

- **P6.4 Backups and restore:** documentation is complete in `docs/deployment.md` §8, but the restore has **not** been tested against a Supabase backup. Do not tick P6.4 until §8.3 has a production-derived row.
- **P6.5 Deployment:** the production runbook is complete in `docs/deployment.md` §10, but no London staging or production deployment exists. Do not tick P6.5 until §10.12 is filled for staging and production.
- **P7.1 Security review:** the review is complete with this document and the proof in §8. It can be ticked once committed; the launch blockers above remain open and are the gates for P7.4.
