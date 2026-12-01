from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration; secrets are supplied by the environment."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_base_url: str = "http://localhost:3000"
    database_url: str = (
        "postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch"
    )
    # Alembic DDL uses the admin/owner URL; the runtime role in DATABASE_URL has
    # no DDL. Falls back to DATABASE_URL when unset, for local Docker and tests.
    migration_database_url: str | None = None

    # Supabase Auth. The secret key and BFF shared secret stay server-side.
    supabase_url: str | None = None
    supabase_secret_key: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    bff_shared_secret: str | None = None

    # Supabase Storage. Public site images and private proof evidence live in
    # separate buckets; the limits are checked on presign and completion.
    supabase_public_bucket: str = "site-media"
    supabase_private_bucket: str = "proof-evidence"
    media_public_max_bytes: int = 10 * 1024 * 1024
    media_private_max_bytes: int = 20 * 1024 * 1024

    # Enquiry anti-spam and email delivery. The fallback address is returned
    # to the visitor when the database or email path is unavailable; it is
    # public by design, unlike the Turnstile and Resend secrets.
    turnstile_secret_key: str | None = None
    enquiry_fallback_email: str | None = None
    enquiry_notify_email: str | None = None
    resend_api_key: str | None = None
    email_from: str | None = None
    email_reply_to: str | None = None

    # Development seed only. Never printed or committed; when unset the seed
    # generates a password and tells the operator to use the reset flow.
    seed_editor_password: str | None = None

    # Publishing calls the private Next.js revalidation route after the
    # published pointer moves. Both values are required for the hook; when
    # either is absent the call is a logged no-op.
    next_revalidate_url: str | None = None
    revalidate_secret: str | None = None

    # Error tracking. An empty DSN makes Sentry a safe no-op; the environment
    # is the Sentry environment name (development, staging or production).
    sentry_dsn: str | None = None
    sentry_environment: str = "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
