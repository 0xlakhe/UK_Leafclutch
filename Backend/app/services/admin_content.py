"""Admin content workflow over the collection adapter seam.

The router resolves a collection adapter and the service here owns the shared
lifecycle: draft versions are immutable inserts, the identity owns the draft and
published pointers, and the published pointer only moves after the stored
payload has been validated. Every mutation writes an append-only audit row with
version metadata only; payload copy never reaches ``summary`` or ``changes``.

Publish, unpublish and rollback commit before the private Next.js revalidation
hook runs. A hook failure is logged and does not undo the committed change.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.pagination import (
    decode_cursor,
    decode_offset_cursor,
    encode_cursor,
    encode_offset_cursor,
)
from app.models import User
from app.schemas.admin_content import (
    ApprovalSummary,
    CollectionData,
    ContentCreate,
    ContentItemDetail,
    ContentItemList,
    ContentItemSummary,
    ContentStatus,
    ContentVersion,
    ContentVersionList,
    ContentVersionSummary,
    OrderItem,
    UserSummary,
)
from app.services.approvals import load_approval_summaries
from app.services.audit import record_audit
from app.services.content_registry import CollectionAdapter
from app.services.revalidation import Revalidator, revalidate_safely

StatusFilter = Literal["draft", "in_review", "published", "unpublished"]


def _now() -> datetime:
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


def _expected_version(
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


async def _user_map(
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


async def _require_item(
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


async def _load_version(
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


async def _next_version_number(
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


def _touch(item: Any, actor: User) -> None:
    item.updated_at = _now()
    item.updated_by_user_id = actor.id


def _is_deleted_media_reference(exc: DBAPIError) -> bool:
    return "cannot be referenced because it is deleted" in str(
        getattr(exc, "orig", exc)
    )


async def _store_version(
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
        if _is_deleted_media_reference(exc):
            raise APIError(
                422,
                "validation_error",
                fields={"data": "Choose live media for this content."},
            ) from exc
        if isinstance(exc, IntegrityError):
            raise APIError(409, "version_conflict") from exc
        raise


def _version_summary(
    version: Any, users: dict[UUID, UserSummary]
) -> ContentVersionSummary:
    return ContentVersionSummary(
        id=version.id,
        version_number=version.version_number,
        created_at=version.created_at,
        created_by=users.get(version.created_by_user_id),
    )


async def _content_version(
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
            CollectionData, await adapter.version_data(session, item, version)
        ),
    )


def _item_summary(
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
        updated_at=item.updated_at,
        updated_by=users.get(item.updated_by_user_id),
    )


async def _item_summaries(
    session: AsyncSession,
    adapter: CollectionAdapter,
    rows: list[Any],
) -> list[ContentItemSummary]:
    users = await _user_map(
        session,
        {
            row.updated_by_user_id
            for row in rows
            if row.updated_by_user_id is not None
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
        _item_summary(
            adapter,
            row,
            users,
            approvals.get(row.draft_version_id or row.published_version_id),
        )
        for row in rows
    ]


async def _build_detail(
    session: AsyncSession, adapter: CollectionAdapter, item: Any
) -> ContentItemDetail:
    draft = (
        await _load_version(session, adapter, item, item.draft_version_id)
        if item.draft_version_id is not None
        else None
    )
    published = (
        await _load_version(
            session, adapter, item, item.published_version_id
        )
        if item.published_version_id is not None
        else None
    )
    user_ids = {
        value
        for value in (
            item.updated_by_user_id,
            draft.created_by_user_id if draft is not None else None,
            published.created_by_user_id if published is not None else None,
        )
        if value is not None
    }
    users = await _user_map(session, user_ids)
    approval_version_id = item.draft_version_id or item.published_version_id
    approvals = await load_approval_summaries(
        session,
        adapter.subject_attr,
        {approval_version_id} if approval_version_id is not None else set(),
    )
    summary = _item_summary(
        adapter, item, users, approvals.get(approval_version_id)
    )
    return ContentItemDetail(
        **summary.model_dump(),
        draft=(
            await _content_version(session, adapter, item, draft, users)
            if draft is not None
            else None
        ),
        published=(
            await _content_version(session, adapter, item, published, users)
            if published is not None
            else None
        ),
    )


async def list_content(
    session: AsyncSession,
    adapter: CollectionAdapter,
    *,
    status: StatusFilter | None,
    q: str | None,
    category_id: UUID | None = None,
    kind: str | None = None,
    cursor: str | None,
    limit: int,
) -> ContentItemList:
    model = adapter.identity_model
    query = select(model).where(model.deleted_at.is_(None))
    if status is not None:
        query = adapter.apply_status(query, status)
    if q and q.strip():
        query = adapter.apply_search(query, q)
    if category_id is not None:
        query = adapter.apply_category(query, category_id)
    if kind is not None:
        query = adapter.apply_kind(query, kind)
    query = query.order_by(*adapter.list_order())

    offset = decode_offset_cursor(cursor) if cursor is not None else 0
    rows = list(
        await session.scalars(query.offset(offset).limit(limit + 1))
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_offset_cursor(offset + len(rows))
        if has_more and rows
        else None
    )
    return ContentItemList(
        items=await _item_summaries(session, adapter, rows),
        next_cursor=next_cursor,
    )


async def get_content_detail(
    session: AsyncSession, adapter: CollectionAdapter, item_id: UUID
) -> ContentItemDetail:
    item = await _require_item(session, adapter, item_id)
    return await _build_detail(session, adapter, item)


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
    payload = await adapter.validate_version(session, item, version)
    approved = adapter.build_approved_version(
        item,
        await _next_version_number(session, adapter, item.id),
        payload.model_dump(mode="json"),
        actor.id,
        version,
    )
    await _store_version(
        session, adapter, item, approved, payload.model_dump(mode="json")
    )

    item.draft_version_id = approved.id
    item.draft_state = "draft"
    _touch(item, actor)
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
    await _commit(session)
    return await _build_detail(session, adapter, item)


async def approve_legal_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
    version_id: UUID,
) -> ContentItemDetail:
    if adapter.name != "legal-pages":
        raise APIError(404, "not_found")
    item = await _require_item(session, adapter, item_id, lock=True)
    version = await _load_version(session, adapter, item, version_id)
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
    item = await _require_item(session, adapter, item_id, lock=True)
    version = await _load_version(session, adapter, item, version_id)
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


async def list_versions(
    session: AsyncSession,
    adapter: CollectionAdapter,
    item_id: UUID,
    *,
    cursor: str | None,
    limit: int,
) -> ContentVersionList:
    item = await _require_item(session, adapter, item_id)
    model = adapter.version_model
    identity_column = getattr(model, adapter.version_identity_attr)
    query = select(model).where(identity_column == item.id)
    if cursor is not None:
        created_at, version_row_id = decode_cursor(cursor)
        query = query.where(
            tuple_(model.created_at, model.id)
            < (created_at, version_row_id)
        )
    query = query.order_by(model.created_at.desc(), model.id.desc())

    rows = list(await session.scalars(query.limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    users = await _user_map(
        session,
        {
            row.created_by_user_id
            for row in rows
            if row.created_by_user_id is not None
        },
    )
    next_cursor = (
        encode_cursor(rows[-1].created_at, rows[-1].id)
        if has_more and rows
        else None
    )
    return ContentVersionList(
        items=[_version_summary(row, users) for row in rows],
        next_cursor=next_cursor,
    )


async def get_content_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    item_id: UUID,
    version_id: UUID,
) -> ContentVersion:
    item = await _require_item(session, adapter, item_id)
    version = await _load_version(session, adapter, item, version_id)
    users = set()
    if version.created_by_user_id is not None:
        users.add(version.created_by_user_id)
    return await _content_version(
        session, adapter, item, version, await _user_map(session, users)
    )


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "version_conflict") from exc


__all__ = [
    "approve_legal_version",
    "approve_product_version",
    "create_content",
    "delete_content",
    "get_content_detail",
    "get_content_version",
    "list_content",
    "list_versions",
    "order_content",
    "publish_content",
    "rollback_content",
    "save_draft",
    "submit_review",
    "unpublish_content",
]
