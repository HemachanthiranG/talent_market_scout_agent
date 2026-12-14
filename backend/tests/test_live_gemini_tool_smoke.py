"""Opt-in real Gemini-to-Adzuna tool-call smoke test; never enabled in CI."""

import os

import pytest
from pydantic import SecretStr

from app.tools.adzuna import AdzunaClient
from app.tools.job_search import build_gemini_model, make_job_search_tool, run_model_directed_job_search


@pytest.mark.skipif(os.getenv("RUN_LIVE_PROVIDER_SMOKE") != "1", reason="set RUN_LIVE_PROVIDER_SMOKE=1 to call Gemini and Adzuna")
def test_live_gemini_to_adzuna_tool_call() -> None:
    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL")
    app_id = os.getenv("ADZUNA_APP_ID")
    app_key = os.getenv("ADZUNA_APP_KEY")
    if not all((gemini_key, gemini_model, app_id, app_key)):
        pytest.skip("live provider credentials are not configured")
    tool = make_job_search_tool(AdzunaClient(app_id=app_id, app_key=app_key))
    calls, _ = run_model_directed_job_search(
        model=build_gemini_model(model=gemini_model, api_key=SecretStr(gemini_key)),
        tool=tool,
        research_instruction="Retrieve one page of Data Analyst jobs in Bengaluru, India.",
        max_tool_calls=1,
    )
    assert calls[0]["name"] == "search_job_postings"
