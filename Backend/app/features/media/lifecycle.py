"""Complete Media lifecycle operations.

The module owns presigned uploads, upload completion, visibility moves and
compensation, soft deletion against the reference map, and storage repair.
Callers receive complete operations and never sequence bucket moves or
compensation themselves.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.contracts import UserSummary
from app.core.errors import APIError
from app.db.ids import uuid7
from app.db.media_rules import (
    PRIVATE_EVIDENCE_TYPES,
    PUBLIC_IMAGE_TYPES,
    translate_media_guard_error,
)
from app.db.models import Media, User
from app.features.audit.service import record_audit
from app.features.media.references import (
    has_approval_evidence,
    media_is_referenced,
)
from app.features.media.responses import _media_response, _uploader_summary
from app.features.media.schemas import (
    MediaCompleteRequest,
    MediaOut,
    MediaPatch,
    MediaUploadRequest,
    MediaUploadResponse,
)
from app.features.media.storage import (
    ObjectInfo,
    StorageAdapter,
    StorageUnavailableError,
)

logger = logging.getLogger(__name__)

OBJECT_KEY_PATTERN = re.compile(
    r"^[0-9a-f]{32}\.(jpg|png|webp|avif|pdf)$"
)

REPAIR_CONSISTENT = "consistent"
REPAIR_OTHER_COPY_REMOVED = "other_copy_removed"
REPAIR_RESTORED = "restored"
REPAIR_MISSING = "missing"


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


async def presign_upload(
    adapter: StorageAdapter,
    settings: Settings,
    payload: MediaUploadRequest,
) -> MediaUploadResponse:
    extension = _validate_type_and_size(
        visibility=payload.visibility,
        mime_type=payload.mime_type,
        byte_size=payload.byte_size,
        alt_text=payload.alt_text,
        settings=settings,
    )
    bucket = _bucket_for(payload.visibility, settings)
    object_key = f"{uuid7().hex}{extension}"
    try:
        signed = await adapter.create_signed_upload(
            bucket=bucket,
            object_key=object_key,
            mime_type=payload.mime_type,
            byte_size=payload.byte_size,
        )
    except StorageUnavailableError as exc:
        raise APIError(503, "dependency_unavailable") from exc
    return MediaUploadResponse(
        bucket=signed.bucket,
        object_key=signed.object_key,
        upload_url=signed.upload_url,
        method=signed.method,
        headers=signed.headers,
        expires_at=signed.expires_at,
    )


async def _flush_media(session: AsyncSession) -> None:
    try:
        await session.flush()
    except (IntegrityError, DBAPIError) as exc:
        await session.rollback()
        error = translate_media_guard_error(exc)
        if error is not None:
            raise error from exc
        raise


async def complete_upload(
    session: AsyncSession,
    adapter: StorageAdapter,
    actor: User,
    settings: Settings,
    payload: MediaCompleteRequest,
) -> MediaOut:
    extension = _validate_type_and_size(
        visibility=payload.visibility,
        mime_type=payload.mime_type,
        byte_size=payload.byte_size,
        alt_text=payload.alt_text,
        settings=settings,
    )
    expected_bucket = _bucket_for(payload.visibility, settings)
    if payload.bucket != expected_bucket:
        raise _validation(
            "bucket",
            f"{payload.visibility.title()} media belongs in {expected_bucket}.",
        )
    if (
        OBJECT_KEY_PATTERN.fullmatch(payload.object_key) is None
        or not payload.object_key.endswith(extension)
    ):
        raise _validation("object_key", "Enter an object key issued for this upload.")

    duplicate = await session.scalar(
        select(Media.id)
        .where(
            Media.bucket == payload.bucket,
            Media.object_key == payload.object_key,
        )
        .limit(1)
    )
    if duplicate is not None:
        raise APIError(
            409,
            "invalid_state",
            message="This object has already been recorded.",
        )

    stored = await _head_object(
        adapter=adapter, bucket=payload.bucket, object_key=payload.object_key
    )
    if stored is None:
        raise _validation(
            "object_key", "The upload has not completed for this object key."
        )
    if stored.byte_size != payload.byte_size:
        await _delete_object(
            adapter, bucket=payload.bucket, object_key=payload.object_key
        )
        raise _validation(
            "byte_size", "The stored object size does not match the upload."
        )
    if not _content_type_matches(stored.mime_type, payload.mime_type):
        await _delete_object(
            adapter, bucket=payload.bucket, object_key=payload.object_key
        )
        raise _validation(
            "mime_type", "The stored object type does not match the upload."
        )

    media = Media(
        bucket=payload.bucket,
        object_key=payload.object_key,
        original_filename=payload.original_filename,
        mime_type=payload.mime_type,
        byte_size=payload.byte_size,
        width=payload.width,
        height=payload.height,
        checksum=payload.checksum,
        alt_text=payload.alt_text,
        visibility=payload.visibility,
        uploader_user_id=actor.id,
    )
    session.add(media)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(
            409,
            "invalid_state",
            message="This object has already been recorded.",
        ) from exc

    await record_audit(
        session,
        action="media.upload",
        entity_type="media",
        entity_id=media.id,
        actor_user_id=actor.id,
        summary="Media uploaded.",
        changes={"visibility": media.visibility},
    )
    await _commit(session)
    return _media_response(
        media, UserSummary(id=actor.id, name=actor.name)
    )


async def _guard_public_transition(
    session: AsyncSession, media: Media, alt_text: str | None
) -> None:
    if await has_approval_evidence(session, media.id):
        raise APIError(409, "media_in_use")
    if media.mime_type not in PUBLIC_IMAGE_TYPES:
        raise APIError(
            409,
            "invalid_state",
            message="Only images can be made public.",
        )
    if not alt_text:
        raise _validation("alt_text", "Alt text is required for public images.")


@dataclass(frozen=True)
class _VisibilityMove:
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


async def update_media(
    session: AsyncSession,
    adapter: StorageAdapter,
    settings: Settings,
    actor: User,
    media_id: UUID,
    payload: MediaPatch,
) -> MediaOut:
    media = await session.scalar(
        select(Media)
        .where(Media.id == media_id, Media.deleted_at.is_(None))
        .with_for_update()
    )
    if media is None:
        raise APIError(404, "not_found")

    new_visibility = (
        payload.visibility
        if "visibility" in payload.model_fields_set
        and payload.visibility is not None
        else media.visibility
    )
    new_alt_text = (
        payload.alt_text
        if "alt_text" in payload.model_fields_set
        else media.alt_text
    )
    new_filename = (
        payload.original_filename
        if "original_filename" in payload.model_fields_set
        else media.original_filename
    )
    new_width = (
        payload.width
        if "width" in payload.model_fields_set
        else media.width
    )
    new_height = (
        payload.height
        if "height" in payload.model_fields_set
        else media.height
    )
    if (
        new_visibility == media.visibility
        and new_alt_text == media.alt_text
        and new_filename == media.original_filename
        and new_width == media.width
        and new_height == media.height
    ):
        return _media_response(media, await _uploader_summary(session, media))

    if new_visibility == "public":
        await _guard_public_transition(session, media, new_alt_text)

    target_bucket = media.bucket
    if new_visibility != media.visibility:
        target_bucket = _bucket_for(new_visibility, settings)

    moved = target_bucket != media.bucket
    previous_bucket = media.bucket
    object_key = media.object_key
    current_media_id = media.id
    assert new_filename is not None
    media.alt_text = new_alt_text
    media.visibility = new_visibility
    media.bucket = target_bucket
    media.original_filename = new_filename
    media.width = new_width
    media.height = new_height
    await _flush_media(session)

    move = (
        _VisibilityMove(
            media_id=current_media_id,
            object_key=object_key,
            previous_bucket=previous_bucket,
            target_bucket=target_bucket,
            new_visibility=new_visibility,
        )
        if moved
        else None
    )
    if move is not None:
        await move.apply(session, adapter)

    changes = {"visibility": media.visibility}
    try:
        await record_audit(
            session,
            action="media.update",
            entity_type="media",
            entity_id=current_media_id,
            actor_user_id=actor.id,
            summary="Media updated.",
            changes=changes,
        )
        await _commit(session)
    except Exception:
        await session.rollback()
        if move is not None:
            await move.compensate(session, adapter)
        raise
    if move is not None:
        await move.finish(adapter)

    return _media_response(media, await _uploader_summary(session, media))


async def delete_media(
    session: AsyncSession, actor: User, media_id: UUID
) -> None:
    media = await session.scalar(
        select(Media)
        .where(Media.id == media_id, Media.deleted_at.is_(None))
        .with_for_update()
    )
    if media is None:
        raise APIError(404, "not_found")
    if actor.role != "Admin" and media.uploader_user_id != actor.id:
        raise APIError(403, "forbidden")
    if await media_is_referenced(session, media.id):
        raise APIError(409, "media_in_use")

    media.deleted_at = datetime.now(UTC)
    await record_audit(
        session,
        action="media.delete",
        entity_type="media",
        entity_id=media.id,
        actor_user_id=actor.id,
        summary="Media soft-deleted.",
        changes={"visibility": media.visibility},
    )
    await _commit(session)


async def reconcile_media_object(
    adapter: StorageAdapter, settings: Settings, media: Media
) -> str:
    """Make the object's bucket match the row, idempotently."""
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
