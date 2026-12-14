"""Presigned upload and completion rules."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.db.ids import uuid7
from app.db.models import Media, User
from app.features.audit.service import record_audit
from app.features.media.responses import _media_response
from app.features.media.schemas import (
    MediaCompleteRequest,
    MediaOut,
    MediaUploadRequest,
    MediaUploadResponse,
)
from app.features.media.storage import (
    StorageAdapter,
    StorageUnavailableError,
)
from app.features.media.storage_ops import (
    OBJECT_KEY_PATTERN,
    _bucket_for,
    _content_type_matches,
    _delete_object,
    _head_object,
    _validate_type_and_size,
    _validation,
)
from app.features.users.schemas import UserSummary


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
    await session.commit()
    return _media_response(
        media, UserSummary(id=actor.id, name=actor.name)
    )


async def _flush_media(session: AsyncSession) -> None:
    try:
        await session.flush()
    except (IntegrityError, DBAPIError) as exc:
        await session.rollback()
        database_message = str(getattr(exc, "orig", exc))
        if "must remain private" in database_message:
            raise APIError(409, "media_in_use") from exc
        if "ck_media_public_image_alt" in database_message:
            raise _validation(
                "alt_text", "Alt text is required for public images."
            ) from exc
        raise
