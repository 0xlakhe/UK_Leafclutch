"""Media storage dependency."""

from __future__ import annotations

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.errors import APIError
from app.features.media.storage import StorageAdapter, SupabaseStorageAdapter


def get_storage_adapter(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Supabase Storage, or ``503`` when the project settings are missing."""
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise APIError(503, "dependency_unavailable")
    return SupabaseStorageAdapter(
        base_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key,
    )
