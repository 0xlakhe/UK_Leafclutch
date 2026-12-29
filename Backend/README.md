# Leafclutch UK backend — Phase 1 foundation

FastAPI, SQLAlchemy 2.0 async, Alembic and Pydantic v2. The backend slices through P6.3b are implemented: Supabase ES256/JWKS bearer verification, the auth and admin user endpoints, published-only public content, `POST /api/v1/public/enquiries`, the Admin enquiry, content, media, project, proof, approval, product and dashboard endpoints, the Admin audit read, the Resend outbox and retention workers, and Sentry error tracking. Follow-ups B1, B2, B4, P1, P3, P4 and P5 are also implemented. The P6.4/P6.5 operations and backup runbook and the P7.1 security review are in place; their launch blockers are open. The contract is in [`docs/api.md`](docs/api.md) and [`docs/openapi.yaml`](docs/openapi.yaml); `GET /health` and `GET /health/ready` are the operational routes. Supabase Auth is the staff identity provider; the Next.js BFF owns sign-in, TOTP, reset and its own HttpOnly session cookie, and FastAPI verifies Bearer JWTs. See [`docs/schema.md`](docs/schema.md) for the schema contract, [`docs/deployment.md`](docs/deployment.md) for the self-hosted FastAPI and Supabase runbook, and [`docs/security-review.md`](docs/security-review.md) for the security findings and launch blockers.

Approved stack deviation: FastAPI with SQLAlchemy and Alembic replaces PRD §9's Next.js route handlers and Prisma. No other stack change is approved; Next.js remains the frontend and Supabase remains Postgres, Storage and Auth.

## Documentation

Start at [`docs/README.md`](docs/README.md) for the documentation home, current status and audience-based reading paths. The comprehensive guide is [`docs/backend.md`](docs/backend.md); the wire contract is [`docs/openapi.yaml`](docs/openapi.yaml) with the narrative contract in [`docs/api.md`](docs/api.md).

## Local setup

Requirements: uv, Docker with Compose, and Python 3.13 or newer.

Run these from this `Backend/` directory:

```bash
cp .env.example .env
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run pytest -q
uv run uvicorn app.main:app --reload
```

The default local URL is `postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch`; override `DATABASE_URL` in `.env` for another database. In deployed environments `DATABASE_URL` is the least-privilege `leafclutch_api` runtime role and `MIGRATION_DATABASE_URL` is the `postgres`/owner role used only by Alembic; see `docs/schema.md` and `docs/deployment.md` §4.1. PostgreSQL 15+ is required and the Compose file uses PostgreSQL 16. Tests override the database and Supabase settings: they use `LEAFCLUTCH_TEST_DATABASE_URL` when set and otherwise `localhost:5432`, refuse any non-local host, inject a locally generated ES256 keypair and a fake Supabase Admin API, and roll their data back after each test. Never point them at Supabase, staging or production.

Local Docker creates a minimal `auth.users` stub because Supabase owns that table in deployed environments. A new volume loads [`docker/init/01-supabase-auth-stub.sql`](docker/init/01-supabase-auth-stub.sql) automatically. On an existing volume run:

```bash
./scripts/bootstrap_local_auth_stub.sh
```

The stub is never applied to Supabase. Check the reversible migrations and model drift with:

```bash
uv run alembic downgrade base
uv run alembic upgrade head
uv run alembic check
```

There are seven revisions: initial schema and guards, structural seeds, the Supabase Auth profile rewrite, the media-reference guard, the session-revocation function, the follow-up admin list indexes and the product version author; the head is `334652d7d6c9`. Never edit an applied revision.

### Local demo seed

With the Docker database migrated and the local `auth.users` stub present, fill it with the repeatable sample dataset without touching the hosted development Supabase project:

```bash
uv run python -m scripts.seed_dev --local --yes
# Remove the seed content and restore the fixed pointers it replaced:
uv run python -m scripts.seed_dev --local --reset --yes
```

