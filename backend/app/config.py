"""Server-only application configuration."""

from functools import lru_cache

from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration required to run a real research workflow."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    gemini_api_key: SecretStr = Field(min_length=1)
    gemini_model: str = Field(default="gemini-3.8-flash", min_length=1)
    gemini_fallback_model: str = Field(default="gemini-3.6-flash", min_length=1)
    gemini_extraction_max_output_tokens: int = Field(default=1024, gt=0, le=8192)
    gemini_interpretation_max_output_tokens: int = Field(default=2048, gt=0, le=8192)
    gemini_extraction_thinking_level: Literal["low"] = "low"
    gemini_interpretation_thinking_level: Literal["medium"] = "medium"
    adzuna_app_id: SecretStr = Field(min_length=1)
    adzuna_app_key: SecretStr = Field(min_length=1)
    adzuna_country: str = Field(default="in", min_length=2, max_length=2)
    database_url: SecretStr | None = None
    langgraph_strict_msgpack: bool = True
    frontend_origin: AnyHttpUrl
    app_env: str = Field(default="development", min_length=1)
    log_level: str = Field(default="INFO", min_length=1)

    @field_validator("adzuna_country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("gemini_model", "gemini_fallback_model", "app_env", "log_level")
    @classmethod
    def strip_non_secret_values(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("value must not be blank")
        return normalized

    @field_validator("database_url")
    @classmethod
    def require_postgres_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value().strip()
        if not raw:
            return None
        if not raw.startswith(("postgresql://", "postgres://")):
            raise ValueError("database_url must use a PostgreSQL URI")
        return SecretStr(raw)


@lru_cache
def get_settings() -> Settings:
    return Settings()
