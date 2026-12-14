"""Public enquiry submission: validation, anti-spam, consent and storage."""

from __future__ import annotations

import logging
from uuid import uuid4

from sqlalchemy import text

from tests.enquiry_helpers import (
    FALLBACK_EMAIL,
    NOTIFY_EMAIL,
    enquiry_payload,
    publish_privacy,
    publish_service,
)

BASE = "/api/v1/public/enquiries"


async def outbox_rows(db_session) -> list[dict]:
    rows = (
        await db_session.execute(
            text(
                "SELECT kind, recipient, reply_to, subject, text_body, html_body, "
                "status, attempts, sent_at, template_data::text AS template_data, "
                "enquiry_id FROM email_outbox ORDER BY kind"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


async def test_submission_stores_the_enquiry_and_queues_both_emails(
    api, db_session
) -> None:
    version_id = await publish_privacy(db_session)

    response = await api.client.post(
        BASE, json=enquiry_payload(version_id, message="We need a new website.")
    )

    assert response.status_code == 201
    assert response.json() == {"status": "received"}

    row = (
        await db_session.execute(
            text(
                "SELECT name, email, company, service_id, service_label, message, "
                "source_page, consent_notice_version_id, "
                "consent_notice_version_label, status, first_replied_at "
                "FROM enquiries"
            )
        )
    ).one()
    assert row.name == "Alex Example"
    assert row.email == "alex@example.co.uk"
    assert row.company == "Example Ltd"
    assert row.service_id is None
    assert row.service_label == "Not sure"
    assert row.message == "We need a new website."
    assert row.source_page == "/"
    assert row.consent_notice_version_id == version_id
    assert row.consent_notice_version_label == "Version 1"
    assert row.status == "New"
    assert row.first_replied_at is None

    rows = await outbox_rows(db_session)
    assert {row["kind"] for row in rows} == {
        "enquiry_confirmation",
        "enquiry_internal_alert",
    }
    assert all(row["status"] == "pending" for row in rows)
    assert all(row["attempts"] == 0 for row in rows)
    assert all(row["sent_at"] is None for row in rows)
    confirmation = next(r for r in rows if r["kind"] == "enquiry_confirmation")
    internal = next(r for r in rows if r["kind"] == "enquiry_internal_alert")
    assert confirmation["recipient"] == "alex@example.co.uk"
    assert internal["recipient"] == NOTIFY_EMAIL
    assert internal["reply_to"] == "alex@example.co.uk"
    assert "We need a new website." not in internal["text_body"]
    assert "We need a new website." not in (internal["html_body"] or "")
    assert str(row.service_label) in internal["text_body"]


async def test_submission_accepts_a_normal_unicode_name(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    name = "Zoë Łukaszczyk 李"

    response = await api.client.post(BASE, json=enquiry_payload(version_id, name=name))

    assert response.status_code == 201
    assert await db_session.scalar(text("SELECT name FROM enquiries")) == name
    internal = next(
        row
        for row in await outbox_rows(db_session)
        if row["kind"] == "enquiry_internal_alert"
    )
    assert name in internal["subject"]
    assert f"Name: {name}" in internal["text_body"]


async def test_submission_uses_the_published_service_snapshot(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    service_id = await publish_service(db_session, title="Web development")

    response = await api.client.post(
        BASE, json=enquiry_payload(version_id, service_id=str(service_id))
    )

    assert response.status_code == 201
    service_label = await db_session.scalar(
        text("SELECT service_label FROM enquiries")
    )
    assert service_label == "Web development"


async def test_submission_rejects_an_unpublished_service(api, db_session) -> None:
    version_id = await publish_privacy(db_session)

    response = await api.client.post(
        BASE, json=enquiry_payload(version_id, service_id=str(uuid4()))
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "service_id" in response.json()["error"]["fields"]
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0


async def test_submission_validates_the_required_fields(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    valid = enquiry_payload(version_id)

    cases = [
        {"name": ""},
        {"name": "   "},
        {"name": "Alex\x00Example"},
        {"name": "Alex\r\nBcc: someone@example.test"},
        {"name": "Alex\tExample"},
        {"email": "not-an-email"},
        {"email": ""},
        {"message": ""},
        {"message": "   "},
        {"consent": False},
        {"consent_notice_version_id": None},
        {"source_page": None},
        {"turnstile_token": None},
    ]
    for override in cases:
        payload = dict(valid)
        payload.update(override)
        response = await api.client.post(BASE, json=payload)
        assert response.status_code == 422, override
        assert response.json()["error"]["code"] == "validation_error", override

    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0


async def test_stale_consent_version_returns_the_current_one(
    api, db_session
) -> None:
    old_version = await publish_privacy(db_session, version_number=1)
    current_version = await publish_privacy(db_session, version_number=2)

    response = await api.client.post(BASE, json=enquiry_payload(old_version))

    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "privacy_notice_changed"
    assert body["details"]["current_version_id"] == str(current_version)
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0


async def test_missing_privacy_notice_blocks_submission(api, db_session) -> None:
    response = await api.client.post(BASE, json=enquiry_payload(uuid4()))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "privacy_unavailable"
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0


async def test_honeypot_returns_generic_success_without_storage(
    api, db_session
) -> None:
    version_id = await publish_privacy(db_session)

    response = await api.client.post(
        BASE,
        json=enquiry_payload(
            version_id, honeypot="bot-filled", turnstile_token="bad-token"
        ),
    )

    assert response.status_code == 201
    assert response.json() == {"status": "received"}
    assert api.turnstile.calls == []
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0


async def test_turnstile_failure_is_rejected(api, db_session) -> None:
    version_id = await publish_privacy(db_session)

    response = await api.client.post(
        BASE, json=enquiry_payload(version_id, turnstile_token="bad-token")
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "turnstile_failed"
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert api.turnstile.calls == [("bad-token", "127.0.0.1")]


async def test_turnstile_outage_returns_the_direct_email_fallback(
    api, db_session
) -> None:
    version_id = await publish_privacy(db_session)
    api.turnstile.unavailable = True

    response = await api.client.post(BASE, json=enquiry_payload(version_id))

    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "dependency_unavailable"
    assert body["details"]["fallback_email"] == FALLBACK_EMAIL
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0


async def test_turnstile_non_object_response_uses_the_documented_fallback(
    api, db_session
) -> None:
    import httpx

    from app.features.enquiries.dependencies import get_turnstile_verifier
    from app.features.enquiries.turnstile import CloudflareTurnstileVerifier
    from app.main import app

    version_id = await publish_privacy(db_session)
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=["not-an-object"])
        )
    )
    verifier = CloudflareTurnstileVerifier(
        secret_key="test-secret", client=client
    )
    app.dependency_overrides[get_turnstile_verifier] = lambda: verifier
    try:
        response = await api.client.post(BASE, json=enquiry_payload(version_id))
    finally:
        app.dependency_overrides[get_turnstile_verifier] = lambda: api.turnstile
        await client.aclose()

    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "dependency_unavailable"
    assert body["details"]["fallback_email"] == FALLBACK_EMAIL
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0


async def test_turnstile_test_key_success_stores_the_enquiry(api, db_session) -> None:
    import httpx

    from app.features.enquiries.dependencies import get_turnstile_verifier
    from app.features.enquiries.turnstile import CloudflareTurnstileVerifier
    from app.main import app

    version_id = await publish_privacy(db_session)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"success": True})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = CloudflareTurnstileVerifier(
        secret_key="1x0000000000000000000000000000000AA", client=client
    )
    app.dependency_overrides[get_turnstile_verifier] = lambda: verifier
    try:
        response = await api.client.post(
            BASE,
            json=enquiry_payload(
                version_id,
                email="turnstile-test@example.test",
                turnstile_token="dummy-token",
            ),
        )
    finally:
        app.dependency_overrides[get_turnstile_verifier] = lambda: api.turnstile
        await client.aclose()

    assert response.status_code == 201
    assert response.json() == {"status": "received"}
    assert await db_session.scalar(
        text(
            "SELECT count(*) FROM enquiries "
            "WHERE email = 'turnstile-test@example.test'"
        )
    ) == 1
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 2

    body = requests[0].content.decode()
    assert "secret=1x0000000000000000000000000000000AA" in body
    assert "secret=1x00000000000000000000AA" not in body
    assert "response=dummy-token" in body


async def test_turnstile_token_error_in_a_400_response_is_a_client_error(
    api, db_session
) -> None:
    import httpx

    from app.features.enquiries.dependencies import get_turnstile_verifier
    from app.features.enquiries.turnstile import CloudflareTurnstileVerifier
    from app.main import app

    version_id = await publish_privacy(db_session)
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                400,
                json={
                    "success": False,
                    "error-codes": ["invalid-input-response"],
                },
            )
        )
    )
    verifier = CloudflareTurnstileVerifier(
        secret_key="1x0000000000000000000000000000000AA", client=client
    )
    app.dependency_overrides[get_turnstile_verifier] = lambda: verifier
    try:
        response = await api.client.post(
            BASE, json=enquiry_payload(version_id, turnstile_token="stale-token")
        )
    finally:
        app.dependency_overrides[get_turnstile_verifier] = lambda: api.turnstile
        await client.aclose()

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "turnstile_failed"
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0


