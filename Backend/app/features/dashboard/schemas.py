"""Pydantic v2 schemas for the Admin dashboard aggregate response.

Each block's schema belongs to the owning feature's ``summary`` module; the
dashboard owns only the composed summary contract.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.features.approvals.summary import (
    DashboardApprovals as DashboardApprovals,
)
from app.features.approvals.summary import (
    DashboardExpiringApproval as DashboardExpiringApproval,
)
from app.features.audit.summary import (
    DashboardActivity as DashboardActivity,
)
from app.features.audit.summary import (
    DashboardRecentActivity as DashboardRecentActivity,
)
from app.features.content.summary import (
    DashboardCollectionCount as DashboardCollectionCount,
)
from app.features.content.summary import DashboardContent as DashboardContent
from app.features.content.summary import (
    DashboardPipeline as DashboardPipeline,
)
from app.features.content.summary import (
    DashboardReviewQueue as DashboardReviewQueue,
)
from app.features.content.summary import (
    DashboardReviewQueueItem as DashboardReviewQueueItem,
)
from app.features.content.summary import (
    ReviewedCollection as ReviewedCollection,
)
from app.features.enquiries.summary import (
    DashboardEnquiries as DashboardEnquiries,
)
from app.features.media.summary import DashboardMedia as DashboardMedia
from app.features.users.summary import (
    DashboardPendingInvite as DashboardPendingInvite,
)
from app.features.users.summary import DashboardStaff as DashboardStaff


class DashboardModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardSummary(DashboardModel):
    generated_at: datetime
    window_days: int = Field(ge=1, le=365)
    content: DashboardContent
    approvals: DashboardApprovals
    media: DashboardMedia
    enquiries: DashboardEnquiries | None
    staff: DashboardStaff | None
    activity: DashboardActivity | None
    recent_activity: list[DashboardRecentActivity] | None


__all__ = [
    "DashboardActivity",
    "DashboardApprovals",
    "DashboardCollectionCount",
    "DashboardContent",
    "DashboardEnquiries",
    "DashboardExpiringApproval",
    "DashboardMedia",
    "DashboardModel",
    "DashboardPendingInvite",
    "DashboardPipeline",
    "DashboardRecentActivity",
    "DashboardReviewQueue",
    "DashboardReviewQueueItem",
    "DashboardStaff",
    "DashboardSummary",
    "ReviewedCollection",
]
