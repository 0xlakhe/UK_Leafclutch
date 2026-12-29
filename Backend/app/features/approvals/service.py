"""Client proof approvals: record, list, revoke and publish gating."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.media_rules import require_live_private_media
from app.db.models import Approval, ProjectVersion, ProofItemVersion, User
from app.features.approvals.policy import (
    PROJECT_SUBJECT,
    PROOF_SUBJECT,
    ApprovalPublishState,
    active_approval_condition,
    approval_is_active,
    approval_publish_state,
    london_today,
)
from app.features.approvals.schemas import (
    Approval as ApprovalOut,
)
from app.features.approvals.schemas import (
    ApprovalCreate,
    ApprovalList,
    ApprovalStatus,
    ApprovalSummary,
)
from app.features.audit.service import record_audit


def _approval_summary(
    row: Approval, today: date | None = None
) -> ApprovalSummary:
    return ApprovalSummary(
        id=row.id,
        approved_by=row.approved_by,
        approved_on=row.approved_on,
        expires_on=row.expires_on,
        revoked_at=row.revoked_at,
        active=approval_is_active(row, today),
    )


def _approval_out(row: Approval, today: date | None = None) -> ApprovalOut:
    return ApprovalOut(
        id=row.id,
        project_version_id=row.project_version_id,
        proof_item_version_id=row.proof_item_version_id,
        approved_by=row.approved_by,
        approved_on=row.approved_on,
        expires_on=row.expires_on,
        revoked_at=row.revoked_at,
        evidence_media_id=row.evidence_media_id,
        active=approval_is_active(row, today),
        created_at=row.created_at,
    )


def _subject(payload: ApprovalCreate) -> tuple[str, UUID]:
    if payload.project_version_id is not None:
        return PROJECT_SUBJECT, payload.project_version_id
    assert payload.proof_item_version_id is not None
    return PROOF_SUBJECT, payload.proof_item_version_id


def _subject_column(subject_attr: str) -> Any:
    return getattr(Approval, subject_attr)


@dataclass(frozen=True)
class ApprovalLookup:
    summaries: dict[UUID, ApprovalSummary]
    publish_states: dict[UUID, ApprovalPublishState]


async def load_approval_lookup(
    session: AsyncSession,
    subject_attr: str | None,
    version_ids: set[UUID],
) -> ApprovalLookup:
    """Batch-load summary and publish-gate state for each version."""
    if subject_attr is None or not version_ids:
        return ApprovalLookup(summaries={}, publish_states={})
    column = _subject_column(subject_attr)
    rows = list(
        await session.scalars(
            select(Approval)
            .where(column.in_(sorted(version_ids)))
            .order_by(Approval.created_at.desc(), Approval.id.desc())
        )
    )
    today = london_today()
    chosen: dict[UUID, Approval] = {}
    rows_by_version: dict[UUID, list[Approval]] = {}
    for row in rows:
        version_id = getattr(row, subject_attr)
        if version_id not in version_ids:
            continue
        rows_by_version.setdefault(version_id, []).append(row)
        existing = chosen.get(version_id)
        if existing is None or (
            existing.revoked_at is not None and row.revoked_at is None
        ):
            chosen[version_id] = row
    summaries = {
        version_id: _approval_summary(row, today)
        for version_id, row in chosen.items()
    }
    publish_states = {
        version_id: approval_publish_state(
            rows_by_version.get(version_id, ()), today
        )
        for version_id in version_ids
    }
    return ApprovalLookup(
        summaries=summaries, publish_states=publish_states
    )


async def load_approval_summaries(
    session: AsyncSession,
    subject_attr: str | None,
    version_ids: set[UUID],
) -> dict[UUID, ApprovalSummary]:
    """One summary per version, preferring the unrevoked record."""
    lookup = await load_approval_lookup(session, subject_attr, version_ids)
    return lookup.summaries


async def load_client_approval_publish_state(
    session: AsyncSession, subject_attr: str, version_id: UUID
) -> ApprovalPublishState:
    rows = list(
        await session.scalars(
            select(Approval).where(
                _subject_column(subject_attr) == version_id
            )
        )
    )
    return approval_publish_state(rows)


def client_approval_error(state: ApprovalPublishState) -> APIError | None:
    if state == "expired":
        return APIError(
            409,
            "approval_expired",
            message="This approval has expired. Record a new approval before publishing.",
        )
    if state == "required":
        return APIError(
            409,
            "approval_required",
            message=(
                "This item needs an active, unexpired client approval before it "
                "can be published."
            ),
        )
    return None


async def require_active_approval(
    session: AsyncSession, subject_attr: str, version_id: UUID
) -> None:
    """The publish and rollback gate for a project or proof-item version."""
    state = await load_client_approval_publish_state(
        session, subject_attr, version_id
    )
    error = client_approval_error(state)
    if error is not None:
        raise error


def _status_filter(query: Select, status: ApprovalStatus, today: date) -> Select:
    if status == "revoked":
        return query.where(Approval.revoked_at.is_not(None))
    if status == "active":
        return query.where(active_approval_condition(today))
    return query.where(
        Approval.revoked_at.is_(None),
        Approval.expires_on.is_not(None),
        Approval.expires_on < today,
    )


async def list_approvals(
    session: AsyncSession,
    *,
    project_version_id: UUID | None,
    proof_item_version_id: UUID | None,
    status: ApprovalStatus | None,
    cursor: str | None,
    limit: int,
) -> ApprovalList:
    query = select(Approval)
    if project_version_id is not None:
        query = query.where(Approval.project_version_id == project_version_id)
    if proof_item_version_id is not None:
        query = query.where(
            Approval.proof_item_version_id == proof_item_version_id
        )
    if status is not None:
        query = _status_filter(query, status, london_today())
    if cursor is not None:
        created_at, approval_id = decode_cursor(cursor)
        query = query.where(
            tuple_(Approval.created_at, Approval.id)
            < (created_at, approval_id)
        )
    query = query.order_by(Approval.created_at.desc(), Approval.id.desc())

    rows = list(await session.scalars(query.limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    today = london_today()
    next_cursor = (
        encode_cursor(rows[-1].created_at, rows[-1].id)
        if has_more and rows
        else None
    )
    return ApprovalList(
        items=[_approval_out(row, today) for row in rows],
        next_cursor=next_cursor,
    )


async def _require_evidence(
    session: AsyncSession, evidence_media_id: UUID
) -> None:
    await require_live_private_media(
        session,
        evidence_media_id,
        field="evidence_media_id",
        message="Choose live private evidence media.",
        lock=True,
    )


async def create_approval(
    session: AsyncSession, actor: User, payload: ApprovalCreate
) -> ApprovalOut:
    subject_attr, version_id = _subject(payload)
    version_model = (
        ProjectVersion
        if subject_attr == PROJECT_SUBJECT
        else ProofItemVersion
    )
    if (
        await session.scalar(
            select(version_model.id).where(version_model.id == version_id)
        )
        is None
    ):
        raise APIError(404, "not_found")

    await _require_evidence(session, payload.evidence_media_id)

    column = _subject_column(subject_attr)
    prior = await session.scalar(
        select(Approval)
        .where(column == version_id, Approval.revoked_at.is_(None))
        .with_for_update()
    )
    superseded_id: UUID | None = None
    if prior is not None:
        prior.revoked_at = datetime.now(UTC)
        superseded_id = prior.id
        await session.flush()
        await record_audit(
            session,
            action="approval.revoke",
            entity_type="approvals",
            entity_id=prior.id,
            actor_user_id=actor.id,
            summary="Client approval superseded.",
            changes={"reason": "superseded", subject_attr: str(version_id)},
        )

    approval = Approval(
        project_version_id=payload.project_version_id,
        proof_item_version_id=payload.proof_item_version_id,
        evidence_media_id=payload.evidence_media_id,
        approved_by=payload.approved_by,
        approved_on=payload.approved_on,
        expires_on=payload.expires_on,
    )
    session.add(approval)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(
            409,
            "invalid_state",
            message="This version already has an active approval.",
        ) from exc

    await record_audit(
        session,
        action="approval.record",
        entity_type="approvals",
        entity_id=approval.id,
        actor_user_id=actor.id,
        summary="Client approval recorded.",
        changes={
            subject_attr: str(version_id),
            "approved_on": payload.approved_on.isoformat(),
            "expires_on": (
                payload.expires_on.isoformat()
                if payload.expires_on is not None
                else None
            ),
            "evidence_media_id": str(payload.evidence_media_id),
            "superseded_approval_id": (
                str(superseded_id) if superseded_id is not None else None
            ),
        },
    )
    await _commit(session)
    await session.refresh(approval)
    return _approval_out(approval)


async def revoke_approval(
    session: AsyncSession, actor: User, approval_id: UUID
) -> ApprovalOut:
    approval = await session.scalar(
        select(Approval).where(Approval.id == approval_id).with_for_update()
    )
    if approval is None:
        raise APIError(404, "not_found")
    if approval.revoked_at is not None:
        raise APIError(409, "invalid_state")

    subject_attr = (
        PROJECT_SUBJECT
        if approval.project_version_id is not None
        else PROOF_SUBJECT
    )
    subject_id = getattr(approval, subject_attr)
    approval.revoked_at = datetime.now(UTC)
    await record_audit(
        session,
        action="approval.revoke",
        entity_type="approvals",
        entity_id=approval.id,
        actor_user_id=actor.id,
        summary="Client approval revoked.",
        changes={"reason": "manual", subject_attr: str(subject_id)},
    )
    await _commit(session)
    await session.refresh(approval)
    return _approval_out(approval)


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "invalid_state") from exc


__all__ = [
    "ApprovalLookup",
    "client_approval_error",
    "create_approval",
    "list_approvals",
    "load_approval_lookup",
    "load_approval_summaries",
    "load_client_approval_publish_state",
    "require_active_approval",
    "revoke_approval",
]
