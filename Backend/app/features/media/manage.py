"""Media visibility changes, deletion and reference guards."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.db.models import (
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
from app.features.audit.service import record_audit
from app.features.media.responses import _media_response, _uploader_summary
from app.features.media.schemas import MediaOut, MediaPatch
from app.features.media.storage import StorageAdapter, StorageUnavailableError
from app.features.media.storage_ops import (
    PUBLIC_IMAGE_TYPES,
    _bucket_for,
    _commit,
    _committed_visibility,
    _copy_object,
    _head_object,
    _try_delete_object,
    _validation,
)
from app.features.media.upload import _flush_media

logger = logging.getLogger(__name__)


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
