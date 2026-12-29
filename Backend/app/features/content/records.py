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

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.contracts import UserSummary
from app.core.errors import APIError
from app.db.media_rules import translate_media_guard_error
from app.db.models import User
from app.features.approvals.policy import ApprovalPublishState
from app.features.approvals.schemas import ApprovalSummary
from app.features.approvals.service import load_approval_lookup
from app.features.content.collections.base import CollectionAdapter
from app.features.content.invariants import (
    published_category_ids,
    stored_version_payloads,
    version_data,
)
from app.features.content.publication import (
    category_dependency_block_reason,
    publication_gate_block_reason,
)
from app.features.content.schemas import (
    CollectionData,
    ContentItemDetail,
    ContentItemSummary,
    ContentStatus,
    ContentVersion,
    ContentVersionSummary,
    PublishBlockedReason,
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
    *,
    payload: BaseModel | None = None,
) -> ContentVersion:
    if payload is None:
        data = cast(
            CollectionData,
            await version_data(session, adapter, item, version),
        )
    else:
        data = cast(CollectionData, payload.model_dump(mode="json"))
    return ContentVersion(
        id=version.id,
        version_number=version.version_number,
        created_at=version.created_at,
        created_by=users.get(version.created_by_user_id),
        data=data,
    )


async def _load_versions_by_id(
    session: AsyncSession, adapter: CollectionAdapter, version_ids: set[UUID]
) -> dict[UUID, Any]:
    if not version_ids:
        return {}
    model = adapter.version_model
    rows = await session.scalars(
        select(model).where(model.id.in_(sorted(version_ids)))
    )
    return {row.id: row for row in rows}


def _draft_category_id(
    adapter: CollectionAdapter, draft: Any | None
) -> UUID | None:
    dependency = adapter.rules.category_dependency
    if dependency is None or draft is None:
        return None
    category_id = getattr(draft, dependency.version_attr)
    return category_id if isinstance(category_id, UUID) else None


def _draft_category_published(
    adapter: CollectionAdapter,
    draft: Any | None,
    ready_category_ids: set[UUID],
) -> bool:
    category_id = _draft_category_id(adapter, draft)
    return category_id is not None and category_id in ready_category_ids


def _draft_user_ids(adapter: CollectionAdapter, draft: Any | None) -> set[UUID]:
    if draft is None:
        return set()
    ids: set[UUID] = set()
    author_id = adapter.draft_author_id(draft)
    if author_id is not None:
        ids.add(author_id)
    approval_fields = adapter.staff_approval_fields(draft)
    if approval_fields is not None:
        ids.add(approval_fields[0])
    return ids


def _publish_blocked_reason(
    adapter: CollectionAdapter,
    item: Any,
    draft: Any | None,
    *,
    client_approval_state: ApprovalPublishState | None = None,
    category_published: bool = False,
    stored_version_valid: bool = True,
) -> PublishBlockedReason | None:
    if draft is None or item.draft_version_id is None:
        return "no_draft"
    if draft.id == item.published_version_id:
        return "already_published"
    if not stored_version_valid:
        return "invalid_stored_version"
    gate = adapter.rules.publication_gate
    if gate == "client_approval" and client_approval_state is None:
        client_approval_state = "required"
    gate_reason = publication_gate_block_reason(
        gate, draft, client_approval_state=client_approval_state
    )
    if gate_reason is not None:
        return gate_reason
    return category_dependency_block_reason(
        adapter.rules.category_dependency,
        draft,
        category_published=category_published,
    )


def item_summary(
    adapter: CollectionAdapter,
    item: Any,
    users: dict[UUID, UserSummary],
    approval: ApprovalSummary | None = None,
    *,
    draft: Any | None = None,
    client_approval_state: ApprovalPublishState | None = None,
    category_published: bool = False,
    stored_version_valid: bool = True,
) -> ContentItemSummary:
    draft_author_id = adapter.draft_author_id(draft) if draft is not None else None
    blocked_reason = _publish_blocked_reason(
        adapter,
        item,
        draft,
        client_approval_state=client_approval_state,
        category_published=category_published,
        stored_version_valid=stored_version_valid,
    )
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
        requires_staff_approval=adapter.requires_staff_approval,
        staff_approval=(
            adapter.staff_approval(draft, users) if draft is not None else None
        ),
        draft_author=(
            users.get(draft_author_id) if draft_author_id is not None else None
        ),
        can_publish=blocked_reason is None,
        publish_blocked_reason=blocked_reason,
    )


