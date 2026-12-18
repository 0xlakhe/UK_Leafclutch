"""Admin content workflow over the collection adapter seam.

Draft versions are immutable inserts, the identity owns the draft and published
pointers, and the published pointer only moves after the stored payload has been
validated. Every mutation writes an append-only audit row with version metadata
only; payload copy never reaches ``summary`` or ``changes``.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.contracts import UserSummary
from app.core.errors import APIError
from app.db.models import User
from app.features.audit.service import record_audit
from app.features.content.collections.base import CollectionAdapter
from app.features.content.common import (
    _build_detail,
    _commit,
    _content_version,
    _expected_version,
    _load_version,
    _next_version_number,
    _now,
    _require_item,
    _store_version,
    _touch,
)
from app.features.content.invariants import (
    prepare_payload,
    validate_delete,
    validate_draft,
    version_payload,
)
from app.features.content.schemas import (
    ContentCreate,
    ContentItemDetail,
    ContentVersion,
)


async def create_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    payload: ContentCreate,
) -> ContentItemDetail:
    if adapter.fixed:
        raise APIError(
            422,
            "validation_error",
            fields={
                "collection": (
                    f"{adapter.name} records are fixed and cannot be created."
                )
            },
        )

    data = payload.data
    prepared = prepare_payload(adapter, None, data)
    await validate_draft(session, adapter, prepared)

    identity = adapter.build_identity(payload.slug, actor.id, payload.kind)
    identity.created_by_user_id = actor.id
    identity.updated_by_user_id = actor.id
    _touch(identity, actor)
    if adapter.ordered:
        current = await session.scalar(
            select(func.max(adapter.identity_model.published_sort_order))
        )
        position = (current or 0) + 1
        identity.draft_sort_order = position
        identity.published_sort_order = position
    session.add(identity)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(
            409,
            "invalid_state",
            message="A live record already uses this key.",
        ) from exc

    version = adapter.build_version(identity, 1, prepared, actor.id)
    await _store_version(session, adapter, identity, version, prepared)

    identity.draft_version_id = version.id
    identity.draft_state = "draft"
    _touch(identity, actor)
    await record_audit(
        session,
        action="content.create",
        entity_type=adapter.entity_type,
        entity_id=identity.id,
        actor_user_id=actor.id,
        summary="Content identity and first draft created.",
        changes={
            "version_id": str(version.id),
            "version_number": version.version_number,
            "item_key": adapter.identity_key(identity),
        },
        created_at=identity.updated_at,
    )
    await _commit(session)
    return await _build_detail(session, adapter, identity)


async def save_draft(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
    data: Any,
    *,
    expected_version_id: UUID | None,
    if_match: str | None,
) -> ContentVersion:
    expected = _expected_version(expected_version_id, if_match)
    item = await _require_item(session, adapter, item_id, lock=True)
    if item.draft_version_id != expected:
        raise APIError(409, "version_conflict")

    payload = prepare_payload(adapter, item, data)
    await validate_draft(session, adapter, payload)
    version = adapter.build_version(
        item,
        await _next_version_number(session, adapter, item.id),
        payload,
        actor.id,
    )
    await _store_version(session, adapter, item, version, payload)

    item.draft_version_id = version.id
    item.draft_state = "draft"
    _touch(item, actor)
    await record_audit(
        session,
        action="content.draft",
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary="Draft version saved.",
        changes={
            "version_id": str(version.id),
            "version_number": version.version_number,
            "section_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await _commit(session)
    await session.refresh(version)

    users = {actor.id: UserSummary(id=actor.id, name=actor.name)}
    return await _content_version(session, adapter, item, version, users)


async def submit_review(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
) -> ContentItemDetail:
    item = await _require_item(session, adapter, item_id, lock=True)
    if item.draft_version_id is None:
        raise APIError(409, "invalid_state")
    if item.draft_state == "in_review":
        raise APIError(409, "invalid_state")
    version = await _load_version(
        session, adapter, item, item.draft_version_id
    )
    await version_payload(session, adapter, item, version)

    item.draft_state = "in_review"
    _touch(item, actor)
    await record_audit(
        session,
        action="content.submit",
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary="Draft submitted for review.",
        changes={
            "version_id": str(version.id),
            "version_number": version.version_number,
            "section_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await _commit(session)
    return await _build_detail(session, adapter, item)


async def delete_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
) -> None:
    item = await _require_item(session, adapter, item_id, lock=True)
    if adapter.fixed:
        raise APIError(409, "invalid_state")
    await validate_delete(session, adapter, item)
    if item.published_version_id is not None:
        raise APIError(
            409,
            "invalid_state",
            message="Unpublish this item before deleting it.",
        )
    item.deleted_at = _now()
    _touch(item, actor)
    await record_audit(
        session,
        action="content.delete",
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary="Content item soft-deleted.",
        changes={"item_key": adapter.identity_key(item)},
        created_at=item.updated_at,
    )
    await _commit(session)