`--local` ignores `.env`, accepts only a local PostgreSQL host (`localhost`, `127.0.0.1` or `::1`), refuses any `APP_ENV` other than `development`, and strips Supabase, email, revalidation and other provider settings before writing. It creates local `auth.users`/`public.users` stub profiles when needed (`seed.admin@leafclutch.test` and `seed.editor@leafclutch.test`) and writes sample images and PDFs under `Backend/.seed-media/` (gitignored). It never calls Supabase Auth or Storage. Optional shell overrides, not `.env` entries, are `LEAFCLUTCH_LOCAL_SEED_DATABASE_URL` and `LEAFCLUTCH_LOCAL_SEED_MEDIA_DIR`. Stub profiles have no passwords and cannot sign in; the API still resolves Media through Supabase Storage rather than `.seed-media/`, so the local seed is for database and public text content, not admin sign-in or Storage-backed media rendering. The hosted development-project seed still runs without `--local`; see [`docs/backend.md`](docs/backend.md) §12 for both workflows and the full dataset.

## Create the first Admin

Supabase Auth owns the password. Set `SUPABASE_URL` and `SUPABASE_SECRET_KEY`, then run the script from this `Backend/` directory. It prompts for the password twice, requires at least 12 characters, creates a confirmed Supabase user and inserts the `public.users` profile with role `Admin`:

```bash
uv run python -m scripts.create_admin --email admin@example.org --name "Admin name"
```

The script never handles TOTP secrets. Enrol TOTP through the BFF at first sign-in; FastAPI requires `aal2` for admin operations. The backend never stores password hashes or MFA secrets.

Staff invites are app-managed for seven days: an Admin creates the invite, FastAPI stores a hashed token and queues the email in `email_outbox`, and acceptance calls the Supabase Admin API to create the confirmed user with the invite's name and role. Supabase's own invite email is not used; `mailer_otp_exp` stays at one hour for password reset. Public sign-ups are disabled in Supabase.

## Background workers

The API never sends email inside a request. The enquiry and the two outbox rows commit together; the worker sends afterwards with `FOR UPDATE SKIP LOCKED` and exponential backoff. Run it as a separate process from `Backend/`:

```bash
uv run python -m app.workers.email_worker --interval 15
# or one pass from cron:
uv run python -m app.workers.email_worker --once
```

The daily retention job hard-deletes enquiries older than 24 months, audit rows older than 12 months under the transaction-local retention exception, and delivered staff invite/password-reset links after 24 hours:

```bash
uv run python -m app.workers.retention --once
```

The API, email worker and retention job use `DATABASE_URL` (the `leafclutch_api` runtime role); migrations use `MIGRATION_DATABASE_URL` (the admin/owner role), falling back to `DATABASE_URL` when it is unset. The email worker also needs `RESEND_API_KEY` and `EMAIL_FROM`. `SENTRY_DSN` is optional: when it is empty, error tracking is a safe no-op; when set, `SENTRY_ENVIRONMENT` labels the environment. Tests inject fake senders and never call Resend, Turnstile, Sentry or Supabase. Phase 1 rate limiting is Cloudflare edge rules plus exactly one API worker; the enquiry limiter is in-process and therefore per worker, so do not scale the API out without a durable store and a contract change.

## Layout

- `AGENTS.md`: agent instructions for this backend.
- `GLOSSARY.md`: the domain terms.
- `docs/schema.md`, `docs/adr/`: the schema contract and architecture decisions.
- `docs/api.md`, `docs/openapi.yaml`: the Phase 1 HTTP contract and machine-readable OpenAPI.
- `docs/deployment.md`: the self-hosted FastAPI, Supabase, backup/restore and production launch runbook.
- `docs/security-review.md`: the Phase 1 security review, findings, launch blockers and accepted risks.
- `docs/research/supabase-auth.md`: the researched Supabase Auth behaviour behind ADR 0007.
- `app/features/`: feature packages. Each package owns its router, Pydantic schemas, use cases and focused query/adapter modules; `content/collections/` holds one adapter per collection.
- `app/adapters/`: external provider adapters shared across features (Supabase Admin).
- `app/core/`, `app/db/`: cross-cutting configuration, errors, security, pagination, time, shared response contracts, sessions and public-read SQL.
- `app/db/models/`: all 27 SQLAlchemy tables; `app/db/models/supabase_auth.py` is a metadata-only stub for Supabase's `auth.users`.
- `migrations/versions/`: schema/guards, structural identity seeds and the Supabase Auth profile rewrite.
- `tests/`: health, payload validation, auth (JWKS verifier, session, audit, invites), the Admin audit read, retention, Sentry redaction and real-Postgres invariant proofs.

This backend is tracked in the `UK_Leafclutch` repository under `Backend/`.
