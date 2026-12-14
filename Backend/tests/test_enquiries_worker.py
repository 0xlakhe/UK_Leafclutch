"""Outbox templates, the Resend adapter and the delivery worker."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text

from app.db.ids import uuid7
from app.db.models import Enquiry
from app.features.enquiries.turnstile import (
    CloudflareTurnstileVerifier,
    TurnstileUnavailable,
)
from app.features.outbox.delivery import deliver_pending
from app.features.outbox.sender import (
    EmailDeliveryError,
    EmailMessage,
    ResendEmailSender,
)
from app.features.outbox.templates import (
    render_internal_alert,
    render_visitor_confirmation,
)
from tests.enquiry_helpers import (
    create_enquiry,
    create_outbox,
    publish_privacy,
)


class FakeSender:
    def __init__(self, *, failures: int = 0) -> None:
        self.messages: list[EmailMessage] = []
        self.failures = failures
        self.error: Exception | None = None

    async def send(self, message: EmailMessage) -> None:
        if self.error is not None:
            raise self.error
        if self.failures > 0:
            self.failures -= 1
            raise EmailDeliveryError("resend_status_500")
        self.messages.append(message)


def sample_enquiry() -> Enquiry:
    enquiry = Enquiry(
        id=uuid7(),
        name="Alex Example",
        email="alex@example.co.uk",
        company="Example Ltd",
        service_label="Web development",
        message="A confidential project description.",
        source_page="/contact",
        consent_notice_version_id=uuid7(),
        consent_notice_version_label="Version 1",
        status="New",
    )
    return enquiry


def test_visitor_confirmation_is_a_template_without_marketing() -> None:
    rendered = render_visitor_confirmation(sample_enquiry())

    assert "Alex Example" in rendered.text
    assert "Thank you" in rendered.text
    assert "Web development" in rendered.text
    assert "A confidential project description." not in rendered.text
    assert "marketing" not in rendered.text.lower()
    assert "unsubscribe" not in rendered.text.lower()
    assert rendered.html is not None
    assert "Alex Example" in rendered.html


def test_internal_alert_omits_the_full_message() -> None:
    rendered = render_internal_alert(
        sample_enquiry(), admin_url="https://example.test/admin/enquiries/1"
    )

    assert "Alex Example" in rendered.text
    assert "Web development" in rendered.text
    assert "https://example.test/admin/enquiries/1" in rendered.text
    assert "A confidential project description." not in rendered.text
    assert "A confidential project description." not in (rendered.html or "")
    assert "alex@example.co.uk" not in rendered.text
    assert "alex@example.co.uk" not in (rendered.html or "")


async def test_worker_sends_and_marks_rows_sent_once(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session, privacy_version_id=version_id, message="Private text."
    )
    first = await create_outbox(db_session, enquiry_id)
    second = await create_outbox(db_session, enquiry_id, kind="enquiry_internal_alert")
    sender = FakeSender()
    now = datetime.now(UTC)

    report = await deliver_pending(db_session, sender, now=now)

    assert report.claimed == 2
    assert report.sent == 2
    assert report.failed == 0
    assert len(sender.messages) == 2
    rows = (
        await db_session.execute(
            text(
                "SELECT status, attempts, sent_at, next_attempt_at, last_error "
                "FROM email_outbox WHERE id IN (:first, :second) ORDER BY id"
            ),
            {"first": first, "second": second},
        )
    ).all()
    assert all(row.status == "sent" for row in rows)
    assert all(row.attempts == 1 for row in rows)
    assert all(row.sent_at is not None for row in rows)
    assert all(row.next_attempt_at is None for row in rows)
    assert all(row.last_error is None for row in rows)

    second_pass = await deliver_pending(db_session, sender, now=now + timedelta(minutes=5))
    assert second_pass.claimed == 0
    assert len(sender.messages) == 2


async def test_failed_delivery_backs_off_and_retries(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(db_session, privacy_version_id=version_id)
    outbox_id = await create_outbox(db_session, enquiry_id, next_attempt_at=None)
    sender = FakeSender(failures=1)
    now = datetime.now(UTC)

    first = await deliver_pending(db_session, sender, now=now)

    assert first.claimed == 1
    assert first.retrying == 1
    assert sender.messages == []
    row = (
        await db_session.execute(
            text(
                "SELECT status, attempts, next_attempt_at, last_error "
                "FROM email_outbox WHERE id = :id"
            ),
            {"id": outbox_id},
        )
    ).one()
    assert row.status == "pending"
    assert row.attempts == 1
    assert row.next_attempt_at == now + timedelta(seconds=60)
    assert row.last_error == "resend_status_500"

    too_soon = await deliver_pending(db_session, sender, now=now + timedelta(seconds=30))
    assert too_soon.claimed == 0

    second = await deliver_pending(
        db_session, sender, now=now + timedelta(seconds=61)
    )
    assert second.sent == 1
    row = (
        await db_session.execute(
            text("SELECT status, attempts, last_error FROM email_outbox WHERE id = :id"),
            {"id": outbox_id},
        )
    ).one()
    assert row.status == "sent"
    assert row.attempts == 2
    assert row.last_error is None


async def test_worker_marks_permanent_failure_after_max_attempts(
    api, db_session, caplog
) -> None:
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        email="private.person@example.test",
        message="A confidential project description.",
    )
    outbox_id = await create_outbox(db_session, enquiry_id)
    sender = FakeSender()
    sender.error = EmailDeliveryError("resend_status_503")
    now = datetime.now(UTC)
    caplog.set_level(logging.DEBUG)

    report = await deliver_pending(db_session, sender, now=now, max_attempts=1)

    assert report.failed == 1
    row = (
        await db_session.execute(
            text(
                "SELECT status, attempts, next_attempt_at, last_error "
                "FROM email_outbox WHERE id = :id"
            ),
            {"id": outbox_id},
        )
    ).one()
    assert row.status == "failed"
    assert row.attempts == 1
    assert row.next_attempt_at is None
    assert row.last_error == "resend_status_503"

    captured = "\n".join(record.getMessage() for record in caplog.records)
    assert "private.person@example.test" not in captured
    assert "A confidential project description." not in captured


async def test_a_stale_processing_lease_is_reclaimed(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(db_session, privacy_version_id=version_id)
    now = datetime.now(UTC)
    outbox_id = await create_outbox(
        db_session,
        enquiry_id,
        status="processing",
        attempts=1,
        next_attempt_at=now - timedelta(minutes=1),
    )
    sender = FakeSender()

    report = await deliver_pending(db_session, sender, now=now)

    assert report.sent == 1
    assert (
        await db_session.scalar(
            text("SELECT status FROM email_outbox WHERE id = :id"),
            {"id": outbox_id},
        )
        == "sent"
    )


async def test_resend_adapter_uses_the_http_contract() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(202, json={"id": "message-id"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sender = ResendEmailSender(
        api_key="re_test_key",
        from_email="Leafclutch <no-reply@example.test>",
        client=client,
    )

    await sender.send(
        EmailMessage(
            to="visitor@example.test",
            subject="Subject",
            text="Body",
            html="<p>Body</p>",
            reply_to="hello@example.test",
        )
    )
    await client.aclose()

    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://api.resend.com/emails"
    assert request.headers["Authorization"] == "Bearer re_test_key"
    payload = __import__("json").loads(request.content)
    assert payload["to"] == ["visitor@example.test"]
    assert payload["from"] == "Leafclutch <no-reply@example.test>"
    assert payload["reply_to"] == "hello@example.test"


async def test_resend_adapter_raises_a_safe_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "provider detail"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sender = ResendEmailSender(
        api_key="re_test_key",
        from_email="Leafclutch <no-reply@example.test>",
        client=client,
    )

    with pytest.raises(EmailDeliveryError) as raised:
        await sender.send(
            EmailMessage(
                to="visitor@example.test",
                subject="Subject",
                text="Body",
                html=None,
                reply_to=None,
            )
        )
    await client.aclose()

    assert "provider detail" not in str(raised.value)
    assert "resend_status_500" in str(raised.value)


async def test_turnstile_adapter_verifies_with_cloudflare() -> None:
    requests: list[httpx.Request] = []
    successes = [True, False]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"success": successes.pop(0)})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = CloudflareTurnstileVerifier(secret_key="test-secret", client=client)

    assert await verifier.verify("token-value", "203.0.113.10") is True
    assert await verifier.verify("stale-token") is False
    await client.aclose()

    assert len(requests) == 2
    body = requests[0].content.decode()
    assert "secret=test-secret" in body
    assert "response=token-value" in body
    assert "remoteip=203.0.113.10" in body


async def test_turnstile_adapter_reports_an_outage() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(500))
    )
    verifier = CloudflareTurnstileVerifier(secret_key="test-secret", client=client)

    with pytest.raises(TurnstileUnavailable):
        await verifier.verify("token-value")
    await client.aclose()


@pytest.mark.parametrize(
    ("status_code", "error_code"),
    [
        (200, "invalid-input-response"),
        (200, "timeout-or-duplicate"),
        (200, "missing-input-response"),
        (400, "invalid-input-response"),
    ],
)
async def test_turnstile_adapter_treats_token_errors_as_client_failures(
    status_code: int, error_code: str
) -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                status_code,
                json={"success": False, "error-codes": [error_code]},
            )
        )
    )
    verifier = CloudflareTurnstileVerifier(secret_key="test-secret", client=client)

    assert await verifier.verify("stale-token") is False
    await client.aclose()


@pytest.mark.parametrize(
    ("status_code", "payload"),
    [
        (400, {"success": False, "error-codes": ["invalid-input-secret"]}),
        (400, {"success": False, "error-codes": ["missing-input-secret"]}),
        (400, {"success": False, "error-codes": ["bad-request"]}),
        (200, {"success": False, "error-codes": ["internal-error"]}),
        (500, {"success": False}),
        (503, {"success": True}),
    ],
)
async def test_turnstile_adapter_fails_closed_on_configuration_and_outages(
    status_code: int, payload: dict
) -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(status_code, json=payload)
        )
    )
    verifier = CloudflareTurnstileVerifier(secret_key="test-secret", client=client)

    with pytest.raises(TurnstileUnavailable):
        await verifier.verify("token-value")
    await client.aclose()


@pytest.mark.parametrize("payload", [[], "ok", 7, None])
async def test_turnstile_adapter_rejects_a_non_object_response(payload) -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=payload)
        )
    )
    verifier = CloudflareTurnstileVerifier(secret_key="test-secret", client=client)

    with pytest.raises(TurnstileUnavailable):
        await verifier.verify("token-value")
    await client.aclose()
