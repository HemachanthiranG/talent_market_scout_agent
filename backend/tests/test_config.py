import pytest
from pydantic import ValidationError

from app.config import Settings


def test_settings_loads_server_only_provider_configuration() -> None:
    settings = Settings(gemini_api_key="gemini-secret", gemini_model="supported-model-id", adzuna_app_id="adzuna-id", adzuna_app_key="adzuna-secret", database_url="postgresql://user:password@example.com:5432/postgres", frontend_origin="http://localhost:3000")
    assert settings.adzuna_country == "in"
    assert settings.gemini_model == "supported-model-id"
    assert settings.gemini_fallback_model == "gemini-3.6-flash"
    assert settings.gemini_api_key.get_secret_value() == "gemini-secret"


def test_settings_rejects_missing_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(gemini_model="supported-model-id", adzuna_app_id="adzuna-id", adzuna_app_key="adzuna-secret", database_url="postgresql://user:password@example.com:5432/postgres", frontend_origin="http://localhost:3000")


def test_settings_rejects_non_postgres_database_url() -> None:
    with pytest.raises(ValidationError, match="PostgreSQL URI"):
        Settings(gemini_api_key="gemini-secret", gemini_model="supported-model-id", adzuna_app_id="adzuna-id", adzuna_app_key="adzuna-secret", database_url="https://example.com", frontend_origin="http://localhost:3000")
