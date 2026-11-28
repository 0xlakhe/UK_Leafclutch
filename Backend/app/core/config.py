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

    # Supabase Auth. The service-role key and BFF shared secret stay server-side.
    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    bff_shared_secret: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
