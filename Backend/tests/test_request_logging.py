"""P0.10: one safe completion line per request, no bodies, queries or secrets."""

import logging

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Route

from app.core.middleware import request_context_middleware
from app.main import app

LOGGER = "app.core.middleware"


def completion_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == LOGGER
        and getattr(record, "event", None) == "request_completed"
    ]


def error_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == LOGGER
        and getattr(record, "event", None) == "unhandled_request_error"
    ]


async def test_completion_line_has_structured_fields_without_query(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(
            "/health?email=alice@example.org&token=query-secret"
        )

    assert response.status_code == 200
    [record] = completion_records(caplog)
    assert record.request_id == response.headers["x-request-id"]
    assert record.method == "GET"
    assert record.path == "/health"
    assert record.status_code == 200
    assert isinstance(record.duration_ms, (int, float))
    assert record.duration_ms >= 0
    assert "alice@example.org" not in caplog.text
    assert "query-secret" not in caplog.text


async def test_completion_line_omits_body_and_headers(caplog) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)
    body_secret = "invite-token-in-body"
    header_secret = "bearer-token-in-header"

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/auth/invites/accept",
            json={"token": body_secret},
            headers={"Authorization": f"Bearer {header_secret}"},
        )

    assert response.status_code == 422
    [record] = completion_records(caplog)
    assert record.path == "/api/v1/auth/invites/accept"
    assert record.status_code == 422
    assert body_secret not in caplog.text
    assert header_secret not in caplog.text
    assert "Authorization" not in caplog.text


async def test_invite_token_in_the_path_is_redacted(api, caplog) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)
    token = "raw-invite-token-that-must-not-be-logged"

    response = await api.client.get(f"/api/v1/auth/invites/{token}")

    assert response.status_code == 404
    [record] = completion_records(caplog)
    assert record.path == "/api/v1/auth/invites/{token}"
    assert token not in caplog.text


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/auth/invites/raw-invite-token/",
        "/api/v1/auth/invites/raw-invite-token/extra",
        "/api/v1/auth/invites/raw-invite-token/extra/more",
    ],
)
async def test_malformed_invite_token_paths_are_redacted(
    api, caplog: pytest.LogCaptureFixture, path: str
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)
    token = "raw-invite-token"

    response = await api.client.get(path, follow_redirects=False)

    assert response.status_code in {307, 404}
    [record] = completion_records(caplog)
    assert record.path == "/api/v1/auth/invites/{token}"
    assert token not in caplog.text


async def test_unhandled_error_logs_request_id_and_exception_type_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)

    async def boom(request) -> None:
        raise RuntimeError("runtime detail that must not be logged")

    failing_app = Starlette(routes=[Route("/boom", boom)])
    failing_app.add_middleware(BaseHTTPMiddleware, dispatch=request_context_middleware)

    async with AsyncClient(
        transport=ASGITransport(app=failing_app), base_url="http://test"
    ) as client:
        response = await client.get("/boom?token=query-secret")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    request_id = response.headers["x-request-id"]
    assert error["request_id"] == request_id

    [record] = error_records(caplog)
    assert record.request_id == request_id
    assert record.exception_type == "RuntimeError"
    assert "runtime detail that must not be logged" not in caplog.text
    assert "alice@example.org" not in caplog.text
    assert "query-secret" not in caplog.text

    [completion] = completion_records(caplog)
    assert completion.request_id == request_id
    assert completion.status_code == 500