async def item_summaries(
    session: AsyncSession,
    adapter: CollectionAdapter,
    rows: list[Any],
) -> list[ContentItemSummary]:
    draft_versions = await _load_versions_by_id(
        session,
        adapter,
        {
            row.draft_version_id
            for row in rows
            if row.draft_version_id is not None
        },
    )
    draft_entries: list[tuple[Any, Any]] = []
    for row in rows:
        if row.draft_version_id is None:
            continue
        draft = draft_versions.get(row.draft_version_id)
        if draft is not None:
            draft_entries.append((row, draft))
    validated_drafts = await stored_version_payloads(
        session, adapter, draft_entries
    )
    invalid_version_ids = {
        version_id
        for version_id, result in validated_drafts.items()
        if isinstance(result, APIError)
    }
    user_ids: set[UUID] = {
        user_id
        for row in rows
        for user_id in (row.created_by_user_id, row.updated_by_user_id)
        if user_id is not None
    }
    for row in rows:
        draft = (
            draft_versions.get(row.draft_version_id)
            if row.draft_version_id is not None
            else None
        )
        user_ids.update(_draft_user_ids(adapter, draft))
    users = await user_map(session, user_ids)
    version_ids: set[UUID] = {
        value
        for row in rows
        if (value := row.draft_version_id or row.published_version_id)
        is not None
    }
    approvals = await load_approval_lookup(
        session, adapter.subject_attr, version_ids
    )
    category_ids: set[UUID] = set()
    for draft in draft_versions.values():
        category_id = _draft_category_id(adapter, draft)
        if category_id is not None:
            category_ids.add(category_id)
    ready_category_ids = await published_category_ids(session, category_ids)
    summaries: list[ContentItemSummary] = []
    for row in rows:
        draft = (
            draft_versions.get(row.draft_version_id)
            if row.draft_version_id is not None
            else None
        )
        summaries.append(
            item_summary(
                adapter,
                row,
                users,
                approvals.summaries.get(
                    row.draft_version_id or row.published_version_id
                ),
                draft=draft,
                client_approval_state=(
                    approvals.publish_states.get(row.draft_version_id)
                    if row.draft_version_id is not None
                    else None
                ),
                category_published=_draft_category_published(
                    adapter, draft, ready_category_ids
                ),
                stored_version_valid=(
                    draft is None or draft.id not in invalid_version_ids
                ),
            )
        )
    return summaries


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
    user_ids.update(_draft_user_ids(adapter, draft))
    users = await user_map(session, user_ids)
    approval_version_id = item.draft_version_id or item.published_version_id
    approvals = await load_approval_lookup(
        session,
        adapter.subject_attr,
        {approval_version_id} if approval_version_id is not None else set(),
    )
    category_published = False
    category_id = _draft_category_id(adapter, draft)
    if category_id is not None:
        ready_category_ids = await published_category_ids(
            session, {category_id}
        )
        category_published = category_id in ready_category_ids
    validation_entries: list[tuple[Any, Any]] = []
    seen_version_ids: set[UUID] = set()
    for version in (draft, published):
        if version is not None and version.id not in seen_version_ids:
            validation_entries.append((item, version))
            seen_version_ids.add(version.id)
    validations = await stored_version_payloads(
        session, adapter, validation_entries
    )
    draft_result = validations.get(draft.id) if draft is not None else None
    published_result = (
        validations.get(published.id) if published is not None else None
    )
    summary = item_summary(
        adapter,
        item,
        users,
        approvals.summaries.get(approval_version_id),
        draft=draft,
        client_approval_state=(
            approvals.publish_states.get(draft.id)
            if draft is not None
            else None
        ),
        category_published=category_published,
        stored_version_valid=not isinstance(draft_result, APIError),
    )
    if isinstance(draft_result, APIError):
        raise draft_result
    if isinstance(published_result, APIError):
        raise published_result
    return ContentItemDetail(
        **summary.model_dump(),
        draft=(
            await content_version(
                session, adapter, item, draft, users, payload=draft_result
            )
            if draft is not None
            else None
        ),
        published=(
            await content_version(
                session, adapter, item, published, users, payload=published_result
            )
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
