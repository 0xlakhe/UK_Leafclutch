"""P6.3: Sentry is a safe no-op without a DSN and never sends PII."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Route

from app.core import observability
from app.core.config import Settings
from app.core.middleware import request_context_middleware
from app.features.outbox.delivery import deliver_pending
from tests.enquiry_helpers import create_enquiry, create_outbox, publish_privacy

PRIVATE_TEXT = "A confidential enquiry message."
PRIVATE_NOTE = "A confidential note body."


def test_sentry_is_a_noop_without_a_dsn(monkeypatch) -> None:
    calls: list[dict] = []
    capture_calls: list[dict] = []

    def fake_init(**kwargs) -> None:
        calls.append(kwargs)

    def fake_capture(*args, **kwargs) -> None:
        capture_calls.append({"args": args, "kwargs": kwargs})

    monkeypatch.setattr(observability.sentry_sdk, "init", fake_init)
    monkeypatch.setattr(observability.sentry_sdk, "capture_message", fake_capture)

    settings = Settings(_env_file=None, sentry_dsn="", sentry_environment="test")

    assert observability.init_sentry(settings) is False
    assert calls == []
    assert observability.sentry_is_enabled() is False

    observability.capture_permanent_outbox_failure(
        outbox_id="outbox-id",
        kind="staff_invite",
        error_type="EmailDeliveryError",
    )
    assert capture_calls == []


def test_sentry_initialises_with_dsn_and_disables_pii(monkeypatch) -> None:
    captured: dict = {}

    def fake_init(**kwargs) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(observability.sentry_sdk, "init", fake_init)
    settings = Settings(
        _env_file=None,
        sentry_dsn="https://public@sentry.example/1",
        sentry_environment="staging",
    )

    assert observability.init_sentry(settings) is True

    assert captured["dsn"] == "https://public@sentry.example/1"
    assert captured["environment"] == "staging"
    assert captured["send_default_pii"] is False
    assert captured["max_request_body_size"] == "never"
    assert captured["include_local_variables"] is False
    assert captured["default_integrations"] is False
    assert captured["before_send"] is observability.scrub_event
    assert captured["before_send_transaction"] is observability.scrub_event
    assert captured["before_breadcrumb"] is observability.scrub_breadcrumb
    assert captured["integrations"]


def test_scrub_event_removes_request_pii_and_secrets() -> None:
    event = {
        "request": {
            "url": (
                "https://api.example.org/api/v1/auth/invites/raw-invite-token"
                "?token=query-token&email=visitor%40example.test"
            ),
            "method": "GET",
            "query_string": "token=query-token",
            "data": {"message": PRIVATE_TEXT},
            "headers": {"Authorization": "Bearer header-token"},
            "cookies": {"session": "cookie-value"},
            "env": {"HTTP_COOKIE": "session=cookie-value"},
        },
        "user": {
            "id": "018f0000-0000-7000-8000-000000000001",
            "email": "visitor@example.test",
            "username": "Visitor Name",
            "ip_address": "203.0.113.9",
        },
        "extra": {
            "recipient": "visitor@example.test",
            "token": "extra-token",
            "note_body": PRIVATE_NOTE,
            "enquiry_message": PRIVATE_TEXT,
            "safe": "kept",
            "digest": "a" * 64,
        },
        "logentry": {
            "message": "Delivery failed for visitor@example.test with Bearer log-token"
        },
        "exception": {
            "values": [
                {
                    "type": "RuntimeError",
                    "value": "visitor@example.test failed",
                    "stacktrace": {
                        "frames": [{"filename": "app.py", "vars": {"email": "x@y.test"}}]
                    },
                }
            ]
        },
    }

    clean = observability.scrub_event(event, {})
    rendered = json.dumps(clean)

    for forbidden in (
        "visitor@example.test",
        "raw-invite-token",
        "query-token",
        "header-token",
        "cookie-value",
        "extra-token",
        PRIVATE_TEXT,
        PRIVATE_NOTE,
        "203.0.113.9",
        "log-token",
        "a" * 64,
    ):
        assert forbidden not in rendered

    assert clean["request"]["url"] == (
        "https://api.example.org/api/v1/auth/invites/{token}"
    )
    assert clean["request"]["method"] == "GET"
    assert "data" not in clean["request"]
    assert "headers" not in clean["request"]
    assert "cookies" not in clean["request"]
    assert "query_string" not in clean["request"]
    assert "env" not in clean["request"]
    assert clean["user"] == {"id": "018f0000-0000-7000-8000-000000000001"}
    assert clean["extra"]["safe"] == "kept"
    assert "vars" not in clean["exception"]["values"][0]["stacktrace"]["frames"][0]


def test_scrub_event_keeps_safe_operational_metadata() -> None:
    event = {
        "tags": {"event": "email_delivery_failed", "kind": "staff_invite"},
        "extra": {
            "event": "email_delivery_failed",
            "outbox_id": "018f0000-0000-7000-8000-000000000002",
            "kind": "staff_invite",
            "error_type": "EmailDeliveryError",
            "status_code": 500,
        },
    }

    clean = observability.scrub_event(event, {})

    assert clean["tags"] == {
        "event": "email_delivery_failed",
        "kind": "staff_invite",
    }
    assert clean["extra"]["outbox_id"] == (
        "018f0000-0000-7000-8000-000000000002"
    )
    assert clean["extra"]["error_type"] == "EmailDeliveryError"
    assert clean["extra"]["status_code"] == 500


def test_capture_permanent_outbox_failure_sends_tags_only(monkeypatch) -> None:
    captured: list[dict] = []

    monkeypatch.setattr(observability, "sentry_is_enabled", lambda: True)
    monkeypatch.setattr(
        observability.sentry_sdk,
        "capture_message",
        lambda message, **kwargs: captured.append({"message": message, **kwargs}),
    )

    observability.capture_permanent_outbox_failure(
        outbox_id="018f0000-0000-7000-8000-000000000003",
        kind="staff_invite",
        error_type="EmailDeliveryError",
    )

    [event] = captured
    assert event["level"] == "error"
    assert event["tags"] == {
        "event": "email_delivery_failed",
        "outbox_id": "018f0000-0000-7000-8000-000000000003",
        "kind": "staff_invite",
        "error_type": "EmailDeliveryError",
    }
    assert "visitor@example.test" not in json.dumps(event)


async def test_unhandled_request_error_is_sent_to_sentry(monkeypatch) -> None:
    captured: list[dict] = []

    def fake_capture(exc, **kwargs) -> None:
        captured.append({"exc": exc, **kwargs})

    monkeypatch.setattr("app.core.middleware.capture_exception", fake_capture)

    async def boom(request) -> None:
        raise RuntimeError("runtime detail")

    failing_app = Starlette(routes=[Route("/boom", boom)])
    failing_app.add_middleware(
        BaseHTTPMiddleware, dispatch=request_context_middleware
    )

    async with AsyncClient(
        transport=ASGITransport(app=failing_app), base_url="http://test"
    ) as client:
        response = await client.get("/boom?token=query-secret")

    assert response.status_code == 500
    [event] = captured
    assert isinstance(event["exc"], RuntimeError)
    assert event["request_id"] == response.headers["x-request-id"]


async def test_permanent_outbox_failure_is_reported(monkeypatch, db_session) -> None:
    captured: list[dict] = []

    def fake_capture(**kwargs) -> None:
        captured.append(kwargs)

    monkeypatch.setattr(
        "app.features.outbox.delivery.capture_permanent_outbox_failure", fake_capture
    )

    class FailingSender:
        async def send(self, message) -> None:
            raise RuntimeError("provider detail that must not be sent")

    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session, privacy_version_id=version_id
    )
    outbox_id = await create_outbox(
        db_session, enquiry_id, kind="staff_invite", status="pending"
    )

    report = await deliver_pending(
        db_session,
        FailingSender(),
        now=datetime.now(UTC),
        max_attempts=1,
    )

    assert report.failed == 1
    [event] = captured
    assert event == {
        "outbox_id": str(outbox_id),
        "kind": "staff_invite",
        "error_type": "RuntimeError",
    }
    assert "provider detail" not in json.dumps(event)