async def test_turnstile_internal_error_uses_the_dependency_fallback(
    api, db_session
) -> None:
    import httpx

    from app.features.enquiries.dependencies import get_turnstile_verifier
    from app.features.enquiries.turnstile import CloudflareTurnstileVerifier
    from app.main import app

    version_id = await publish_privacy(db_session)
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"success": False, "error-codes": ["internal-error"]},
            )
        )
    )
    verifier = CloudflareTurnstileVerifier(
        secret_key="1x0000000000000000000000000000000AA", client=client
    )
    app.dependency_overrides[get_turnstile_verifier] = lambda: verifier
    try:
        response = await api.client.post(BASE, json=enquiry_payload(version_id))
    finally:
        app.dependency_overrides[get_turnstile_verifier] = lambda: api.turnstile
        await client.aclose()

    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "dependency_unavailable"
    assert body["details"]["fallback_email"] == FALLBACK_EMAIL
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0


async def test_rate_limit_returns_429_with_headers(api, db_session) -> None:
    version_id = await publish_privacy(db_session)

    for _ in range(3):
        response = await api.client.post(BASE, json=enquiry_payload(version_id))
        assert response.status_code == 201

    response = await api.client.post(BASE, json=enquiry_payload(version_id))

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert response.headers["Retry-After"].isdigit()
    assert response.headers["RateLimit-Limit"] == "3"
    assert response.headers["RateLimit-Remaining"] == "0"
    assert response.headers["RateLimit-Reset"].isdigit()
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 3


