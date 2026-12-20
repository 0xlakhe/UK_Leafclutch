"""Admin dashboard role-gated composition.

The dashboard does not own collection, Approval record, invite, Enquiry, Media
or audit rules. It asks each owning feature module for its summary only for
roles allowed to see it: an Editor receives null Admin-only blocks without
those summary queries running.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now
from app.features.approvals.policy import london_today
from app.features.approvals.summary import (
    DashboardApprovals,
    get_approvals_summary,
)
from app.features.audit.summary import (
    DashboardActivity,
    DashboardRecentActivity,
    get_activity_summary,
    get_recent_activity_summary,
)
from app.features.content.summary import get_content_summary
from app.features.dashboard.schemas import DashboardSummary
from app.features.enquiries.summary import (
    DashboardEnquiries,
    get_enquiries_summary,
)
from app.features.media.summary import DashboardMedia, get_media_summary
from app.features.users.summary import DashboardStaff, get_staff_summary


async def get_dashboard(
    session: AsyncSession,
    *,
    role: str,
    window_days: int,
) -> DashboardSummary:
    now = utc_now()
    today = london_today()

    content = await get_content_summary(session)
    approvals: DashboardApprovals = await get_approvals_summary(session, today)
    media: DashboardMedia = await get_media_summary(session)

    enquiries: DashboardEnquiries | None = None
    staff: DashboardStaff | None = None
    activity: DashboardActivity | None = None
    recent_activity: list[DashboardRecentActivity] | None = None
    if role == "Admin":
        enquiries = await get_enquiries_summary(session, now)
        staff = await get_staff_summary(session, now)
        activity = await get_activity_summary(
            session,
            now=now,
            window_days=window_days,
        )
        recent_activity = await get_recent_activity_summary(session, now)

    return DashboardSummary(
        generated_at=now,
        window_days=window_days,
        content=content,
        approvals=approvals,
        media=media,
        enquiries=enquiries,
        staff=staff,
        activity=activity,
        recent_activity=recent_activity,
    )
