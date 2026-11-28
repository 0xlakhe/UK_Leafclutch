# ADR 0001: FastAPI backend

Status: accepted.

Phase 1 uses Python/FastAPI with SQLAlchemy 2.0 async, Pydantic v2, Alembic and uv, backed by PostgreSQL and object storage in Supabase London. This separates the settled server data layer from the frontend and keeps validation, migrations and privileged database access explicit.
