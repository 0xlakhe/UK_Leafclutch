"""Audit-backed activity summary and recent audit list for the dashboard.

Only summaries and actor names leave this module; changes and metadata stay
behind the audit read boundary.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, User
from app.features.audit.service import audit_cutoff

RECENT_ACTIVITY_LIMIT = 5
_PUBLISH_ACTIONS = ("content.publish", "content.rollback")
_EDIT_ACTIONS = ("content.create", "content.draft")
_CONTENT_ACTION_PREFIX = "content.%"


class _SummaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardActivity(_SummaryModel):
    publishes: int = Field(ge=0)
    edits: int = Field(ge=0)
    contributors: int = Field(ge=0)
    last_change_at: datetime | None


class DashboardRecentActivity(_SummaryModel):
    id: UUID
    summary: str
    actor: str | None
    created_at: datetime


async def get_activity_summary(
    session: AsyncSession, *, now: datetime, window_days: int
) -> DashboardActivity:
    window_start = now - timedelta(days=window_days)
    row = (
        await session.execute(
            select(
                func.count(AuditLog.id)
                .filter(AuditLog.action.in_(_PUBLISH_ACTIONS))
                .label("publishes"),
                func.count(AuditLog.id)
                .filter(AuditLog.action.in_(_EDIT_ACTIONS))
                .label("edits"),
                func.count(distinct(AuditLog.actor_user_id))
                .filter(AuditLog.action.like(_CONTENT_ACTION_PREFIX))
                .label("contributors"),
                func.max(AuditLog.created_at)
                .filter(AuditLog.action.like(_CONTENT_ACTION_PREFIX))
                .label("last_change_at"),
            ).where(
                AuditLog.created_at >= window_start,
                AuditLog.created_at <= now,
            )
        )
    ).one()
    return DashboardActivity(
        publishes=int(row.publishes),
        edits=int(row.edits),
        contributors=int(row.contributors),
        last_change_at=row.last_change_at,
    )


async def get_recent_activity_summary(
    session: AsyncSession, now: datetime
) -> list[DashboardRecentActivity]:
    rows = (
        await session.execute(
            select(
                AuditLog.id,
                AuditLog.summary,
                User.name,
                AuditLog.created_at,
            )
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(AuditLog.created_at >= audit_cutoff(now))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(RECENT_ACTIVITY_LIMIT)
        )
    ).all()
    return [
        DashboardRecentActivity(
            id=row.id,
            summary=row.summary,
            actor=row.name,
            created_at=row.created_at,
        )
        for row in rows
    ]
