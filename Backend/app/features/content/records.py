"""Shared content record hydration and transaction helpers.

Draft versions are immutable inserts, the identity owns the draft and published
pointers, and the published pointer only moves after the stored payload has been
validated. Every mutation writes an append-only audit row with version metadata
only; payload copy never reaches ``summary`` or ``changes``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.contracts import UserSummary
from app.core.errors import APIError
from app.db.media_rules import translate_media_guard_error
from app.db.models import User
from app.features.approvals.schemas import ApprovalSummary
from app.features.approvals.service import load_approval_summaries
from app.features.content.collections.base import CollectionAdapter
from app.features.content.invariants import version_data
from app.features.content.schemas import (
    CollectionData,
    ContentItemDetail,
    ContentItemSummary,
    ContentStatus,
    ContentVersion,
    ContentVersionSummary,
)


def now() -> datetime:
    return datetime.now(UTC)


def _parse_if_match(value: str) -> UUID:
    token = value.strip()
    if token.startswith("W/"):
        token = token[2:].strip()
    token = token.strip('"')
    try:
        return UUID(token)
    except ValueError as exc:
        raise APIError(
            422,
            "validation_error",
            fields={"If-Match": "Enter the draft version id."},
        ) from exc


def expected_version(
    body_expected: UUID | None, if_match: str | None
) -> UUID | None:
    header = _parse_if_match(if_match) if if_match is not None else None
    if (
        header is not None
        and body_expected is not None
        and header != body_expected
    ):
        raise APIError(
            422,
            "validation_error",
            fields={
                "If-Match": "The header and expected_version_id must match."
            },
        )
    return body_expected if body_expected is not None else header


async def user_map(
    session: AsyncSession, user_ids: set[UUID]
) -> dict[UUID, UserSummary]:
    if not user_ids:
        return {}
    rows = (
        await session.execute(
            select(User.id, User.name).where(User.id.in_(user_ids))
        )
    ).all()
    return {
        row.id: UserSummary(id=row.id, name=row.name) for row in rows
    }


async def require_item(
    session: AsyncSession,
    adapter: CollectionAdapter,
    item_id: UUID,
    *,
    lock: bool = False,
) -> Any:
    model = adapter.identity_model
    query = select(model).where(
        model.id == item_id, model.deleted_at.is_(None)
    )
    if lock:
        query = query.with_for_update()
    item = await session.scalar(query)
    if item is None:
        raise APIError(404, "not_found")
    return item


async def load_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    item: Any,
    version_id: UUID,
) -> Any:
    model = adapter.version_model
    identity_column = getattr(model, adapter.version_identity_attr)
    version = await session.scalar(
        select(model).where(model.id == version_id, identity_column == item.id)
    )
    if version is None:
        raise APIError(404, "not_found")
    return version


async def next_version_number(
    session: AsyncSession, adapter: CollectionAdapter, item_id: UUID
) -> int:
    model = adapter.version_model
    identity_column = getattr(model, adapter.version_identity_attr)
    current = await session.scalar(
        select(func.max(model.version_number)).where(
            identity_column == item_id
        )
    )
    return (current or 0) + 1


def touch(item: Any, actor: User) -> None:
    item.updated_at = now()
    item.updated_by_user_id = actor.id


async def store_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    identity: Any,
    version: Any,
    payload: dict[str, Any],
) -> None:
    session.add(version)
    try:
        await session.flush()
        rows = adapter.build_version_rows(identity, version, payload)
        if rows:
            session.add_all(rows)
            await session.flush()
    except DBAPIError as exc:
        await session.rollback()
        translated = translate_media_guard_error(exc)
        if translated is not None:
            raise translated from exc
        if isinstance(exc, IntegrityError):
            raise APIError(409, "version_conflict") from exc
        raise


def version_summary(
    version: Any, users: dict[UUID, UserSummary]
) -> ContentVersionSummary:
    return ContentVersionSummary(
        id=version.id,
        version_number=version.version_number,
        created_at=version.created_at,
        created_by=users.get(version.created_by_user_id),
    )


async def content_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    item: Any,
    version: Any,
    users: dict[UUID, UserSummary],
) -> ContentVersion:
    return ContentVersion(
        id=version.id,
        version_number=version.version_number,
        created_at=version.created_at,
        created_by=users.get(version.created_by_user_id),
        data=cast(
            CollectionData, await version_data(session, adapter, item, version)
        ),
    )


def item_summary(
    adapter: CollectionAdapter,
    item: Any,
    users: dict[UUID, UserSummary],
    approval: ApprovalSummary | None = None,
) -> ContentItemSummary:
    return ContentItemSummary(
        id=item.id,
        collection=adapter.name,
        slug=getattr(item, "slug", None),
        key=adapter.identity_key(item),
        kind=getattr(item, "kind", None),
        draft_state=cast(ContentStatus, item.draft_state),
        draft_version_id=item.draft_version_id,
        published_version_id=item.published_version_id,
        approval=approval,
        created_by=users.get(item.created_by_user_id),
        updated_at=item.updated_at,
        updated_by=users.get(item.updated_by_user_id),
    )


async def item_summaries(
    session: AsyncSession,
    adapter: CollectionAdapter,
    rows: list[Any],
) -> list[ContentItemSummary]:
    users = await user_map(
        session,
        {
            user_id
            for row in rows
            for user_id in (row.created_by_user_id, row.updated_by_user_id)
            if user_id is not None
        },
    )
    version_ids: set[UUID] = {
        value
        for row in rows
        if (value := row.draft_version_id or row.published_version_id)
        is not None
    }
    approvals = await load_approval_summaries(
        session, adapter.subject_attr, version_ids
    )
    return [
        item_summary(
            adapter,
            row,
            users,
            approvals.get(row.draft_version_id or row.published_version_id),
        )
        for row in rows
    ]


async def build_detail(
    session: AsyncSession, adapter: CollectionAdapter, item: Any
) -> ContentItemDetail:
    draft = (
        await load_version(session, adapter, item, item.draft_version_id)
        if item.draft_version_id is not None
        else None
    )
    published = (
        await load_version(
            session, adapter, item, item.published_version_id
        )
        if item.published_version_id is not None
        else None
    )
    user_ids = {
        value
        for value in (
            item.created_by_user_id,
            item.updated_by_user_id,
            draft.created_by_user_id if draft is not None else None,
            published.created_by_user_id if published is not None else None,
        )
        if value is not None
    }
    users = await user_map(session, user_ids)
    approval_version_id = item.draft_version_id or item.published_version_id
    approvals = await load_approval_summaries(
        session,
        adapter.subject_attr,
        {approval_version_id} if approval_version_id is not None else set(),
    )
    summary = item_summary(
        adapter, item, users, approvals.get(approval_version_id)
    )
    return ContentItemDetail(
        **summary.model_dump(),
        draft=(
            await content_version(session, adapter, item, draft, users)
            if draft is not None
            else None
        ),
        published=(
            await content_version(session, adapter, item, published, users)
            if published is not None
            else None
        ),
    )


async def commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "version_conflict") from exc
