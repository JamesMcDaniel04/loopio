from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./loopforge.db"
    redis_url: str = "redis://localhost:6379/0"
    celery_always_eager: bool = False
    credential_master_key: str = "local-development-key-change-before-production"
    together_base_model: str = "Qwen/Qwen3.5-4B"
    openai_embedding_model: str = "text-embedding-3-small"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
