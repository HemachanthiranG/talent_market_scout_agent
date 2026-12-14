from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint_is_non_sensitive_liveness_check() -> None:
    response = TestClient(create_app()).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "talent-market-scout-api"}


def test_cors_is_not_open_when_no_frontend_origin_is_configured(monkeypatch) -> None:
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    response = TestClient(create_app()).options("/api/health", headers={"Origin": "https://untrusted.example", "Access-Control-Request-Method": "GET"})
    assert response.headers.get("access-control-allow-origin") is None
