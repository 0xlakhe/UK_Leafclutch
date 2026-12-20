"""Approval date policy and active-window checks."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Date, and_, cast, func, or_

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


def active_approval_condition(today: date | None = None):
    """SQL counterpart of ``approval_is_active``.

    With ``today`` supplied it uses that civil date (for example the dashboard
    injection seam); omitting it evaluates the Europe/London date in Postgres.
    """
    current = (
        cast(func.timezone("Europe/London", func.now()), Date)
        if today is None
        else today
    )
    return and_(
        Approval.revoked_at.is_(None),
        Approval.approved_on <= current,
        or_(Approval.expires_on.is_(None), Approval.expires_on >= current),
    )
