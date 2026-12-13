"""Admin enquiry list, detail, notes, export, deletion and retention."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.core.time import months_before
from app.features.enquiries.retention import purge_expired_enquiries
from tests.enquiry_helpers import (
    create_enquiry,
    create_note,
    create_outbox,
    publish_privacy,
)
from tests.test_admin_users import staff_headers

BASE = "/api/v1/admin/enquiries"


async def audit_rows(db_session) -> list[dict]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_id, summary, changes::text AS changes "
                "FROM audit_log WHERE action LIKE 'enquiry.%' ORDER BY created_at"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


async def test_enquiry_admin_routes_are_admin_only(api, db_session, keypair) -> None:
    private_key, _ = keypair
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(db_session, privacy_version_id=version_id)

    anonymous = await api.client.get(BASE)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"

    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    editor = await api.client.get(BASE, headers=editor_headers)
    assert editor.status_code == 403
    assert editor.json()["error"]["code"] == "forbidden"

    _, aal1_headers = await staff_headers(db_session, private_key, aal="aal1")
    aal1 = await api.client.get(BASE, headers=aal1_headers)
    assert aal1.status_code == 403
    assert aal1.json()["error"]["code"] == "mfa_required"

    attempts = [
        ("get", BASE, None),
        ("get", f"{BASE}/{enquiry_id}", None),
        ("get", f"{BASE}/export", None),
        ("patch", f"{BASE}/{enquiry_id}", {"status": "Closed"}),
        ("post", f"{BASE}/{enquiry_id}/notes", {"body": "Note."}),
        ("delete", f"{BASE}/{enquiry_id}", None),
    ]
    for method, path, payload in attempts:
        response = await api.client.request(
            method.upper(), path, headers=editor_headers, json=payload
        )
        assert response.status_code == 403, path


async def test_admin_lists_enquiries_with_filters_and_cursor(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    old_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        name="Old Enquiry",
        email="old@example.test",
        status="Closed",
        created_at=datetime(2025, 1, 10, 12, 0, tzinfo=UTC),
    )
    recent_new_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        name="Recent New",
        email="new@example.test",
        status="New",
        created_at=datetime(2026, 1, 10, 12, 0, tzinfo=UTC),
    )
    recent_progress_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        name="Recent Progress",
        email="progress@example.test",
        status="In progress",
        created_at=datetime(2026, 1, 11, 12, 0, tzinfo=UTC),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == [
        str(recent_progress_id),
        str(recent_new_id),
        str(old_id),
    ]
    assert body["next_cursor"] is None

    filtered = await api.client.get(BASE, headers=headers, params={"status": "New"})
    assert [item["id"] for item in filtered.json()["items"]] == [str(recent_new_id)]

    searched = await api.client.get(BASE, headers=headers, params={"q": "recent"})
    assert {item["id"] for item in searched.json()["items"]} == {
        str(recent_new_id),
        str(recent_progress_id),
    }

    dated = await api.client.get(
        BASE,
        headers=headers,
        params={"from": "2026-01-01", "to": "2026-01-10"},
    )
    assert [item["id"] for item in dated.json()["items"]] == [str(recent_new_id)]

    first_page = await api.client.get(BASE, headers=headers, params={"limit": 1})
    assert len(first_page.json()["items"]) == 1
    cursor = first_page.json()["next_cursor"]
    assert cursor
    second_page = await api.client.get(
        BASE, headers=headers, params={"limit": 1, "cursor": cursor}
    )
    assert len(second_page.json()["items"]) == 1
    assert second_page.json()["items"][0]["id"] != first_page.json()["items"][0]["id"]


async def test_invalid_cursor_and_date_range_are_rejected(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    bad_cursor = await api.client.get(BASE, headers=headers, params={"cursor": "nope"})
    assert bad_cursor.status_code == 422

    bad_range = await api.client.get(
        BASE,
        headers=headers,
        params={"from": "2026-02-01", "to": "2026-01-01"},
    )
    assert bad_range.status_code == 422
    assert bad_range.json()["error"]["code"] == "validation_error"


async def test_admin_reads_an_enquiry_with_its_notes(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        message="The full message.",
    )
    await create_note(
        db_session, enquiry_id, author_id=admin_id, body="Call them on Monday."
    )

    response = await api.client.get(f"{BASE}/{enquiry_id}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(enquiry_id)
    assert body["message"] == "The full message."
    assert body["consent_notice_version_label"] == "Version 1"
    assert len(body["notes"]) == 1
    assert body["notes"][0]["body"] == "Call them on Monday."
    assert body["notes"][0]["author"] == {"id": str(admin_id), "name": "Test user"}

    missing = await api.client.get(
        f"{BASE}/00000000-0000-7000-8000-000000000000", headers=headers
    )
    assert missing.status_code == 404


async def test_admin_updates_status_and_first_reply_with_audit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    created_at = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
    enquiry_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        created_at=created_at,
        message="A confidential project description.",
        email="private.person@example.test",
    )
    replied_at = datetime(2026, 1, 2, 10, 0, tzinfo=UTC)

    response = await api.client.patch(
        f"{BASE}/{enquiry_id}",
        headers=headers,
        json={"status": "In progress", "first_replied_at": replied_at.isoformat()},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "In progress"
    assert body["first_replied_at"].startswith("2026-01-02T10:00:00")

    rows = await audit_rows(db_session)
    assert [row["action"] for row in rows] == ["enquiry.status"]
    assert rows[0]["entity_id"] == enquiry_id
    for forbidden in (
        "A confidential project description.",
        "private.person@example.test",
        "Visitor Name",
    ):
        assert forbidden not in rows[0]["summary"]
        assert forbidden not in rows[0]["changes"]


async def test_first_reply_cannot_precede_the_enquiry(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        created_at=datetime(2026, 1, 10, 12, 0, tzinfo=UTC),
    )

    response = await api.client.patch(
        f"{BASE}/{enquiry_id}",
        headers=headers,
        json={"first_replied_at": "2026-01-09T12:00:00Z"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "first_replied_at" in response.json()["error"]["fields"]
    assert await audit_rows(db_session) == []
    assert (
        await db_session.scalar(
            text("SELECT status FROM enquiries WHERE id = :id"),
            {"id": enquiry_id},
        )
        == "New"
    )


async def test_admin_adds_an_append_only_note(api, db_session, keypair) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(db_session, privacy_version_id=version_id)

    response = await api.client.post(
        f"{BASE}/{enquiry_id}/notes",
        headers=headers,
        json={"body": "Spoke to the client; send a proposal."},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["body"] == "Spoke to the client; send a proposal."
    assert body["author"] == {"id": str(admin_id), "name": "Test user"}
    assert body["id"]

    note_count = await db_session.scalar(
        text("SELECT count(*) FROM enquiry_notes WHERE enquiry_id = :id"),
        {"id": enquiry_id},
    )
    assert note_count == 1

    rows = await audit_rows(db_session)
    assert [row["action"] for row in rows] == ["enquiry.note"]
    assert "Spoke to the client; send a proposal." not in rows[0]["summary"]
    assert "Spoke to the client; send a proposal." not in rows[0]["changes"]

    empty = await api.client.post(
        f"{BASE}/{enquiry_id}/notes", headers=headers, json={"body": "   "}
    )
    assert empty.status_code == 422


async def test_export_returns_csv_and_is_audited_without_contents(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        name="Comma, Quote",
        email="export@example.test",
        message='A message with a comma, a "quote" and\na newline.',
    )

    response = await api.client.get(f"{BASE}/export", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    reader = csv.DictReader(io.StringIO(response.text))
    rows = list(reader)
    assert len(rows) == 1
    assert rows[0]["name"] == "Comma, Quote"
    assert rows[0]["email"] == "export@example.test"
    assert rows[0]["message"] == 'A message with a comma, a "quote" and\na newline.'
    assert rows[0]["status"] == "New"
    assert rows[0]["consent_notice_version_label"] == "Version 1"

    rows_audit = await audit_rows(db_session)
    assert [row["action"] for row in rows_audit] == ["enquiry.export"]
    assert "export@example.test" not in rows_audit[0]["summary"]
    assert "export@example.test" not in rows_audit[0]["changes"]
    assert 'a "quote"' not in rows_audit[0]["changes"]


async def test_export_neutralises_spreadsheet_formulas(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        name="=HYPERLINK(\"https://example.test\")",
        message="+SUM(1,2)",
    )

    response = await api.client.get(f"{BASE}/export", headers=headers)

    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert rows[0]["name"].startswith("'=")
    assert rows[0]["message"].startswith("'+")


async def test_hard_delete_cascades_to_notes_and_outbox(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        email="private.person@example.test",
        message="A confidential project description.",
    )
    await create_note(db_session, enquiry_id, body="A private note.")
    await create_outbox(db_session, enquiry_id)

    response = await api.client.delete(f"{BASE}/{enquiry_id}", headers=headers)

    assert response.status_code == 204
    assert await db_session.scalar(text("SELECT count(*) FROM enquiries")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM enquiry_notes")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0

    rows = await audit_rows(db_session)
    assert [row["action"] for row in rows] == ["enquiry.delete"]
    assert rows[0]["entity_id"] == enquiry_id
    for forbidden in (
        "private.person@example.test",
        "A confidential project description.",
        "A private note.",
        "Visitor Name",
    ):
        assert forbidden not in rows[0]["summary"]
        assert forbidden not in rows[0]["changes"]

    missing = await api.client.delete(f"{BASE}/{enquiry_id}", headers=headers)
    assert missing.status_code == 404


async def test_retention_deletes_only_enquiries_older_than_24_months(
    db_session,
) -> None:
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    version_id = await publish_privacy(db_session)
    expired, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        email="expired@example.test",
        created_at=now - timedelta(days=800),
        message="An old confidential message.",
    )
    await create_note(db_session, expired, body="An old private note.")
    await create_outbox(db_session, expired)

    recent, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        created_at=now - timedelta(days=700),
    )
    boundary, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        created_at=months_before(now, 24),
    )

    deleted = await purge_expired_enquiries(db_session, now=now)

    assert deleted == 1
    remaining = set(
        (
            await db_session.execute(text("SELECT id FROM enquiries"))
        ).scalars()
    )
    assert remaining == {recent, boundary}
    assert await db_session.scalar(text("SELECT count(*) FROM enquiry_notes")) == 0
    assert await db_session.scalar(text("SELECT count(*) FROM email_outbox")) == 0

    rows = await audit_rows(db_session)
    assert [row["action"] for row in rows] == ["enquiry.delete"]
    changes = json.loads(rows[0]["changes"])
    assert changes == {"reason": "retention", "count": 1}
    assert "expired@example.test" not in rows[0]["summary"]
    assert "expired@example.test" not in rows[0]["changes"]
    assert "An old confidential message." not in rows[0]["changes"]
