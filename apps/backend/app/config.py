from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "OptiFactory API"
    database_url: str = "postgresql+psycopg://cable_io:change_me_local@localhost:5432/cable_io"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = False
    cors_origins: str = "http://localhost:3000"
    import_storage_dir: Path = Path("var/imports")
    max_upload_bytes: int = 314_572_800
    import_batch_size: int = 5_000

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    openrouter_api_key: str = ""
    openrouter_model: str = "~openai/gpt-luna-latest"

    # Auth / JWT
    jwt_secret_key: str = "change_me_super_secret_key_at_least_32_chars_long"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 8  # 8 horas
    jwt_refresh_token_expire_days: int = 30

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
