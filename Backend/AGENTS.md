# Backend rules

Repo-wide rules are shared with the rest of the workspace and are not committed in this backend-only branch. In short: load the matching skill before a task and name it in one line; write British English; invent no prices, client names, logos, figures, testimonials or certifications; keep secrets in the environment or a secret manager, never in the repository, browser code or logs; commit locally and do not push, merge, rebase or rewrite history without the owner's word. This file adds backend specifics only.

## Stack and commands

Phase 1 is implemented. FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, uv and PostgreSQL 15+ (tested with 16). `docs/openapi.yaml` is the machine-readable contract; `docs/api.md` explains it.

Run from this `Backend/` directory:

- `uv sync`
- `docker compose up -d db`
- `uv run alembic upgrade head`
- `uv run pytest -q`
- `uv run alembic check`
- `uv run uvicorn app.main:app --reload`

## Schema contract

- `docs/schema.md` is authoritative for tables, lifecycle, public reads, enforcement boundaries and Supabase/RLS setup.
- `docs/api.md` explains the Phase 1 HTTP contract; `docs/openapi.yaml` is the machine-readable spec. Keep both valid and in step when an endpoint changes.
- `docs/adr/` holds architecture decisions; `GLOSSARY.md` holds domain terms.
- Schema changes need an Alembic revision, an updated `docs/schema.md` or ADR where behaviour changes, and a clean `uv run alembic check`.
- Never edit an applied migration; add a new revision.
- Keep the database guards intact: pointer foreign keys, immutable version rows, approval gates, category dependency checks, append-only audit and deny-by-default RLS. The service layer must not bypass them.
- Public reads return published content only. Project and proof approvals must be active and unexpired; soft-deleted content stays out; enquiries are hard-deleted at 24 months.

## Auth and secrets

- Supabase Auth is the identity provider: bcrypt passwords, TOTP factors, email confirmation and sessions. The Next.js BFF owns sign-in, TOTP, reset and HttpOnly cookies; FastAPI verifies Bearer JWTs through JWKS and loads `public.users` by `sub`. Never build a FastAPI login, session-cookie, CSRF, MFA-verify or password-reset endpoint.
- Roles live only in `public.users.role` (Admin/Editor); never in `user_metadata`. Admin operations require `aal2`; every admin operation carries `x-requires-mfa: true` in the contract.
- The profile id is `auth.users.id` with `ON DELETE RESTRICT`. Disable staff; never delete them. The last active Admin cannot be disabled or demoted.
- Invites are app-managed for seven days in `public.invites` and sent through the Resend outbox; do not use Supabase invite emails and keep `mailer_otp_exp` at one hour.
- The 12-hour idle boundary is enforced by Supabase settings and by `users.last_seen_at` in FastAPI, which returns `401 session_idle` when it is absent or older than 12 hours. `/auth/session` initialises it on first sign-in. The configured 7-day Supabase timebox is effective at refresh plus up to one JWT lifetime; it is not a hard cut-off.
- `SUPABASE_SECRET_KEY`, `BFF_SHARED_SECRET` and `DATABASE_URL` come from the environment or secret manager and must never be logged, committed or exposed to the browser. The backend stores no password hashes or credential material.
- Never put enquiry contents, note bodies, raw email addresses, passwords, TOTP secrets, tokens or recovery codes in logs, audit `summary` or `changes`, or notification emails. Failed sign-ins use a SHA-256 email hash.

## Tests

- `pytest` runs against the real PostgreSQL database from `docker compose`; tests roll back their data.
- Every new invariant gets a database or service test. The suite covers pointer ownership, immutable versions, approval gates, legal and product approval, last Admin, Supabase profile ownership, invite expiry, category dependencies, enquiry cascade, audit append-only and retention, seed keys and RLS.
- Run `uv run pytest -q` and `uv run alembic check` before reporting backend work. Tests use the local Docker `auth.users` stub; never point them at Supabase.

## Backend-specific routing

The root routing table applies. In this backend:

- Schema, migration or lifecycle change: load `domain-modeling` first, then `tdd` for the constraint test.
- Endpoint, auth, content or enquiry work: load `api-engineer` first; it routes to the specific Postman skill, then use `tdd`.
- Migration, session, MFA or email-retry failure: load `diagnosing-bugs`.
- Secret, Supabase key or environment placement: load `variables`.
