"""Media response shaping and uploader lookups."""

from __future__ import annotations

from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Media, User
from app.features.media.schemas import MediaOut, Visibility
from app.features.users.schemas import UserSummary


def _media_response(media: Media, uploader: UserSummary | None) -> MediaOut:
    return MediaOut(
        id=media.id,
        bucket=media.bucket,
        object_key=media.object_key,
        original_filename=media.original_filename,
        mime_type=media.mime_type,
        byte_size=media.byte_size,
        width=media.width,
        height=media.height,
        checksum=media.checksum,
        alt_text=media.alt_text,
        visibility=cast(Visibility, media.visibility),
        uploader=uploader,
        created_at=media.created_at,
        deleted_at=media.deleted_at,
    )


async def _uploader_summary(
    session: AsyncSession, media: Media
) -> UserSummary | None:
    if media.uploader_user_id is None:
        return None
    profile = await session.scalar(
        select(User).where(User.id == media.uploader_user_id)
    )
    if profile is None:
        return None
    return UserSummary(id=profile.id, name=profile.name)


async def _uploader_map(
    session: AsyncSession, media_rows: list[Media]
) -> dict[UUID, UserSummary]:
    user_ids = {
        media.uploader_user_id
        for media in media_rows
        if media.uploader_user_id is not None
    }
    if not user_ids:
        return {}
    rows = (
        await session.execute(
            select(User.id, User.name).where(User.id.in_(user_ids))
        )
    ).all()
    return {row.id: UserSummary(id=row.id, name=row.name) for row in rows}
