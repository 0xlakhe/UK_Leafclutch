"""Media list, detail and signed URL reads."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.models import Media
from app.features.media.responses import (
    _media_response,
    _uploader_map,
    _uploader_summary,
)
from app.features.media.schemas import MediaList, MediaOut, SignedUrl, Visibility
from app.features.media.storage import StorageAdapter, StorageUnavailableError


async def get_signed_url(
    session: AsyncSession,
    adapter: StorageAdapter,
    media_id: UUID,
    *,
    expires_in: int,
) -> SignedUrl:
    media = await session.scalar(
        select(Media).where(
            Media.id == media_id, Media.deleted_at.is_(None)
        )
    )
    if media is None:
        raise APIError(404, "not_found")

    if media.visibility == "public":
        return SignedUrl(
            url=adapter.public_url(
                bucket=media.bucket, object_key=media.object_key
            ),
            expires_at=None,
        )

    try:
        url = await adapter.signed_download_url(
            bucket=media.bucket,
            object_key=media.object_key,
            expires_in=expires_in,
        )
    except StorageUnavailableError as exc:
        raise APIError(503, "dependency_unavailable") from exc
    return SignedUrl(
        url=url,
        expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_condition(q: str):
    needle = f"%{_escape_like(q.strip().lower())}%"
    return or_(
        func.lower(Media.original_filename).like(needle, escape="\\"),
        func.lower(func.coalesce(Media.alt_text, "")).like(needle, escape="\\"),
    )


async def list_media(
    session: AsyncSession,
    *,
    q: str | None,
    visibility: Visibility | None,
    cursor: str | None,
    limit: int,
) -> MediaList:
    query = select(Media).where(Media.deleted_at.is_(None))
    if visibility is not None:
        query = query.where(Media.visibility == visibility)
    if q and q.strip():
        query = query.where(_search_condition(q))
    query = query.order_by(Media.created_at.desc(), Media.id.desc())
    if cursor is not None:
        created_at, media_id = decode_cursor(cursor)
        query = query.where(
            tuple_(Media.created_at, Media.id) < (created_at, media_id)
        )

    rows = list(await session.scalars(query.limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    uploaders = await _uploader_map(session, rows)
    next_cursor = (
        encode_cursor(rows[-1].created_at, rows[-1].id)
        if has_more and rows
        else None
    )
    return MediaList(
        items=[
            _media_response(
                media,
                uploaders.get(media.uploader_user_id)
                if media.uploader_user_id is not None
                else None,
            )
            for media in rows
        ],
        next_cursor=next_cursor,
    )


async def get_media(session: AsyncSession, media_id: UUID) -> MediaOut:
    media = await session.scalar(
        select(Media).where(
            Media.id == media_id, Media.deleted_at.is_(None)
        )
    )
    if media is None:
        raise APIError(404, "not_found")
    return _media_response(media, await _uploader_summary(session, media))
