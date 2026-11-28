"""Admin media rules: presigned uploads, metadata, visibility and signed URLs.

The service owns the type/size/alt-text checks, the bucket-to-visibility
mapping and the proof-evidence guard. Storage is called through an injected
adapter. Audit rows carry the media id and visibility only: never an object
key, filename, alt text or signed URL.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.ids import uuid7
from app.models import (
    Approval,
    Media,
    PageSectionVersion,
    ProductVersion,
    ProjectMedia,
    ProofItemVersion,
    ServiceVersion,
    SiteSettingVersion,
    User,
)
from app.schemas.admin_users import UserSummary
from app.schemas.media import (
    MediaCompleteRequest,
    MediaList,
    MediaOut,
    MediaPatch,
    MediaUploadRequest,
    MediaUploadResponse,
    SignedUrl,
    Visibility,
)
from app.services.audit import record_audit
from app.services.storage import (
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


async def _guard_public_transition(
    session: AsyncSession, media: Media, alt_text: str | None
) -> None:
    evidence = await session.scalar(
        select(Approval.id)
        .where(Approval.evidence_media_id == media.id)
        .limit(1)
    )
    if evidence is not None:
        raise APIError(409, "media_in_use")
    if media.mime_type not in PUBLIC_IMAGE_TYPES:
        raise APIError(
            409,
            "invalid_state",
            message="Only images can be made public.",
        )
    if not alt_text:
        raise _validation("alt_text", "Alt text is required for public images.")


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
    media_id = media.id
    assert new_filename is not None
    media.alt_text = new_alt_text
    media.visibility = new_visibility
    media.bucket = target_bucket
    media.original_filename = new_filename
    media.width = new_width
    media.height = new_height
    await _flush_media(session)

    if moved:
        # Copy first. The copy is idempotent: a destination left by an earlier
        # attempt means that step already succeeded. A missing source with a
        # present destination is the crash state after the source was hidden.
        try:
            destination_exists = await _head_object(
                adapter, bucket=target_bucket, object_key=object_key
            )
            if destination_exists is None:
                source_exists = await _head_object(
                    adapter, bucket=previous_bucket, object_key=object_key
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
                    source_bucket=previous_bucket,
                    object_key=object_key,
                    destination_bucket=target_bucket,
                )
        except APIError:
            await session.rollback()
            raise

        if new_visibility == "private":
            # Public-to-private: hide the public object before the row can
            # commit, so a failed or cancelled commit never leaves a readable
            # public copy behind the private row.
            try:
                await adapter.delete_object(
                    bucket=previous_bucket, object_key=object_key
                )
            except StorageUnavailableError as exc:
                await session.rollback()
                await _try_delete_object(
                    adapter, bucket=target_bucket, object_key=object_key
                )
                raise APIError(503, "dependency_unavailable") from exc

    changes = {"visibility": media.visibility}
    if moved and new_visibility == "private":
        try:
            await record_audit(
                session,
                action="media.update",
                entity_type="media",
                entity_id=media_id,
                actor_user_id=actor.id,
                summary="Media updated.",
                changes=changes,
            )
            await _commit(session)
        except Exception:
            await session.rollback()
            # The public copy is already gone. Restore it only when the row is
            # positively still public; a commit whose outcome is unknown must
            # not put a public object behind a private row. The repair script
            # resolves the unknown case from the committed row.
            if await _committed_visibility(session, media_id) == "public":
                try:
                    await adapter.copy_object(
                        source_bucket=target_bucket,
                        source_key=object_key,
                        destination_bucket=previous_bucket,
                        destination_key=object_key,
                    )
                    await _try_delete_object(
                        adapter, bucket=target_bucket, object_key=object_key
                    )
                except StorageUnavailableError:
                    logger.warning(
                        "media %s storage repair needed after a failed commit",
                        media_id,
                    )
            raise
    elif moved:
        try:
            await record_audit(
                session,
                action="media.update",
                entity_type="media",
                entity_id=media_id,
                actor_user_id=actor.id,
                summary="Media updated.",
                changes=changes,
            )
            await _commit(session)
        except Exception:
            await session.rollback()
            # If the commit actually succeeded the row is public and the copy
            # must stay. Otherwise the new public copy is an un-committed
            # declassification and must go; an unknown outcome fails safe by
            # removing it and leaving the row private.
            if await _committed_visibility(session, media_id) != "public":
                if not await _try_delete_object(
                    adapter, bucket=target_bucket, object_key=object_key
                ):
                    logger.warning(
                        "media %s has an orphaned public copy after a failed "
                        "commit",
                        media_id,
                    )
            raise
        # Private-to-public: the row is committed public, so the private copy
        # is now an unserved duplicate. A failed cleanup is safe and repairable.
        if not await _try_delete_object(
            adapter, bucket=previous_bucket, object_key=object_key
        ):
            logger.warning(
                "media %s has an orphaned private copy; run the repair script",
                media_id,
            )
    else:
        await record_audit(
            session,
            action="media.update",
            entity_type="media",
            entity_id=media_id,
            actor_user_id=actor.id,
            summary="Media updated.",
            changes=changes,
        )
        await _commit(session)

    return _media_response(media, await _uploader_summary(session, media))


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


async def _media_is_referenced(session: AsyncSession, media_id: UUID) -> bool:
    """Any approval or editorial version that still points at the media."""
    references = (
        select(Approval.id).where(Approval.evidence_media_id == media_id),
        select(ProjectMedia.id).where(ProjectMedia.media_id == media_id),
        select(ProofItemVersion.id).where(
            ProofItemVersion.media_id == media_id
        ),
        select(ServiceVersion.id).where(
            ServiceVersion.icon_media_id == media_id
        ),
        select(ProductVersion.id).where(
            ProductVersion.cover_media_id == media_id
        ),
        select(PageSectionVersion.id).where(
            PageSectionVersion.payload["media_id"].astext
            == str(media_id)
        ),
        select(SiteSettingVersion.id).where(
            SiteSettingVersion.seo_defaults[
                "default_social_image_media_id"
            ].astext
            == str(media_id)
        ),
    )
    for reference in references:
        if await session.scalar(reference.limit(1)) is not None:
            return True
    return False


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
    if await _media_is_referenced(session, media.id):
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
    await session.commit()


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
