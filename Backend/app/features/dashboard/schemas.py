"""Pydantic v2 schemas for the admin dashboard summary contract."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ReviewedCollection = Literal[
    "page-sections",
    "services",
    "service-categories",
    "projects",
    "proof-items",
    "faqs",
    "legal-pages",
]


class DashboardModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardPipeline(DashboardModel):
    draft: int = Field(ge=0)
    in_review: int = Field(ge=0)
    unpublished_changes: int = Field(ge=0)
    published: int = Field(ge=0)
    total: int = Field(ge=0)


class DashboardCollectionCount(DashboardModel):
    collection: ReviewedCollection
    total: int = Field(ge=0)
    to_review: int = Field(ge=0)


class DashboardReviewQueueItem(DashboardModel):
    id: UUID
    title: str
    collection: ReviewedCollection
    status: Literal["draft", "in_review"]
    owner: str | None
    updated_at: datetime


class DashboardReviewQueue(DashboardModel):
    total: int = Field(ge=0)
    items: list[DashboardReviewQueueItem]


class DashboardContent(DashboardModel):
    pipeline: DashboardPipeline
    by_collection: list[DashboardCollectionCount]
    review_queue: DashboardReviewQueue


class DashboardExpiringApproval(DashboardModel):
    id: UUID
    record_id: UUID
    record_title: str
    record_kind: Literal["Project approval", "Proof approval"]
    expires_on: date
    days_left: int = Field(ge=0)


class DashboardApprovals(DashboardModel):
    active: int = Field(ge=0)
    next_expiry: date | None
    expiring: list[DashboardExpiringApproval]
    expiring_window_days: int = Field(ge=1)


class DashboardMedia(DashboardModel):
    total: int = Field(ge=0)
    private: int = Field(ge=0)


class DashboardEnquiries(DashboardModel):
    total: int = Field(ge=0)
    new: int = Field(ge=0)
    in_progress: int = Field(ge=0)
    closed: int = Field(ge=0)
    oldest_unanswered_days: int | None


class DashboardPendingInvite(DashboardModel):
    id: UUID
    name: str
    email: str
    role: Literal["Admin", "Editor"]
    expires_at: datetime


class DashboardStaff(DashboardModel):
    active: int = Field(ge=0)
    mfa_enrolled: int = Field(ge=0)
    pending_invites: list[DashboardPendingInvite]


class DashboardActivity(DashboardModel):
    publishes: int = Field(ge=0)
    edits: int = Field(ge=0)
    contributors: int = Field(ge=0)
    last_change_at: datetime | None


class DashboardRecentActivity(DashboardModel):
    id: UUID
    summary: str
    actor: str | None
    created_at: datetime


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
