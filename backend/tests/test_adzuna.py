from datetime import UTC, datetime

import httpx
import pytest

from app.tools.adzuna import AdzunaAuthenticationError, AdzunaClient, AdzunaSearchInput


def _payload() -> dict:
    return {"count": 1, "results": [{"id": "123", "title": "Data Analyst", "company": {"display_name": "Acme Corp"}, "location": {"display_name": "Bengaluru"}, "description": "Use SQL", "redirect_url": "https://example.com/jobs/123", "created": "2026-01-01T00:00:00Z", "salary_min": 100, "salary_max": 200, "salary_is_predicted": 0, "contract_time": "full_time", "contract_type": "permanent", "category": {"label": "IT Jobs"}}]}


def test_client_normalizes_documented_adzuna_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/api/jobs/in/search/1"
        assert request.url.params["what"] == "Data Analyst"
        assert request.url.params["max_days_old"] == "30"
        return httpx.Response(200, json=_payload())

    client = AdzunaClient(app_id="id", app_key="key", client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = client.search(AdzunaSearchInput(country="in", query="Data Analyst", location="Bengaluru", date_range_days=30))
    assert result.total_results == 1
    assert result.raw_postings[0]["id"] == "123"
    assert result.postings[0].source_job_id == "123"
    assert result.postings[0].salary_is_predicted is False
    assert result.postings[0].posted_at == datetime(2026, 1, 1, tzinfo=UTC)


def test_client_retries_transient_service_failure() -> None:
    status_codes = iter([500, 200])
    client = AdzunaClient(app_id="id", app_key="key", client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(next(status_codes), json=_payload()))), sleeper=lambda _: None)
    assert len(client.search(AdzunaSearchInput(country="in", query="Data Analyst")).postings) == 1


def test_client_does_not_retry_credential_failure() -> None:
    client = AdzunaClient(app_id="id", app_key="key", client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(401))))
    with pytest.raises(AdzunaAuthenticationError):
        client.search(AdzunaSearchInput(country="in", query="Data Analyst"))
