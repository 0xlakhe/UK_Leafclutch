"""Move a media object between public and private buckets.

The object copy, pre-commit source removal and post-commit compensation are kept
here so the media handler only merges the patch and commits the row.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.features.media.storage import StorageAdapter, StorageUnavailableError
from app.features.media.storage_ops import (
    _committed_visibility,
    _copy_object,
    _head_object,
    _try_delete_object,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VisibilityMove:
    media_id: UUID
    object_key: str
    previous_bucket: str
    target_bucket: str
    new_visibility: str

    async def apply(self, session: AsyncSession, adapter: StorageAdapter) -> None:
        """Copy to the target bucket and hide a public source before commit."""
        try:
            destination_exists = await _head_object(
                adapter,
                bucket=self.target_bucket,
                object_key=self.object_key,
            )
            if destination_exists is None:
                source_exists = await _head_object(
                    adapter,
                    bucket=self.previous_bucket,
                    object_key=self.object_key,
                )
                if source_exists is None:
                    raise APIError(
                        409,
                        "invalid_state",
                        message=(
                            "The stored object is missing; run the media "
                            "storage repair."
                        ),
                    )
                await _copy_object(
                    adapter,
                    source_bucket=self.previous_bucket,
                    object_key=self.object_key,
                    destination_bucket=self.target_bucket,
                )
        except APIError:
            await session.rollback()
            raise

        if self.new_visibility == "private":
            try:
                await adapter.delete_object(
                    bucket=self.previous_bucket,
                    object_key=self.object_key,
                )
            except StorageUnavailableError as exc:
                await session.rollback()
                await _try_delete_object(
                    adapter,
                    bucket=self.target_bucket,
                    object_key=self.object_key,
                )
                raise APIError(503, "dependency_unavailable") from exc

    async def compensate(
        self, session: AsyncSession, adapter: StorageAdapter
    ) -> None:
        """Restore or discard the target copy after a failed commit."""
        committed = await _committed_visibility(session, self.media_id)

        if self.new_visibility == "private":
            if committed == "public":
                try:
                    await adapter.copy_object(
                        source_bucket=self.target_bucket,
                        source_key=self.object_key,
                        destination_bucket=self.previous_bucket,
                        destination_key=self.object_key,
                    )
                    await _try_delete_object(
                        adapter,
                        bucket=self.target_bucket,
                        object_key=self.object_key,
                    )
                except StorageUnavailableError:
                    logger.warning(
                        "media %s storage repair needed after a failed commit",
                        self.media_id,
                    )
            return

        if committed != "public":
            if not await _try_delete_object(
                adapter,
                bucket=self.target_bucket,
                object_key=self.object_key,
            ):
                logger.warning(
                    "media %s has an orphaned public copy after a failed commit",
                    self.media_id,
                )

    async def finish(self, adapter: StorageAdapter) -> None:
        """Remove the old private copy after a committed private-to-public move."""
        if self.new_visibility != "public":
            return
        if not await _try_delete_object(
            adapter,
            bucket=self.previous_bucket,
            object_key=self.object_key,
        ):
            logger.warning(
                "media %s has an orphaned private copy; run the repair script",
                self.media_id,
            )
