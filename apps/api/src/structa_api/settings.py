from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    db_connect_timeout_s: int = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
