"""Opt-in live provider check; excluded from normal tests and CI."""

import os

import pytest

from app.tools.adzuna import AdzunaClient, AdzunaSearchInput


@pytest.mark.skipif(os.getenv("RUN_LIVE_ADZUNA_SMOKE") != "1", reason="set RUN_LIVE_ADZUNA_SMOKE=1 to call Adzuna")
def test_live_adzuna_smoke() -> None:
    app_id = os.getenv("ADZUNA_APP_ID")
    app_key = os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        pytest.skip("Adzuna credentials are not configured")
    result = AdzunaClient(app_id=app_id, app_key=app_key).search(AdzunaSearchInput(country=os.getenv("ADZUNA_COUNTRY", "in"), query="Data Analyst", results_per_page=1))
    assert result.source == "adzuna"
