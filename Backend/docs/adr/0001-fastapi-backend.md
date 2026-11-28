# ADR 0001: FastAPI backend

Status: accepted.

Phase 1 uses Python/FastAPI with SQLAlchemy 2.0 async, Pydantic v2, Alembic and uv, backed by PostgreSQL and object storage in Supabase London. This separates the settled server data layer from the frontend and keeps validation, migrations and privileged database access explicit.

The user approved this stack as a deviation from PRD §9's Next.js route handlers and Prisma. No other stack change is approved: Next.js remains the frontend and Supabase remains Postgres, Storage and Auth.
