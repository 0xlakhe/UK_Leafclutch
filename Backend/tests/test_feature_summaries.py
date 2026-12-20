from __future__ import annotations

from datetime import UTC, date, datetime

from app.features.approvals.summary import get_approvals_summary
from app.features.audit.summary import (
    get_activity_summary,
    get_recent_activity_summary,
)
from app.features.content.summary import get_content_summary
from app.features.enquiries.summary import get_enquiries_summary
from app.features.media.summary import get_media_summary
from app.features.users.summary import get_staff_summary

REVIEWED_COLLECTIONS = [
    "page-sections",
    "services",
    "service-categories",
    "projects",
    "proof-items",
    "faqs",
    "legal-pages",
]


async def test_feature_summaries_expose_dashboard_models(db_session) -> None:
    today = date(2026, 7, 1)
    now = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)

    content = await get_content_summary(db_session)
    assert [row.collection for row in content.by_collection] == REVIEWED_COLLECTIONS
    assert content.review_queue.total == (
        content.pipeline.draft
        + content.pipeline.in_review
        + content.pipeline.unpublished_changes
    )

    approvals = await get_approvals_summary(db_session, today)
    assert approvals.expiring_window_days == 14
    assert approvals.active >= len(approvals.expiring)

    media = await get_media_summary(db_session)
    assert media.total >= media.private >= 0

    enquiries = await get_enquiries_summary(db_session, now)
    assert enquiries.total == (
        enquiries.new + enquiries.in_progress + enquiries.closed
    )

    staff = await get_staff_summary(db_session, now)
    assert staff.active >= staff.mfa_enrolled >= 0

    activity = await get_activity_summary(db_session, now=now, window_days=30)
    assert activity.publishes >= 0
    assert activity.edits >= 0
    assert activity.contributors >= 0

    recent = await get_recent_activity_summary(db_session, now)
    assert isinstance(recent, list)
