"""Admin media routes: presign, complete, patch, delete and signed URL.

Editors and Admins use the slice, always with ``aal2``. The lifecycle owns the
soft-delete ownership and reference rule: Admins may delete any live
unreferenced media, while Editors may delete only their own unreferenced upload.
The upload and signed URL responses carry Storage-issued URLs only; the
Supabase secret key never leaves FastAPI. Every response is covered by the
admin ``no-store`` and ``noindex`` headers in the middleware.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_session
from app.features.auth.dependencies import require_staff
from app.features.media import lifecycle, queries
from app.features.media.dependencies import get_storage_adapter
from app.features.media.schemas import (
    MediaCompleteRequest,
    MediaList,
    MediaOut,
    MediaPatch,
    MediaUploadRequest,
    MediaUploadResponse,
    SignedUrl,
    Visibility,
)
from app.features.media.storage import StorageAdapter

router = APIRouter(prefix="/api/v1/admin/media", tags=["Admin media"])


@router.get("", response_model=MediaList)
async def list_media(
    q: Annotated[str | None, Query(max_length=200)] = None,
    visibility: Annotated[Visibility | None, Query()] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> MediaList:
    return await queries.list_media(
        session,
        q=q,
        visibility=visibility,
        cursor=cursor,
        limit=limit,
    )


@router.get("/{media_id}", response_model=MediaOut)
async def read_media(
    media_id: Annotated[UUID, Path()],
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> MediaOut:
    return await queries.get_media(session, media_id)


@router.delete("/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_media(
    media_id: Annotated[UUID, Path()],
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> None:
    await lifecycle.delete_media(session, actor, media_id)


@router.post(
    "/uploads",
    response_model=MediaUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_media_upload(
    payload: MediaUploadRequest,
    _actor: User = Depends(require_staff),
    adapter: StorageAdapter = Depends(get_storage_adapter),
    settings: Settings = Depends(get_settings),
) -> MediaUploadResponse:
    return await lifecycle.presign_upload(adapter, settings, payload)


@router.post(
    "",
    response_model=MediaOut,
    status_code=status.HTTP_201_CREATED,
)
async def complete_media_upload(
    payload: MediaCompleteRequest,
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
    adapter: StorageAdapter = Depends(get_storage_adapter),
    settings: Settings = Depends(get_settings),
) -> MediaOut:
    return await lifecycle.complete_upload(
        session, adapter, actor, settings, payload
    )


@router.patch("/{media_id}", response_model=MediaOut)
async def update_media(
    media_id: Annotated[UUID, Path()],
    payload: MediaPatch,
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
    adapter: StorageAdapter = Depends(get_storage_adapter),
    settings: Settings = Depends(get_settings),
) -> MediaOut:
    return await lifecycle.update_media(
        session, adapter, settings, actor, media_id, payload
    )


@router.get("/{media_id}/signed-url", response_model=SignedUrl)
async def read_media_signed_url(
    media_id: Annotated[UUID, Path()],
    expires_in: Annotated[int, Query(ge=30, le=300)] = 300,
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
    adapter: StorageAdapter = Depends(get_storage_adapter),
) -> SignedUrl:
    return await queries.get_signed_url(
        session, adapter, media_id, expires_in=expires_in
    )
