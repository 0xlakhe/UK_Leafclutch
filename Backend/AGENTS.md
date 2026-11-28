# Backend rules

Repo-wide rules are in `../AGENTS.md`: read that file first. Its skill gate, routing, shared standards and model rule apply here. This file adds backend specifics only.

## Stack and commands

FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, uv and PostgreSQL 15+ (tested with 16). The only implemented HTTP route is `/health`; `docs/api.md` and `docs/openapi.yaml` define the Phase 1 contract.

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

- Custom auth: Argon2id passwords, hashed opaque tokens, TOTP MFA, recovery codes, 12-hour idle and 7-day absolute sessions, and last-Admin protection.
- TOTP secrets are encrypted at rest with Fernet. `TOTP_ENCRYPTION_KEY` comes from the environment or secret manager and must never be logged or committed.
- Set `TOTP_ENCRYPTION_KEY` before running `uv run python -m scripts.create_admin`; a missing key fails closed.
- Never put enquiry contents, note bodies, password hashes, TOTP secrets, tokens or recovery codes in logs, audit `summary` or `changes`, or notification emails.

## Tests

- `pytest` runs against the real PostgreSQL database from `docker compose`; tests roll back their data.
- Every new invariant gets a database or service test. The suite covers pointer ownership, immutable versions, approval gates, legal and product approval, last Admin, category dependencies, enquiry cascade, audit append-only and retention, seed keys and RLS.
- Run `uv run pytest -q` and `uv run alembic check` before reporting backend work.

## Backend-specific routing

The root routing table applies. In this backend:

- Schema, migration or lifecycle change: load `domain-modeling` first, then `tdd` for the constraint test.
- Endpoint, auth, content or enquiry work: load `api-engineer` first; it routes to the specific Postman skill, then use `tdd`.
- Migration, session, MFA or email-retry failure: load `diagnosing-bugs`.
- Secret, TOTP key or environment placement: load `variables`.
