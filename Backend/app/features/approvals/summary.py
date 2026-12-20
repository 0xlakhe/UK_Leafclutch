"""Approval-record summary for the Admin dashboard."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Approval,
    ProjectVersion,
    ProofItem,
    ProofItemVersion,
)
from app.features.approvals.policy import active_approval_condition

EXPIRING_WINDOW_DAYS = 14


class _SummaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardExpiringApproval(_SummaryModel):
    id: UUID
    record_id: UUID
    record_title: str
    record_kind: Literal["Project approval", "Proof approval"]
    expires_on: date
    days_left: int = Field(ge=0)


class DashboardApprovals(_SummaryModel):
    active: int = Field(ge=0)
    next_expiry: date | None
    expiring: list[DashboardExpiringApproval]
    expiring_window_days: int = Field(ge=1)


async def get_approvals_summary(
    session: AsyncSession, today: date
) -> DashboardApprovals:
    rows = (
        await session.execute(
            select(
                Approval.id,
                Approval.project_version_id,
                Approval.proof_item_version_id,
                Approval.expires_on,
                ProjectVersion.title.label("project_title"),
                ProjectVersion.project_id.label("project_id"),
                ProofItemVersion.proof_item_id.label("proof_item_id"),
                ProofItem.kind.label("proof_kind"),
            )
            .outerjoin(
                ProjectVersion,
                Approval.project_version_id == ProjectVersion.id,
            )
            .outerjoin(
                ProofItemVersion,
                Approval.proof_item_version_id == ProofItemVersion.id,
            )
            .outerjoin(
                ProofItem,
                ProofItem.id == ProofItemVersion.proof_item_id,
            )
            .where(active_approval_condition(today))
        )
    ).all()
    expiries = [row.expires_on for row in rows if row.expires_on is not None]
    next_expiry = min(expiries) if expiries else None
    expiring_limit = today + timedelta(days=EXPIRING_WINDOW_DAYS)
    expiring_rows = [
        row
        for row in rows
        if row.expires_on is not None
        and today <= row.expires_on <= expiring_limit
    ]
    expiring_rows.sort(
        key=lambda row: (
            (row.expires_on - today).days,
            str(row.id),
        )
    )
    expiring: list[DashboardExpiringApproval] = []
    for row in expiring_rows:
        if row.project_version_id is not None:
            record_id = row.project_id
            record_title = row.project_title
            record_kind: Literal["Project approval", "Proof approval"] = (
                "Project approval"
            )
        else:
            record_id = row.proof_item_id
            record_title = row.proof_kind
            record_kind = "Proof approval"
        assert row.expires_on is not None
        expiring.append(
            DashboardExpiringApproval(
                id=row.id,
                record_id=record_id,
                record_title=record_title,
                record_kind=record_kind,
                expires_on=row.expires_on,
                days_left=(row.expires_on - today).days,
            )
        )
    return DashboardApprovals(
        active=len(rows),
        next_expiry=next_expiry,
        expiring=expiring,
        expiring_window_days=EXPIRING_WINDOW_DAYS,
    )
