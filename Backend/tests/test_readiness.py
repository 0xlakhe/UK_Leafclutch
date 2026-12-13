"""P0.11: readiness reports the database and uses the contract envelope."""

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.features.health import router as health


async def test_ready_checks_the_database(api) -> None:
    response = await api.client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert response.headers["x-request-id"]


async def test_ready_returns_the_envelope_when_the_database_is_unavailable(
    api, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unavailable(session) -> None:
        raise SQLAlchemyError("connection refused")

    monkeypatch.setattr(health, "check_database", unavailable)

    response = await api.client.get("/health/ready")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "dependency_unavailable"
    assert error["message"] == "A dependency is unavailable. Try again shortly."
    assert error["request_id"] == response.headers["x-request-id"]
    assert "connection refused" not in response.text
