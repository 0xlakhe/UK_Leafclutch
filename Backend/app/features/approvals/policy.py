"""Approval date policy and active-window checks."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_

from app.db.models import Approval

LONDON = ZoneInfo("Europe/London")
PROJECT_SUBJECT = "project_version_id"
PROOF_SUBJECT = "proof_item_version_id"


def london_today() -> date:
    return datetime.now(UTC).astimezone(LONDON).date()


def approval_is_active(row: Approval, today: date | None = None) -> bool:
    current = today if today is not None else london_today()
    if row.revoked_at is not None:
        return False
    if row.approved_on > current:
        return False
    return row.expires_on is None or row.expires_on >= current


def active_approval_condition(today: date):
    """SQL counterpart of ``approval_is_active`` for date-scoped queries."""
    return and_(
        Approval.revoked_at.is_(None),
        Approval.approved_on <= today,
        or_(Approval.expires_on.is_(None), Approval.expires_on >= today),
    )
