"""P6.1: the Admin-only, 12-month-bounded, metadata-only audit read."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.features.audit.service import list_audit_entries, months_before
from tests.audit_helpers import create_audit_entry
from tests.auth_helpers import create_profile
from tests.enquiry_helpers import create_enquiry, publish_privacy
from tests.test_admin_users import staff_headers

BASE = "/api/v1/admin/audit"


async def test_audit_read_requires_admin_and_aal2(api, db_session, keypair) -> None:
    private_key, _ = keypair

    anonymous = await api.client.get(BASE)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"

    _, editor_headers = await staff_headers(db_session, private_key, role="Editor")
    editor = await api.client.get(BASE, headers=editor_headers)
    assert editor.status_code == 403
    assert editor.json()["error"]["code"] == "forbidden"

    _, aal1_headers = await staff_headers(db_session, private_key, aal="aal1")
    aal1 = await api.client.get(BASE, headers=aal1_headers)
    assert aal1.status_code == 403
    assert aal1.json()["error"]["code"] == "mfa_required"

    _, admin_headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    admin = await api.client.get(BASE, headers=admin_headers)
    assert admin.status_code == 200
    assert admin.headers["Cache-Control"] == "no-store"
    assert admin.headers["X-Robots-Tag"] == "noindex"
    assert admin.headers["X-Request-ID"]


async def test_audit_read_filters_and_paginates(api, db_session, keypair) -> None:
    private_key, _ = keypair
    actor_a, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    actor_b = await create_profile(db_session, role="Editor", name="Other actor")
    faq_id, service_id, enquiry_id = (
        await create_profile(db_session),
        await create_profile(db_session),
        await create_profile(db_session),
    )
    first = await create_audit_entry(
        db_session,
        action="content.publish",
        entity_type="faq",
        entity_id=faq_id,
        actor_user_id=actor_a,
        created_at=datetime(2026, 11, 1, 9, 0, tzinfo=UTC),
    )
    second = await create_audit_entry(
        db_session,
        action="content.publish",
        entity_type="service",
        entity_id=service_id,
        actor_user_id=actor_b,
        created_at=datetime(2026, 11, 2, 9, 0, tzinfo=UTC),
    )
    third = await create_audit_entry(
        db_session,
        action="enquiry.status",
        entity_type="enquiry",
        entity_id=enquiry_id,
        actor_user_id=actor_a,
        created_at=datetime(2026, 11, 3, 9, 0, tzinfo=UTC),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [
        str(third),
        str(second),
        str(first),
    ]

    by_actor = await api.client.get(
        BASE, headers=headers, params={"actor_id": str(actor_a)}
    )
    assert [item["id"] for item in by_actor.json()["items"]] == [
        str(third),
        str(first),
    ]

    by_type = await api.client.get(
        BASE, headers=headers, params={"entity_type": "service"}
    )
    assert [item["id"] for item in by_type.json()["items"]] == [str(second)]

    by_entity = await api.client.get(
        BASE, headers=headers, params={"entity_id": str(service_id)}
    )
    assert [item["id"] for item in by_entity.json()["items"]] == [str(second)]

    by_date = await api.client.get(
        BASE,
        headers=headers,
        params={"from": "2026-11-02", "to": "2026-11-02"},
    )
    assert [item["id"] for item in by_date.json()["items"]] == [str(second)]

    first_page = await api.client.get(BASE, headers=headers, params={"limit": 1})
    assert [item["id"] for item in first_page.json()["items"]] == [str(third)]
    cursor = first_page.json()["next_cursor"]
    assert cursor
    second_page = await api.client.get(
        BASE, headers=headers, params={"limit": 1, "cursor": cursor}
    )
    assert [item["id"] for item in second_page.json()["items"]] == [str(second)]


async def test_audit_read_rejects_bad_filters(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    bad_cursor = await api.client.get(
        BASE, headers=headers, params={"cursor": "not-a-cursor"}
    )
    assert bad_cursor.status_code == 422
    assert "cursor" in bad_cursor.json()["error"]["fields"]

    bad_range = await api.client.get(
        BASE, headers=headers, params={"from": "2026-11-03", "to": "2026-11-01"}
    )
    assert bad_range.status_code == 422
    assert "from" in bad_range.json()["error"]["fields"]

    too_small = await api.client.get(BASE, headers=headers, params={"limit": 0})
    assert too_small.status_code == 422
    too_large = await api.client.get(BASE, headers=headers, params={"limit": 101})
    assert too_large.status_code == 422


async def test_audit_read_returns_metadata_only(api, db_session, keypair) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    entity_id = await create_profile(db_session)
    await create_audit_entry(
        db_session,
        action="content.publish",
        entity_type="faq",
        entity_id=entity_id,
        actor_user_id=actor_id,
        summary="FAQ published.",
        changes={"version_number": 2, "slug": "faq"},
        ip_address="203.0.113.9",
        user_agent="pytest-agent",
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    [item] = response.json()["items"]
    assert set(item) == {
        "id",
        "actor",
        "action",
        "entity_type",
        "entity_id",
        "summary",
        "changes",
        "created_at",
    }
    assert item["actor"] == {"id": str(actor_id), "name": "Test user"}
    assert item["changes"] == {"version_number": 2, "slug": "faq"}
    assert item["entity_id"] == str(entity_id)
    assert "203.0.113.9" not in response.text
    assert "pytest-agent" not in response.text


async def test_audit_read_never_returns_enquiry_or_note_contents(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        email="visitor@example.test",
        message="A confidential enquiry message.",
    )

    note = await api.client.post(
        f"/api/v1/admin/enquiries/{enquiry_id}/notes",
        headers=headers,
        json={"body": "A confidential note body."},
    )
    assert note.status_code == 201

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert "A confidential enquiry message." not in response.text
    assert "A confidential note body." not in response.text
    assert "visitor@example.test" not in response.text


async def test_audit_read_redacts_hashes_and_email_values(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    digest = "a" * 64
    await create_audit_entry(
        db_session,
        action="auth.sign_in_failed",
        entity_type="user",
        actor_user_id=actor_id,
        summary="Failed sign-in for visitor@example.test",
        changes={
            "email_hash": digest,
            "count": 2,
            "nested": {"note_body": "A confidential note body."},
        },
    )

    response = await api.client.get(BASE, headers=headers)

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["changes"] == {
        "email_hash": "[Filtered]",
        "count": 2,
        "nested": {"note_body": "[Filtered]"},
    }
    assert digest not in response.text
    assert "visitor@example.test" not in response.text
    assert "A confidential note body." not in response.text


async def test_audit_read_enforces_the_twelve_month_window(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    now = datetime.now(UTC)
    old = await create_audit_entry(
        db_session,
        actor_user_id=actor_id,
        created_at=now - timedelta(days=400),
    )
    recent = await create_audit_entry(
        db_session,
        actor_user_id=actor_id,
        created_at=now - timedelta(days=30),
    )

    response = await api.client.get(BASE, headers=headers)
    assert [item["id"] for item in response.json()["items"]] == [str(recent)]

    older_from = await api.client.get(
        BASE,
        headers=headers,
        params={"from": (now - timedelta(days=700)).date().isoformat()},
    )
    assert [item["id"] for item in older_from.json()["items"]] == [str(recent)]
    assert str(old) not in older_from.text


async def test_audit_window_boundary_is_inclusive_at_twelve_months(
    db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, _ = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    cutoff = months_before(now, 12)
    before = await create_audit_entry(
        db_session,
        actor_user_id=actor_id,
        created_at=cutoff - timedelta(seconds=1),
    )
    boundary = await create_audit_entry(
        db_session,
        actor_user_id=actor_id,
        created_at=cutoff,
    )
    after = await create_audit_entry(
        db_session,
        actor_user_id=actor_id,
        created_at=cutoff + timedelta(seconds=1),
    )

    items, next_cursor = await list_audit_entries(db_session, now=now)

    assert next_cursor is None
    assert [item.id for item in items] == [after, boundary]
    assert str(before) not in {str(item.id) for item in items}


async def test_audit_read_returns_nothing_for_another_window(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )
    now = datetime.now(UTC)
    await create_audit_entry(
        db_session,
        actor_user_id=actor_id,
        created_at=now - timedelta(days=800),
    )

    response = await api.client.get(
        BASE,
        headers=headers,
        params={"to": (now - timedelta(days=700)).date().isoformat()},
    )

    assert response.status_code == 200
    assert response.json() == {"items": [], "next_cursor": None}
    assert await db_session.scalar(text("SELECT count(*) FROM audit_log")) == 1
