"""Media visibility, precondition and database-guard translation rules.

All feature callers use these predicates and helpers instead of repeating a
Visibility/deleted check or matching database-guard text themselves.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import Media

PUBLIC_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/avif": ".avif",
}
PRIVATE_EVIDENCE_TYPES: dict[str, str] = {"application/pdf": ".pdf"}


def live_public_media_condition():
    return and_(Media.visibility == "public", Media.deleted_at.is_(None))


def live_private_media_condition():
    return and_(Media.visibility == "private", Media.deleted_at.is_(None))


@dataclass(frozen=True)
class PublicMedia:
    id: UUID
    bucket: str
    object_key: str
    alt_text: str | None
    width: int | None
    height: int | None


async def require_live_public_media(
    session: AsyncSession, media_ids: set[UUID], *, field: str
) -> None:
    if not media_ids:
        return
    live_ids = set(
        await session.scalars(
            select(Media.id).where(
                Media.id.in_(media_ids),
                live_public_media_condition(),
            )
        )
    )
    if live_ids != media_ids:
        raise APIError(
            422,
            "validation_error",
            fields={field: "Choose live public media for this content."},
        )


async def require_live_private_media(
    session: AsyncSession,
    media_id: UUID,
    *,
    field: str,
    message: str,
    lock: bool = False,
) -> Media:
    query = select(Media).where(Media.id == media_id)
    if lock:
        query = query.with_for_update()
    media = await session.scalar(query)
    if (
        media is None
        or media.deleted_at is not None
        or media.visibility != "private"
    ):
        raise APIError(
            422,
            "validation_error",
            fields={field: message},
        )
    return media


async def load_live_public_media(
    session: AsyncSession, media_ids: set[UUID]
) -> dict[UUID, PublicMedia]:
    if not media_ids:
        return {}
    rows = (
        await session.execute(
            select(
                Media.id,
                Media.bucket,
                Media.object_key,
                Media.alt_text,
                Media.width,
                Media.height,
            ).where(
                Media.id.in_(sorted(media_ids)),
                live_public_media_condition(),
            )
        )
    ).all()
    return {
        row.id: PublicMedia(
            id=row.id,
            bucket=row.bucket,
            object_key=row.object_key,
            alt_text=row.alt_text,
            width=row.width,
            height=row.height,
        )
        for row in rows
    }


def translate_media_guard_error(exc: Exception) -> APIError | None:
    """Translate media-related database guard failures at one seam."""
    message = str(getattr(exc, "orig", exc))
    if "cannot be referenced because it is deleted" in message:
        return APIError(
            422,
            "validation_error",
            fields={"data": "Choose live media for this content."},
        )
    if "must remain private" in message:
        return APIError(409, "media_in_use")
    if "ck_media_public_image_alt" in message:
        return APIError(
            422,
            "validation_error",
            fields={"alt_text": "Alt text is required for public images."},
        )
    return None
