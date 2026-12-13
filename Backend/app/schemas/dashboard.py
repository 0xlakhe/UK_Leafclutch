"""Pydantic v2 schemas for the admin dashboard aggregate.

The response is built for an overview screen: counts and the shortest
possible recent lists. It deliberately carries no enquiry name, email,
message or notes, no audit summary, changes, actor, IP address or user
agent, and no staff email. Admin-only sections are ``null`` for Editors;
FastAPI runs no Admin-only query for an Editor at all.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.features.content.schemas import Collection
from app.features.enquiries.schemas import EnquiryStatus


class DashboardModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContentCounts(DashboardModel):
    items: int = Field(ge=0)
    draft: int = Field(ge=0)
    in_review: int = Field(ge=0)
    published: int = Field(ge=0)
    unpublished: int = Field(ge=0)


class CollectionCounts(ContentCounts):
    collection: Collection


class ContentSection(DashboardModel):
    totals: ContentCounts
    collections: list[CollectionCounts]


class ExpiringApproval(DashboardModel):
    id: UUID
    kind: Literal["project", "proof_item"]
    title: str
    expires_on: date


class ApprovalsSection(DashboardModel):
    active: int = Field(ge=0)
    expiring_soon: int = Field(ge=0)
    expired: int = Field(ge=0)
    expiring: list[ExpiringApproval]


class MediaSection(DashboardModel):
    total: int = Field(ge=0)
    public: int = Field(ge=0)
    private: int = Field(ge=0)


class LatestEnquiry(DashboardModel):
    id: UUID
    status: EnquiryStatus
    created_at: datetime
    first_replied_at: datetime | None = None


class EnquiriesSection(DashboardModel):
    new: int = Field(ge=0)
    in_progress: int = Field(ge=0)
    closed: int = Field(ge=0)
    awaiting_reply: int = Field(ge=0)
    latest: list[LatestEnquiry]


class StaffSection(DashboardModel):
    active: int = Field(ge=0)
    admins: int = Field(ge=0)
    editors: int = Field(ge=0)
    pending_invites: int = Field(ge=0)
    expiring_invites: int = Field(ge=0)


class LatestAuditEntry(DashboardModel):
    id: UUID
    action: str
    entity_type: str
    created_at: datetime


class AuditSection(DashboardModel):
    last_entry_at: datetime | None = None
    latest: list[LatestAuditEntry]


class Dashboard(DashboardModel):
    generated_at: datetime
    expiry_window_days: int = Field(ge=0)
    content: ContentSection
    approvals: ApprovalsSection
    media: MediaSection
    enquiries: EnquiriesSection | None = None
    staff: StaffSection | None = None
    audit: AuditSection | None = None
