from app.config import Settings
from app.services.llm import GeminiTask, model_for_task


def _settings() -> Settings:
    return Settings(gemini_api_key="key", adzuna_app_id="id", adzuna_app_key="key", database_url="postgresql://user:password@example.com:5432/postgres", frontend_origin="http://localhost:3000")


def test_primary_gemini_configuration_uses_token_efficient_task_defaults() -> None:
    extraction = model_for_task(_settings(), GeminiTask.EXTRACTION)
    interpretation = model_for_task(_settings(), GeminiTask.INTERPRETATION)
    assert extraction.model == "gemini-3.8-flash"
    assert extraction.thinking_level == "low"
    assert extraction.max_output_tokens == 1024
    assert interpretation.thinking_level == "medium"
    assert interpretation.max_output_tokens == 2048


def test_configurable_fallback_model_is_available_without_code_change() -> None:
    fallback = model_for_task(_settings(), GeminiTask.EXTRACTION, use_fallback=True)
    assert fallback.model == "gemini-3.6-flash"
