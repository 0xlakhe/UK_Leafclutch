"""Storage-facing helpers for media records."""

from __future__ import annotations

import logging
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.db.models import Media
from app.features.media.storage import (
    ObjectInfo,
    StorageAdapter,
    StorageUnavailableError,
)

logger = logging.getLogger(__name__)

PUBLIC_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/avif": ".avif",
}
PRIVATE_EVIDENCE_TYPES: dict[str, str] = {"application/pdf": ".pdf"}
OBJECT_KEY_PATTERN = re.compile(
    r"^[0-9a-f]{32}\.(jpg|png|webp|avif|pdf)$"
)

def _validation(field: str, message: str) -> APIError:
    return APIError(422, "validation_error", fields={field: message})


def _bucket_for(visibility: str, settings: Settings) -> str:
    if visibility == "public":
        return settings.supabase_public_bucket
    return settings.supabase_private_bucket


def _content_type_matches(stored: str | None, declared: str) -> bool:
    if stored is None:
        return False
    return stored.split(";", 1)[0].strip().lower() == declared.strip().lower()


async def _head_object(
    adapter: StorageAdapter, *, bucket: str, object_key: str
) -> ObjectInfo | None:
    try:
        return await adapter.head_object(bucket=bucket, object_key=object_key)
    except StorageUnavailableError as exc:
        raise APIError(503, "dependency_unavailable") from exc


async def _copy_object(
    adapter: StorageAdapter,
    *,
    source_bucket: str,
    object_key: str,
    destination_bucket: str,
) -> None:
    try:
        await adapter.copy_object(
            source_bucket=source_bucket,
            source_key=object_key,
            destination_bucket=destination_bucket,
            destination_key=object_key,
        )
    except StorageUnavailableError as exc:
        raise APIError(503, "dependency_unavailable") from exc


async def _delete_object(
    adapter: StorageAdapter, *, bucket: str, object_key: str
) -> None:
    try:
        await adapter.delete_object(bucket=bucket, object_key=object_key)
    except StorageUnavailableError as exc:
        raise APIError(503, "dependency_unavailable") from exc


async def _try_delete_object(
    adapter: StorageAdapter, *, bucket: str, object_key: str
) -> bool:
    """Best-effort compensation. A failure is left for the repair script."""
    try:
        await adapter.delete_object(bucket=bucket, object_key=object_key)
        return True
    except StorageUnavailableError:
        logger.warning(
            "media storage compensation failed; run scripts/reconcile_media_storage.py"
        )
        return False


async def _commit(session: AsyncSession) -> None:
    """The commit seam tests patch to exercise compensation."""
    await session.commit()


async def _committed_visibility(
    session: AsyncSession, media_id: UUID
) -> str | None:
    """Read the row after a failed commit, or ``None`` if that is unknown."""
    try:
        return await session.scalar(
            select(Media.visibility).where(Media.id == media_id)
        )
    except Exception:
        return None


def _validate_type_and_size(
    *,
    visibility: str,
    mime_type: str,
    byte_size: int,
    alt_text: str | None,
    settings: Settings,
) -> str:
    """Check the upload scope and return the object-key extension."""
    if visibility == "public":
        extension = PUBLIC_IMAGE_TYPES.get(mime_type)
        if extension is None:
            raise _validation(
                "mime_type",
                "Public media must be JPEG, PNG, WebP or AVIF.",
            )
        if byte_size > settings.media_public_max_bytes:
            raise _validation(
                "byte_size",
                f"Public media must be at most {settings.media_public_max_bytes} bytes.",
            )
        if not alt_text:
            raise _validation("alt_text", "Alt text is required for public images.")
        return extension

    extension = PRIVATE_EVIDENCE_TYPES.get(mime_type)
    if extension is None:
        raise _validation(
            "mime_type",
            "Private evidence must be a PDF.",
        )
    if byte_size > settings.media_private_max_bytes:
        raise _validation(
            "byte_size",
            f"Private evidence must be at most {settings.media_private_max_bytes} bytes.",
        )
    return extension
