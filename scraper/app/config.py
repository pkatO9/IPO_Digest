from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings come from environment variables prefixed with SCRAPER_."""

    model_config = SettingsConfigDict(env_prefix="SCRAPER_")

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
