from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration; secrets are supplied by the environment."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = (
        "postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch"
    )
    # No default: TOTP secrets are encrypted at rest and must fail closed
    # when the key has not been provisioned.
    totp_encryption_key: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