async def test_email_limit_applies_across_ips(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id, email="repeat@example.test")

    for index in range(10):
        response = await api.client.post(
            BASE,
            json=payload,
            headers={"X-Client-IP": f"203.0.113.{index}"},
        )
        assert response.status_code == 201, index

    blocked = await api.client.post(
        BASE,
        json=payload,
        headers={"X-Client-IP": "203.0.113.99"},
    )

    assert blocked.status_code == 429
    assert blocked.headers["RateLimit-Limit"] == "10"
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 10


async def test_two_visitor_ips_behind_one_bff_get_separate_buckets(
    api, db_session
) -> None:
    version_id = await publish_privacy(db_session)
    first = enquiry_payload(version_id, email="first@example.test")
    second = enquiry_payload(version_id, email="second@example.test")

    for _ in range(3):
        response = await api.client.post(
            BASE, json=first, headers={"X-Client-IP": "198.51.100.10"}
        )
        assert response.status_code == 201
    for _ in range(3):
        response = await api.client.post(
            BASE, json=second, headers={"X-Client-IP": "198.51.100.11"}
        )
        assert response.status_code == 201

    blocked = await api.client.post(
        BASE, json=first, headers={"X-Client-IP": "198.51.100.10"}
    )

    assert blocked.status_code == 429
    assert blocked.headers["RateLimit-Limit"] == "3"
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 6


async def test_one_visitor_ip_shares_a_bucket_across_socket_peers(
    api, db_session
) -> None:
    import httpx

    from app.main import app

    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id, email="peer@example.test")
    headers = {"X-Client-IP": "198.51.100.20"}

    for _ in range(3):
        response = await api.client.post(BASE, json=payload, headers=headers)
        assert response.status_code == 201

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.0.2.55", 4321)),
        base_url="http://test",
        headers={"X-BFF-Secret": "test-bff-secret"},
    ) as second_peer:
        blocked = await second_peer.post(BASE, json=payload, headers=headers)

    assert blocked.status_code == 429
    assert blocked.headers["RateLimit-Limit"] == "3"


async def test_the_bff_secret_is_required_on_the_enquiry_route(
    api, db_session
) -> None:
    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id)

    for headers in (
        {"X-BFF-Secret": ""},
        {"X-BFF-Secret": "wrong-secret"},
    ):
        response = await api.client.post(BASE, json=payload, headers=headers)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"

    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0


async def test_a_missing_or_invalid_client_ip_is_rejected(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id)

    for value in ("", "not-an-ip", "1.2.3.4.5", "x" * 65):
        response = await api.client.post(
            BASE, json=payload, headers={"X-Client-IP": value}
        )
        assert response.status_code == 400, value
        body = response.json()["error"]
        assert body["code"] == "invalid_client_ip", value

    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0


