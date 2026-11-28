# Leafclutch UK backend — Phase 1 foundation

FastAPI, SQLAlchemy 2.0 async, Alembic and Pydantic v2. The only implemented HTTP route is `GET /health`; the Phase 1 contract for auth, content, enquiries and admin is in [`docs/api.md`](docs/api.md) and [`docs/openapi.yaml`](docs/openapi.yaml). See [`docs/schema.md`](docs/schema.md) for the full schema, lifecycle, enforcement boundary and Supabase role setup.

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

The default local URL is `postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch`; override `DATABASE_URL` in `.env` for another database. PostgreSQL 15+ is required and the Compose file uses PostgreSQL 16. Tests require a migrated database and roll back their data after each test; do not point them at staging or production.

Check the reversible migrations and model drift with:

```bash
uv run alembic downgrade base
uv run alembic upgrade head
uv run alembic check
```

## Create the first Admin

After migrating, run the script from this `Backend/` directory and enter the password and base32 TOTP secret at the private prompts:

```bash
uv run python -m scripts.create_admin --email admin@example.org --name "Admin name"
```

Passwords are hashed with Argon2id. The TOTP secret is encrypted with Fernet before storage and the script never prints or logs it. Use a unique staff email and a secret provisioned in that user's authenticator; never commit either value.

`TOTP_ENCRYPTION_KEY` must be set before the script runs. Generate a key once per environment and provide it through the environment:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Store the printed value in the hosting secret manager as `TOTP_ENCRYPTION_KEY`; do not commit it or put it in `.env.example`. It is not stored in the database. Existing secrets cannot be decrypted without the key that encrypted them, so back it up with the other production secrets. Rotating it requires decrypting every stored secret with the old key and re-encrypting with the new before switching. A missing or malformed key fails closed with a clear error.

## Layout

- `AGENTS.md`: agent instructions for this backend.
- `GLOSSARY.md`: the domain terms.
- `docs/schema.md`, `docs/adr/`: the schema contract and architecture decisions.
- `docs/api.md`, `docs/openapi.yaml`: the Phase 1 HTTP contract and machine-readable OpenAPI.
- `app/models/`: all 31 SQLAlchemy tables.
- `app/core/crypto.py`: Fernet encryption for the TOTP secret at rest.
- `app/schemas/content.py`: strict section/proof JSONB unions and settings JSON models.
- `app/db/public_reads.py`: canonical approval-aware public project/proof SQL.
- `migrations/versions/`: schema/guards followed by structural identity seeds.
- `tests/`: health, payload validation and real-Postgres invariant proofs.

This backend is tracked in the `UK_Leafclutch` repository under `Backend/`.
