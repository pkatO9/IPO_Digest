from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings come from environment variables prefixed with SCRAPER_."""

    model_config = SettingsConfigDict(env_prefix="SCRAPER_")

    log_level: str = "INFO"
    # Async SQLAlchemy URL for the ipodigest database
    database_url: str = "postgresql+asyncpg://ipodigest:ipodigest@localhost:5432/ipodigest"


@lru_cache
def get_settings() -> Settings:
    return Settings()