async def test_a_spoofed_cloudflare_header_is_never_trusted(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id)

    spoofed_cf = {"CF-Connecting-IP": "203.0.113.77"}
    rejection = await api.client.post(
        BASE,
        json=payload,
        headers={**spoofed_cf, "X-BFF-Secret": ""},
    )
    assert rejection.status_code == 401

    for _ in range(3):
        response = await api.client.post(
            BASE,
            json=payload,
            headers={"X-Client-IP": "198.51.100.30", **spoofed_cf},
        )
        assert response.status_code == 201

    blocked = await api.client.post(
        BASE,
        json=payload,
        headers={"X-Client-IP": "198.51.100.30"},
    )
    assert blocked.status_code == 429


async def test_ipv6_is_accepted_and_canonicalised(api, db_session) -> None:
    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id, email="ipv6@example.test")

    for _ in range(3):
        response = await api.client.post(
            BASE, json=payload, headers={"X-Client-IP": "2001:0db8::1"}
        )
        assert response.status_code == 201

    blocked = await api.client.post(
        BASE,
        json=payload,
        headers={"X-Client-IP": "2001:db8:0:0:0:0:0:1"},
    )

    assert blocked.status_code == 429
    assert blocked.headers["RateLimit-Limit"] == "3"


async def test_client_ip_dependency_fails_closed_without_a_bff_secret() -> None:
    import pytest

    from app.core.config import Settings
    from app.core.errors import APIError
    from app.features.auth.dependencies import require_bff_secret

    with pytest.raises(APIError) as raised:
        await require_bff_secret(
            x_bff_secret="anything",
            settings=Settings(bff_shared_secret=None, _env_file=None),
        )
    assert raised.value.status_code == 503
    assert raised.value.code == "dependency_unavailable"


async def test_validation_and_honeypot_do_not_consume_the_rate_limit(
    api, db_session
) -> None:
    version_id = await publish_privacy(db_session)

    bad = enquiry_payload(version_id, email="not-an-email")
    for _ in range(5):
        assert (await api.client.post(BASE, json=bad)).status_code == 422
    trap = enquiry_payload(version_id, honeypot="filled")
    for _ in range(5):
        assert (await api.client.post(BASE, json=trap)).status_code == 201

    for _ in range(3):
        assert (
            await api.client.post(BASE, json=enquiry_payload(version_id))
        ).status_code == 201


async def test_submission_never_sends_email_inside_the_request(
    api, db_session, monkeypatch
) -> None:
    version_id = await publish_privacy(db_session)
    calls: list[object] = []

    async def forbidden_send(self, message):
        calls.append(message)
        raise AssertionError("the request path must not send email")

    monkeypatch.setattr(
        "app.features.outbox.sender.ResendEmailSender.send", forbidden_send
    )

    response = await api.client.post(BASE, json=enquiry_payload(version_id))

    assert response.status_code == 201
    assert calls == []
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 2
    assert (
        await db_session.scalar(
            text("SELECT count(*) FROM email_outbox WHERE status = 'pending'")
        )
        == 2
    )


async def test_enqueue_failure_leaves_no_unsent_enquiry(
    api, db_session, monkeypatch
) -> None:
    version_id = await publish_privacy(db_session)

    def fail_enqueue(*args, **kwargs):
        from app.features.outbox.sender import OutboxConfigurationError

        raise OutboxConfigurationError("notify mailbox is not configured")

    monkeypatch.setattr(
        "app.features.enquiries.submit.enqueue_enquiry_emails", fail_enqueue
    )

    response = await api.client.post(BASE, json=enquiry_payload(version_id))

    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "dependency_unavailable"
    assert body["details"]["fallback_email"] == FALLBACK_EMAIL
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0


async def test_submission_logs_no_personal_data(api, db_session, caplog) -> None:
    version_id = await publish_privacy(db_session)
    caplog.set_level(logging.DEBUG)

    response = await api.client.post(
        BASE,
        json=enquiry_payload(
            version_id,
            email="private.person@example.test",
            message="A confidential project description.",
        ),
    )

    assert response.status_code == 201
    captured = "\n".join(record.getMessage() for record in caplog.records)
    assert "private.person@example.test" not in captured
    assert "A confidential project description." not in captured
    assert "Alex Example" not in captured
    assert "127.0.0.1" not in captured


async def test_the_request_model_has_no_marketing_opt_in(api, db_session) -> None:
    from app.features.enquiries.schemas import EnquiryCreate

    assert "marketing_opt_in" not in EnquiryCreate.model_fields
    assert "marketing" not in EnquiryCreate.model_fields

    version_id = await publish_privacy(db_session)
    payload = enquiry_payload(version_id)
    payload["marketing_opt_in"] = True

    response = await api.client.post(BASE, json=payload)

    assert response.status_code == 201
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 1
