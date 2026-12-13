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

from app.core.errors import APIError
from app.features.audit.service import record_audit
from app.features.content.collections.base import CollectionAdapter
from app.features.content.common import (
    _build_detail,
    _commit,
    _content_version,
    _expected_version,
    _item_summaries,
    _load_version,
    _next_version_number,
    _now,
    _require_item,
    _store_version,
    _touch,
)
from app.features.content.revalidation import Revalidator, revalidate_safely
from app.features.content.schemas import (
    ContentCreate,
    ContentItemDetail,
    ContentItemList,
    ContentVersion,
    OrderItem,
    UserSummary,
)
from app.models import User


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
    prepared = adapter.prepare_payload(None, data)
    await adapter.validate_draft(session, None, prepared)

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

    payload = adapter.prepare_payload(item, data)
    await adapter.validate_draft(session, item, payload)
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
    await adapter.validate_version(session, item, version)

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


async def publish_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    revalidator: Revalidator,
    actor: User,
    item_id: UUID,
    version_id: UUID | None,
) -> ContentItemDetail:
    item = await _require_item(session, adapter, item_id, lock=True)
    target_id = version_id or item.draft_version_id
    if target_id is None:
        raise APIError(409, "invalid_state")
    target = await _load_version(session, adapter, item, target_id)
    if target.id == item.published_version_id:
        raise APIError(409, "invalid_state")
    await adapter.validate_version(session, item, target)
    await adapter.validate_publish(session, item, target)

    previous_version_id = item.published_version_id
    item.published_version_id = target.id
    item.draft_state = "draft"
    _touch(item, actor)
    await record_audit(
        session,
        action="content.publish",
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary="Section published.",
        changes={
            "version_id": str(target.id),
            "version_number": target.version_number,
            "previous_version_id": (
                str(previous_version_id)
                if previous_version_id is not None
                else None
            ),
            "section_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await _commit(session)
    detail = await _build_detail(session, adapter, item)
    await revalidate_safely(
        revalidator,
        collection=adapter.name,
        entity_id=item.id,
        version_id=target.id,
        action="publish",
    )
    return detail


async def unpublish_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    revalidator: Revalidator,
    actor: User,
    item_id: UUID,
) -> ContentItemDetail:
    item = await _require_item(session, adapter, item_id, lock=True)
    if item.published_version_id is None:
        raise APIError(409, "invalid_state")
    live = await _load_version(
        session, adapter, item, item.published_version_id
    )
    payload = await adapter.validate_version(session, item, live)
    await adapter.check_unpublish(session, item)

    draft = adapter.build_version(
        item,
        await _next_version_number(session, adapter, item.id),
        payload.model_dump(mode="json"),
        actor.id,
    )
    await _store_version(
        session, adapter, item, draft, payload.model_dump(mode="json")
    )

    former_version_id = item.published_version_id
    item.published_version_id = None
    item.draft_version_id = draft.id
    item.draft_state = "draft"
    _touch(item, actor)
    await record_audit(
        session,
        action="content.unpublish",
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary="Section unpublished.",
        changes={
            "former_version_id": str(former_version_id),
            "former_version_number": live.version_number,
            "draft_version_id": str(draft.id),
            "draft_version_number": draft.version_number,
            "section_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await _commit(session)
    detail = await _build_detail(session, adapter, item)
    await revalidate_safely(
        revalidator,
        collection=adapter.name,
        entity_id=item.id,
        version_id=None,
        action="unpublish",
    )
    return detail


async def rollback_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    revalidator: Revalidator,
    actor: User,
    item_id: UUID,
    version_id: UUID,
) -> ContentItemDetail:
    item = await _require_item(session, adapter, item_id, lock=True)
    if item.published_version_id is None:
        raise APIError(409, "invalid_state")
    published = await _load_version(
        session, adapter, item, item.published_version_id
    )
    target = await _load_version(session, adapter, item, version_id)
    if target.version_number >= published.version_number:
        raise APIError(409, "invalid_state")
    await adapter.validate_version(session, item, target)
    await adapter.validate_publish(session, item, target)

    item.published_version_id = target.id
    item.draft_state = "draft"
    _touch(item, actor)
    await record_audit(
        session,
        action="content.rollback",
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary="Section rolled back.",
        changes={
            "from_version_id": str(published.id),
            "from_version_number": published.version_number,
            "to_version_id": str(target.id),
            "to_version_number": target.version_number,
            "section_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await _commit(session)
    detail = await _build_detail(session, adapter, item)
    await revalidate_safely(
        revalidator,
        collection=adapter.name,
        entity_id=item.id,
        version_id=target.id,
        action="rollback",
    )
    return detail


async def order_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    items: list[OrderItem],
) -> ContentItemList:
    if not adapter.ordered:
        raise APIError(409, "invalid_state")
    ids = [item.id for item in items]
    positions = [item.position for item in items]
    if len(set(ids)) != len(ids) or len(set(positions)) != len(positions):
        raise APIError(
            422,
            "validation_error",
            fields={
                "items": "Each item and position may appear only once.",
            },
        )

    model = adapter.identity_model
    rows = list(
        await session.scalars(
            select(model)
            .where(model.id.in_(ids), model.deleted_at.is_(None))
            .order_by(model.id)
            .with_for_update()
        )
    )
    if len(rows) != len(ids):
        raise APIError(404, "not_found")

    by_id = {row.id: row for row in rows}
    for requested in items:
        item = by_id[requested.id]
        previous = item.published_sort_order
        item.draft_sort_order = requested.position
        item.published_sort_order = requested.position
        _touch(item, actor)
        await record_audit(
            session,
            action="content.order",
            entity_type=adapter.entity_type,
            entity_id=item.id,
            actor_user_id=actor.id,
            summary="Collection order published.",
            changes={
                "position": requested.position,
                "previous_position": previous,
                "item_key": adapter.identity_key(item),
            },
            created_at=item.updated_at,
        )
    await _commit(session)

    ordered = list(
        await session.scalars(
            select(model)
            .where(model.deleted_at.is_(None))
            .order_by(*adapter.list_order())
        )
    )
    return ContentItemList(
        items=await _item_summaries(session, adapter, ordered),
        next_cursor=None,
    )


async def delete_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
) -> None:
    item = await _require_item(session, adapter, item_id, lock=True)
    if adapter.fixed:
        raise APIError(409, "invalid_state")
    await adapter.check_delete(session, item)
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
