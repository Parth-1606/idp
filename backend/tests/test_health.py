"""Tests for GET /health."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_reports_db_down(monkeypatch) -> None:
    """When MongoDB is unreachable, /health is degraded but still 200."""
    from app.api import health

    async def fake_ping_down() -> bool:
        return False

    monkeypatch.setattr(health, "ping_db", fake_ping_down)

    with TestClient(create_app()) as client:
        res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "degraded"
    assert body["database"] == "down"
    assert body["app"] == "IDP API"


def test_health_reports_db_up(monkeypatch) -> None:
    """When MongoDB answers, /health reports ok."""
    from app.api import health

    async def fake_ping_up() -> bool:
        return True

    monkeypatch.setattr(health, "ping_db", fake_ping_up)

    with TestClient(create_app()) as client:
        res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"


def test_cors_allows_configured_origin() -> None:
    """CORS middleware is installed with origins from settings."""
    with TestClient(create_app()) as client:
        res = client.get(
            "/health",
            headers={"Origin": "http://localhost:5173"},
        )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"
