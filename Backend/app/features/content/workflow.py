"""Admin content mutation workflow over the collection adapter seam.

Draft versions are immutable inserts, the identity owns the draft and published
pointers, and the published pointer only moves after the stored payload has been
validated. Every mutation writes an append-only audit row with version metadata
only; payload copy never reaches ``summary`` or ``changes``.

Locking, immutable version storage, pointer/state transitions, audit rows,
commit, detail assembly and post-commit revalidation live here. Read use cases
stay in ``queries.py`` and share only ``records.py`` helpers.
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
from app.features.content.invariants import (
    prepare_payload,
    validate_delete,
    validate_draft,
    validate_publish,
    validate_unpublish,
    version_payload,
)
from app.features.content.records import (
    build_detail,
    commit,
    content_version,
    expected_version,
    item_summaries,
    load_version,
    next_version_number,
    now,
    require_item,
    store_version,
    touch,
)
from app.features.content.revalidation import Revalidator, revalidate_safely
from app.features.content.schemas import (
    ContentCreate,
    ContentItemDetail,
    ContentItemList,
    ContentVersion,
    OrderItem,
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
    touch(identity, actor)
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
    await store_version(session, adapter, identity, version, prepared)

    identity.draft_version_id = version.id
    identity.draft_state = "draft"
    touch(identity, actor)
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
    await commit(session)
    return await build_detail(session, adapter, identity)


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
    expected = expected_version(expected_version_id, if_match)
    item = await require_item(session, adapter, item_id, lock=True)
    if item.draft_version_id != expected:
        raise APIError(409, "version_conflict")

    payload = prepare_payload(adapter, item, data)
    await validate_draft(session, adapter, payload)
    version = adapter.build_version(
        item,
        await next_version_number(session, adapter, item.id),
        payload,
        actor.id,
    )
    await store_version(session, adapter, item, version, payload)

    item.draft_version_id = version.id
    item.draft_state = "draft"
    touch(item, actor)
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
    await commit(session)
    await session.refresh(version)

    users = {actor.id: UserSummary(id=actor.id, name=actor.name)}
    return await content_version(session, adapter, item, version, users)


async def submit_review(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
) -> ContentItemDetail:
    item = await require_item(session, adapter, item_id, lock=True)
    if item.draft_version_id is None:
        raise APIError(409, "invalid_state")
    if item.draft_state == "in_review":
        raise APIError(409, "invalid_state")
    version = await load_version(
        session, adapter, item, item.draft_version_id
    )
    await version_payload(session, adapter, item, version)

    item.draft_state = "in_review"
    touch(item, actor)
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
    await commit(session)
    return await build_detail(session, adapter, item)


async def delete_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
) -> None:
    item = await require_item(session, adapter, item_id, lock=True)
    if adapter.fixed:
        raise APIError(409, "invalid_state")
    if actor.role != "Admin":
        if item.published_version_id is not None:
            raise APIError(
                409,
                "invalid_state",
                message="Unpublish this item before deleting it.",
            )
        if item.draft_state != "draft":
            raise APIError(
                409,
                "invalid_state",
                message="Save a draft change before deleting an item in review.",
            )
        if item.created_by_user_id != actor.id:
            raise APIError(403, "forbidden")
    await validate_delete(session, adapter, item)
    if item.published_version_id is not None:
        raise APIError(
            409,
            "invalid_state",
            message="Unpublish this item before deleting it.",
        )
    item.deleted_at = now()
    touch(item, actor)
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
    await commit(session)


async def publish_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    revalidator: Revalidator,
    actor: User,
    item_id: UUID,
    version_id: UUID | None,
) -> ContentItemDetail:
    item = await require_item(session, adapter, item_id, lock=True)
    target_id = version_id or item.draft_version_id
    if target_id is None:
        raise APIError(409, "invalid_state")
    target = await load_version(session, adapter, item, target_id)
    if target.id == item.published_version_id:
        raise APIError(409, "invalid_state")
    await version_payload(session, adapter, item, target)
    await validate_publish(session, adapter, item, target)

    previous_version_id = item.published_version_id
    item.published_version_id = target.id
    item.draft_state = "draft"
    touch(item, actor)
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
    await commit(session)
    detail = await build_detail(session, adapter, item)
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
    item = await require_item(session, adapter, item_id, lock=True)
    if item.published_version_id is None:
        raise APIError(409, "invalid_state")
    live = await load_version(
        session, adapter, item, item.published_version_id
    )
    payload = await version_payload(session, adapter, item, live)
    await validate_unpublish(session, adapter, item)

    draft = adapter.build_version(
        item,
        await next_version_number(session, adapter, item.id),
        payload.model_dump(mode="json"),
        actor.id,
    )
    await store_version(
        session, adapter, item, draft, payload.model_dump(mode="json")
    )

    former_version_id = item.published_version_id
    item.published_version_id = None
    item.draft_version_id = draft.id
    item.draft_state = "draft"
    touch(item, actor)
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
    await commit(session)
    detail = await build_detail(session, adapter, item)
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
    item = await require_item(session, adapter, item_id, lock=True)
    if item.published_version_id is None:
        raise APIError(409, "invalid_state")
    published = await load_version(
        session, adapter, item, item.published_version_id
    )
    target = await load_version(session, adapter, item, version_id)
    if target.version_number >= published.version_number:
        raise APIError(409, "invalid_state")
    await version_payload(session, adapter, item, target)
    await validate_publish(session, adapter, item, target)

    item.published_version_id = target.id
    item.draft_state = "draft"
    touch(item, actor)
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
    await commit(session)
    detail = await build_detail(session, adapter, item)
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
        touch(item, actor)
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
    await commit(session)

    ordered = list(
        await session.scalars(
            select(model)
            .where(model.deleted_at.is_(None))
            .order_by(*adapter.list_order.order_by)
        )
    )
    return ContentItemList(
        items=await item_summaries(session, adapter, ordered),
        next_cursor=None,
    )


async def _store_approved_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item: Any,
    version: Any,
    *,
    action: str,
    summary: str,
) -> ContentItemDetail:
    """Clone the approved version with its approval fields and audit it."""
    payload = await version_payload(session, adapter, item, version)
    approved = adapter.build_approved_version(
        item,
        await next_version_number(session, adapter, item.id),
        payload.model_dump(mode="json"),
        actor.id,
        version,
    )
    await store_version(
        session, adapter, item, approved, payload.model_dump(mode="json")
    )

    item.draft_version_id = approved.id
    item.draft_state = "draft"
    touch(item, actor)
    await record_audit(
        session,
        action=action,
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary=summary,
        changes={
            "source_version_id": str(version.id),
            "source_version_number": version.version_number,
            "version_id": str(approved.id),
            "version_number": approved.version_number,
            "item_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await commit(session)
    return await build_detail(session, adapter, item)


async def approve_legal_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
    version_id: UUID,
) -> ContentItemDetail:
    if adapter.name != "legal-pages":
        raise APIError(404, "not_found")
    item = await require_item(session, adapter, item_id, lock=True)
    version = await load_version(session, adapter, item, version_id)
    if item.draft_version_id != version_id:
        raise APIError(
            409,
            "invalid_state",
            message="Only the current draft can be approved.",
        )
    if version.author_id == actor.id:
        raise APIError(
            409,
            "invalid_state",
            message="The approver must differ from the author.",
        )
    return await _store_approved_version(
        session,
        adapter,
        actor,
        item,
        version,
        action="legal.approve",
        summary="Legal version approved.",
    )


async def approve_product_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
    version_id: UUID,
) -> ContentItemDetail:
    if adapter.name != "products":
        raise APIError(404, "not_found")
    item = await require_item(session, adapter, item_id, lock=True)
    version = await load_version(session, adapter, item, version_id)
    if item.draft_version_id != version_id:
        raise APIError(
            409,
            "invalid_state",
            message="Only the current draft can be approved.",
        )
    return await _store_approved_version(
        session,
        adapter,
        actor,
        item,
        version,
        action="product.approve",
        summary="Product version approved for UK sale or demo.",
    )
