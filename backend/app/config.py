from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    poll_interval_seconds: int = 300


@lru_cache
def get_settings() -> Settings:
    return Settings()
