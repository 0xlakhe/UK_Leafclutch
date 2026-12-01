"""POST /auth/audit: BFF-only events, hashed email, append-only rows."""

import json
import os

import pytest
from sqlalchemy import text

from tests.auth_helpers import create_profile, email_hash

AUDIT = "/api/v1/auth/audit"
SECRET = os.environ["BFF_SHARED_SECRET"]
HEADERS = {"X-BFF-Secret": SECRET}


async def _rows(session):
    return (
        await session.execute(
            text(
                "SELECT action, entity_type, entity_id, actor_user_id, summary, "
                "changes::text AS changes, host(ip_address) AS ip, user_agent "
                "FROM audit_log ORDER BY created_at, action"
            )
        )
    ).all()


async def test_audit_records_hashed_email_and_maps_every_event(
    api, db_session
) -> None:
    raw_email = "person@example.org"
    digest = email_hash(raw_email)
    events = {
        "sign_in_failed": "auth.sign_in_failed",
        "sign_out": "auth.sign_out",
        "password_reset": "auth.password_reset",
    }

    for event in events:
        response = await api.client.post(
            AUDIT,
            headers=HEADERS,
            json={
                "event": event,
                "email_hash": digest,
                "ip": "203.0.113.4",
                "user_agent": "pytest-agent",
            },
        )
        assert response.status_code == 202
        assert response.json() == {"status": "accepted"}

    rows = await _rows(db_session)
    assert sorted(row.action for row in rows) == sorted(events.values())
    for row in rows:
        assert row.entity_type == "user"
        assert row.entity_id is None
        assert row.actor_user_id is None
        assert row.ip == "203.0.113.4"
        assert row.user_agent == "pytest-agent"
        # Write time stores the structured SHA-256 digest for correlation.
        assert json.loads(row.changes) == {"email_hash": digest}
        assert digest in row.changes
        assert raw_email not in row.summary
        assert raw_email not in row.changes


async def test_audit_links_a_known_profile_without_storing_pii(
    api, db_session
) -> None:
    user_id = await create_profile(db_session, email="staff@example.org")

    response = await api.client.post(
        AUDIT,
        headers=HEADERS,
        json={
            "event": "sign_out",
            "email_hash": email_hash("staff@example.org"),
            "user_id": str(user_id),
        },
    )

    assert response.status_code == 202
    [row] = await _rows(db_session)
    assert row.actor_user_id == user_id
    assert row.entity_id == user_id
    assert "staff@example.org" not in str(row)


async def test_audit_ignores_an_unknown_user_id_for_actor_attribution(
    api, db_session
) -> None:
    from uuid import uuid4

    unknown = uuid4()
    response = await api.client.post(
        AUDIT,
        headers=HEADERS,
        json={
            "event": "password_reset",
            "email_hash": email_hash("nobody@example.org"),
            "user_id": str(unknown),
        },
    )

    assert response.status_code == 202
    [row] = await _rows(db_session)
    assert row.entity_id == unknown
    assert row.actor_user_id is None


@pytest.mark.parametrize(
    "headers", [{"X-BFF-Secret": ""}, {"X-BFF-Secret": "wrong"}]
)
async def test_audit_requires_the_bff_secret(api, db_session, headers) -> None:
    response = await api.client.post(
        AUDIT,
        headers=headers,
        json={
            "event": "sign_out",
            "email_hash": email_hash("person@example.org"),
        },
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert await _rows(db_session) == []


@pytest.mark.parametrize(
    "body",
    [
        {"event": "sign_in_failed", "email_hash": email_hash("a@example.org"), "email": "a@example.org"},
        {"event": "signed_in", "email_hash": email_hash("a@example.org")},
        {"event": "sign_out", "email_hash": "not-a-hash"},
        {"event": "sign_out", "email_hash": email_hash("a@example.org"), "ip": "not-an-ip"},
        {"event": "sign_out"},
    ],
)
async def test_audit_rejects_uncontracted_payloads(api, db_session, body) -> None:
    response = await api.client.post(AUDIT, headers=HEADERS, json=body)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["fields"]
    assert await _rows(db_session) == []


async def test_audit_rows_are_append_only(api, db_session, db) -> None:
    from tests.conftest import expect_db_error

    await api.client.post(
        AUDIT,
        headers=HEADERS,
        json={"event": "sign_out", "email_hash": email_hash("a@example.org")},
    )
    [row] = await _rows(db_session)

    async with expect_db_error(db, "append-only"):
        await db.execute(
            text("UPDATE audit_log SET summary = 'Changed' WHERE action = :action"),
            {"action": row.action},
        )


async def test_audit_response_is_uncacheable(api) -> None:
    response = await api.client.post(
        AUDIT,
        headers=HEADERS,
        json={"event": "sign_out", "email_hash": email_hash("a@example.org")},
    )

    assert response.status_code == 202
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]
