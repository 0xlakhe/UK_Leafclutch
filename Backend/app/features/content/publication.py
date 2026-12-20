"""Shared publication-gate rules used by workflows and published reads."""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_


def legal_version_is_approved(version: Any) -> bool:
    return (
        version.approver_id is not None
        and version.approved_at is not None
        and version.approver_id != version.author_id
    )


def legal_version_approved_condition(model: Any):
    """SQL counterpart for a published Legal page version."""
    return and_(
        model.approver_id.is_not(None),
        model.approved_at.is_not(None),
        model.approver_id != model.author_id,
    )
