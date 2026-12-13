"""Admin content workflow over the collection adapter seam.

Draft versions are immutable inserts, the identity owns the draft and published
pointers, and the published pointer only moves after the stored payload has been
validated. Every mutation writes an append-only audit row with version metadata
only; payload copy never reaches ``summary`` or ``changes``.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import (
    decode_cursor,
    decode_offset_cursor,
    encode_cursor,
    encode_offset_cursor,
)
from app.features.content.collections.base import CollectionAdapter
from app.features.content.common import (
    _build_detail,
    _content_version,
    _item_summaries,
    _load_version,
    _require_item,
    _user_map,
    _version_summary,
)
from app.features.content.schemas import (
    ContentItemDetail,
    ContentItemList,
    ContentVersion,
    ContentVersionList,
)

StatusFilter = Literal["draft", "in_review", "published", "unpublished"]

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
