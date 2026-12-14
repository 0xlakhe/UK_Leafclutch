"""Storage reconciliation for media records."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.db.models import Media
from app.features.media.storage import StorageAdapter
from app.features.media.storage_ops import _bucket_for

REPAIR_CONSISTENT = "consistent"
REPAIR_OTHER_COPY_REMOVED = "other_copy_removed"
REPAIR_RESTORED = "restored"
REPAIR_MISSING = "missing"

async def reconcile_media_object(
    adapter: StorageAdapter, settings: Settings, media: Media
) -> str:
    """Make the object's bucket match the row, idempotently.

    The row is authoritative:
    - object only in the expected bucket: consistent;
    - object in both buckets: the unexpected copy is removed (for a private
      row this is the public-leak repair);
    - object only in the unexpected bucket: it is copied to the expected
      bucket, then removed from the unexpected one;
    - object in neither bucket: reported as missing; restore from backup.
    """
    expected = _bucket_for(media.visibility, settings)
    other = (
        settings.supabase_private_bucket
        if expected == settings.supabase_public_bucket
        else settings.supabase_public_bucket
    )
    expected_info = await adapter.head_object(
        bucket=expected, object_key=media.object_key
    )
    other_info = await adapter.head_object(
        bucket=other, object_key=media.object_key
    )
    if expected_info is not None:
        if other_info is not None:
            await adapter.delete_object(
                bucket=other, object_key=media.object_key
            )
            return REPAIR_OTHER_COPY_REMOVED
        return REPAIR_CONSISTENT
    if other_info is not None:
        await adapter.copy_object(
            source_bucket=other,
            source_key=media.object_key,
            destination_bucket=expected,
            destination_key=media.object_key,
        )
        await adapter.delete_object(bucket=other, object_key=media.object_key)
        return REPAIR_RESTORED
    return REPAIR_MISSING


async def repair_media_storage(
    session: AsyncSession,
    adapter: StorageAdapter,
    settings: Settings,
    media_id: UUID,
) -> str:
    media = await session.scalar(select(Media).where(Media.id == media_id))
    if media is None:
        raise APIError(404, "not_found")
    return await reconcile_media_object(adapter, settings, media)
