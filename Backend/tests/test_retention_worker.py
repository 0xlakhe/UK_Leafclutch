"""P6.2: clock-bounded, idempotent retention for audit rows and outbox links."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.core.time import months_before
from app.features.audit.service import purge_expired_audit
from app.features.outbox.retention import purge_outbox_links
from app.workers.retention import run_pass
from tests.audit_helpers import create_audit_entry
from tests.conftest import expect_db_error
from tests.enquiry_helpers import (
    create_enquiry,
    create_outbox,
    publish_privacy,
)


async def test_audit_retention_needs_the_flag_and_keeps_recent_rows(
    db_session, db
) -> None:
    now = datetime.now(UTC)
    old = await create_audit_entry(
        db_session,
        created_at=months_before(now, 12) - timedelta(days=2),
    )
    recent = await create_audit_entry(
        db_session,
        created_at=months_before(now, 12) + timedelta(days=2),
    )

    async with expect_db_error(db, "append-only"):
        await db.execute(
            text("DELETE FROM audit_log WHERE id = :id"), {"id": old}
        )

    deleted = await purge_expired_audit(db_session, now=now)

    assert deleted == 1
    remaining = set(
        (await db_session.execute(text("SELECT id FROM audit_log"))).scalars()
    )
    assert remaining == {recent}
    assert await purge_expired_audit(db_session, now=now) == 0

    # The exception is transaction-local: a later ordinary delete stays blocked.
    async with expect_db_error(db, "append-only"):
        await db.execute(
            text("DELETE FROM audit_log WHERE id = :id"), {"id": recent}
        )


async def test_outbox_link_purge_keeps_recent_and_unsent_rows(db_session) -> None:
    now = datetime.now(UTC)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session, privacy_version_id=version_id
    )
    old_sent_invite = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="sent",
        sent_at=now - timedelta(hours=25),
        text_body="Accept: https://example.test/admin/accept-invite?token=old",
    )
    old_sent_reset = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_password_reset",
        status="sent",
        sent_at=now - timedelta(hours=25),
        text_body="Reset: https://example.test/reset?token=old",
    )
    recent_sent_invite = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="sent",
        sent_at=now - timedelta(hours=2),
        text_body="Accept: https://example.test/admin/accept-invite?token=recent",
    )
    pending_invite = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="pending",
        created_at=now - timedelta(days=3),
        text_body="Accept: https://example.test/admin/accept-invite?token=pending",
    )
    failed_invite = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="failed",
        attempts=5,
        created_at=now - timedelta(days=3),
        text_body="Accept: https://example.test/admin/accept-invite?token=failed",
    )
    expired_failed_invite = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="failed",
        attempts=5,
        created_at=now - timedelta(days=8),
        text_body="Accept: https://example.test/admin/accept-invite?token=expired",
    )
    expired_failed_reset = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_password_reset",
        status="failed",
        attempts=5,
        created_at=now - timedelta(days=8),
        text_body="Reset: https://example.test/reset?token=expired",
    )
    old_failed_enquiry = await create_outbox(
        db_session,
        enquiry_id,
        kind="enquiry_confirmation",
        status="failed",
        attempts=5,
        created_at=now - timedelta(days=8),
    )
    old_sent_enquiry = await create_outbox(
        db_session,
        enquiry_id,
        kind="enquiry_confirmation",
        status="sent",
        sent_at=now - timedelta(hours=25),
    )

    deleted = await purge_outbox_links(db_session, now=now)

    assert deleted == 4
    remaining = set(
        (await db_session.execute(text("SELECT id FROM email_outbox"))).scalars()
    )
    assert old_sent_invite not in remaining
    assert old_sent_reset not in remaining
    assert expired_failed_invite not in remaining
    assert expired_failed_reset not in remaining
    assert remaining == {
        recent_sent_invite,
        pending_invite,
        failed_invite,
        old_failed_enquiry,
        old_sent_enquiry,
    }
    assert await purge_outbox_links(db_session, now=now) == 0


async def test_failed_staff_link_purge_uses_the_seven_day_cutoff(
    db_session,
) -> None:
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    version_id = await publish_privacy(db_session)
    enquiry_id, _ = await create_enquiry(
        db_session, privacy_version_id=version_id
    )
    cutoff = now - timedelta(days=7)
    before_cutoff = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="failed",
        attempts=5,
        created_at=cutoff - timedelta(seconds=1),
    )
    at_cutoff = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_password_reset",
        status="failed",
        attempts=5,
        created_at=cutoff,
    )
    after_cutoff = await create_outbox(
        db_session,
        enquiry_id,
        kind="staff_invite",
        status="failed",
        attempts=5,
        created_at=cutoff + timedelta(seconds=1),
    )

    assert await purge_outbox_links(db_session, now=now) == 1

    remaining = set(
        (await db_session.execute(text("SELECT id FROM email_outbox"))).scalars()
    )
    assert remaining == {at_cutoff, after_cutoff}
    assert before_cutoff not in remaining


async def test_retention_pass_is_idempotent_with_a_clock(db_session) -> None:
    now = datetime.now(UTC)
    version_id = await publish_privacy(db_session)
    expired_enquiry, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        created_at=now - timedelta(days=800),
        message="An old confidential message.",
    )
    recent_enquiry, _ = await create_enquiry(
        db_session,
        privacy_version_id=version_id,
        created_at=now - timedelta(days=30),
    )
    expired_audit = await create_audit_entry(
        db_session,
        created_at=months_before(now, 12) - timedelta(days=2),
    )
    recent_audit = await create_audit_entry(
        db_session,
        created_at=months_before(now, 12) + timedelta(days=2),
    )
    expired_outbox = await create_outbox(
        db_session,
        recent_enquiry,
        kind="staff_password_reset",
        status="sent",
        sent_at=now - timedelta(hours=25),
    )
    recent_outbox = await create_outbox(
        db_session,
        recent_enquiry,
        kind="staff_invite",
        status="sent",
        sent_at=now - timedelta(hours=1),
    )
    pending_outbox = await create_outbox(
        db_session,
        recent_enquiry,
        kind="staff_invite",
        status="pending",
        created_at=now - timedelta(days=30),
    )
    await create_outbox(
        db_session,
        recent_enquiry,
        kind="staff_password_reset",
        status="failed",
        attempts=5,
        created_at=now - timedelta(days=8),
    )

    first = await run_pass(db_session, now=now)

    assert first.enquiries_deleted == 1
    assert first.audit_deleted == 1
    assert first.outbox_links_deleted == 2
    enquiries = set(
        (await db_session.execute(text("SELECT id FROM enquiries"))).scalars()
    )
    assert enquiries == {recent_enquiry}
    assert str(expired_enquiry) not in {str(item) for item in enquiries}
    audit_ids = set(
        (await db_session.execute(text("SELECT id FROM audit_log"))).scalars()
    )
    assert recent_audit in audit_ids
    assert expired_audit not in audit_ids
    assert await db_session.scalar(
        text("SELECT count(*) FROM audit_log WHERE action = 'enquiry.delete'")
    ) == 1
    retention_audit = await db_session.execute(
        text(
            "SELECT summary, changes::text AS changes FROM audit_log "
            "WHERE action = 'enquiry.delete'"
        )
    )
    [audit_row] = retention_audit.all()
    assert "An old confidential message." not in str(audit_row)
    assert "visitor@example.test" not in str(audit_row)
    outbox_ids = set(
        (await db_session.execute(text("SELECT id FROM email_outbox"))).scalars()
    )
    assert outbox_ids == {recent_outbox, pending_outbox}
    assert expired_outbox not in outbox_ids

    second = await run_pass(db_session, now=now)

    assert second.enquiries_deleted == 0
    assert second.audit_deleted == 0
    assert second.outbox_links_deleted == 0
