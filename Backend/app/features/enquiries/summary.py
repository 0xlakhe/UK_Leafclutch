"""Enquiry summary for the Admin dashboard (no contents or contacts)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Enquiry
from app.features.enquiries.schemas import EnquiryStatus


class DashboardEnquiries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    new: int = Field(ge=0)
    in_progress: int = Field(ge=0)
    closed: int = Field(ge=0)
    oldest_unanswered_days: int | None


async def get_enquiries_summary(
    session: AsyncSession, now: datetime
) -> DashboardEnquiries:
    new_status: EnquiryStatus = "New"
    in_progress_status: EnquiryStatus = "In progress"
    closed_status: EnquiryStatus = "Closed"
    row = (
        await session.execute(
            select(
                func.count(Enquiry.id)
                .filter(Enquiry.status == new_status)
                .label("new"),
                func.count(Enquiry.id)
                .filter(Enquiry.status == in_progress_status)
                .label("in_progress"),
                func.count(Enquiry.id)
                .filter(Enquiry.status == closed_status)
                .label("closed"),
                func.min(Enquiry.created_at)
                .filter(Enquiry.status == new_status)
                .label("oldest_new"),
            )
        )
    ).one()
    new = int(row.new)
    in_progress = int(row.in_progress)
    closed = int(row.closed)
    oldest_new = row.oldest_new
    return DashboardEnquiries(
        total=new + in_progress + closed,
        new=new,
        in_progress=in_progress,
        closed=closed,
        oldest_unanswered_days=(
            (now - oldest_new).days if oldest_new is not None else None
        ),
    )
