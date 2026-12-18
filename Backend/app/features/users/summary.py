"""Staff and pending-invite summary for the Admin dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, cast
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Invite, User
from app.features.users.invites import pending_invite_condition


class _SummaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardPendingInvite(_SummaryModel):
    id: UUID
    name: str
    email: str
    role: Literal["Admin", "Editor"]
    expires_at: datetime


class DashboardStaff(_SummaryModel):
    active: int = Field(ge=0)
    mfa_enrolled: int = Field(ge=0)
    pending_invites: list[DashboardPendingInvite]


async def get_staff_summary(
    session: AsyncSession, now: datetime
) -> DashboardStaff:
    counts = (
        await session.execute(
            select(
                func.count(User.id)
                .filter(User.disabled_at.is_(None))
                .label("active"),
                func.count(User.id)
                .filter(
                    and_(
                        User.disabled_at.is_(None),
                        User.mfa_enrolled_at.is_not(None),
                    )
                )
                .label("mfa_enrolled"),
            )
        )
    ).one()
    invites = (
        await session.scalars(
            select(Invite)
            .where(pending_invite_condition(now))
            .order_by(Invite.created_at.desc(), Invite.id.desc())
        )
    ).all()
    return DashboardStaff(
        active=int(counts.active),
        mfa_enrolled=int(counts.mfa_enrolled),
        pending_invites=[
            DashboardPendingInvite(
                id=invite.id,
                name=invite.name,
                email=invite.email,
                role=cast(Literal["Admin", "Editor"], invite.role),
                expires_at=invite.expires_at,
            )
            for invite in invites
        ],
    )
