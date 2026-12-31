from unittest.mock import patch

from fastapi.testclient import TestClient


def test_health_ok(client: TestClient) -> None:
    with (
        patch("app.api.v1.health.check_database_health", return_value=True),
        patch("app.api.v1.health.check_redis_health", return_value=True),
    ):
        resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["redis"] == "ok"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"


def test_health_degraded_returns_503(client: TestClient) -> None:
    with (
        patch("app.api.v1.health.check_database_health", return_value=True),
        patch("app.api.v1.health.check_redis_health", return_value=False),
    ):
        resp = client.get("/api/v1/health")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["database"] == "ok"
    assert body["redis"] == "unavailable"
