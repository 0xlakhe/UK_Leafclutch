"""P7.1a L-1: audit rows are redacted before they are persisted."""

from __future__ import annotations

import json
from uuid import uuid4

from sqlalchemy import text

from app.features.audit.service import record_audit


async def test_record_audit_redacts_sensitive_values_before_insert(
    db_session,
) -> None:
    entity_id = uuid4()
    note_id = uuid4()
    raw_email = "visitor@example.test"
    digest = "a" * 64
    entry = await record_audit(
        db_session,
        action="auth.sign_in_failed",
        entity_type="user",
        entity_id=entity_id,
        summary=(
            f"Failed sign-in for {raw_email}; "
            "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.signature; "
            "password=hunter2"
        ),
        changes={
            "email": raw_email,
            "token": "raw-invite-token",
            "email_hash": digest,
            "password": "hunter2",
            "message": "A confidential enquiry message.",
            "note_body": "A confidential note body.",
            "secret_key": "sb_secret_value",
            "detail": f"Bearer abc.def and contact {raw_email}",
            "digest": "f" * 64,
            "nested_upper": {"email_hash": "A" * 64},
            "nested_short": {"email_hash": "a" * 63},
            "role": "Editor",
            "status": "New",
            "count": 3,
            "version_number": 2,
            "created_at": "2026-11-28T10:00:00+00:00",
            "entity_id": str(entity_id),
            "note_id": str(note_id),
        },
        created_at=None,
    )
    await db_session.commit()

    row = (
        await db_session.execute(
            text(
                "SELECT summary, changes::text AS changes FROM audit_log "
                "WHERE id = :id"
            ),
            {"id": entry.id},
        )
    ).one()
    assert raw_email not in row.summary
    assert "eyJhbGciOiJIUzI1NiJ9.payload.signature" not in row.summary
    assert "hunter2" not in row.summary
    assert "[Filtered]" in row.summary

    changes = json.loads(row.changes)
    for key in (
        "email",
        "token",
        "password",
        "message",
        "note_body",
        "secret_key",
        "digest",
    ):
        assert changes[key] == "[Filtered]", key
    assert changes["detail"] == "Bearer [Filtered] and contact [Filtered]"

    # The structured failed-sign-in hash stays available to direct DB readers;
    # a raw email in the same changes object is still filtered.
    assert changes["email_hash"] == digest
    assert changes["email"] == "[Filtered]"
    assert changes["nested_upper"] == {"email_hash": "[Filtered]"}
    assert changes["nested_short"] == {"email_hash": "[Filtered]"}
    assert raw_email not in row.changes

    # Ids, roles, dates, counts and status metadata stay usable.
    assert changes["role"] == "Editor"
    assert changes["status"] == "New"
    assert changes["count"] == 3
    assert changes["version_number"] == 2
    assert changes["created_at"] == "2026-11-28T10:00:00+00:00"
    assert changes["entity_id"] == str(entity_id)
    assert changes["note_id"] == str(note_id)
    assert str(entity_id) not in row.summary
    assert "Bearer [Filtered]" in row.summary
    assert "password=[Filtered]" in row.summary
