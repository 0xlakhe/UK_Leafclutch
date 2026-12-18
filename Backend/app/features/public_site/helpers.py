"""Shared helpers for the public content reads."""

from __future__ import annotations

from urllib.parse import quote

from app.core.config import get_settings
from app.features.media.policy import PublicMedia
from app.features.public_site.schemas import LEGAL_PAGE_KEYS, MediaRef

_LEGAL_ORDER: dict[str, int] = {
    key: index for index, key in enumerate(LEGAL_PAGE_KEYS)
}


def legal_path(slug: str) -> str:
    """Public legal routes are the fixed top-level slug paths."""
    return f"/{slug}"


def legal_order(page_key: str) -> int:
    return _LEGAL_ORDER.get(page_key, len(LEGAL_PAGE_KEYS))


def public_media_url(bucket: str, object_key: str) -> str:
    base = (get_settings().supabase_url or "").rstrip("/")
    path = (
        "/storage/v1/object/public/"
        f"{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    )
    return f"{base}{path}"


def _media_ref(media: PublicMedia) -> MediaRef | None:
    alt_text = media.alt_text
    if not isinstance(alt_text, str) or not alt_text.strip():
        return None
    return MediaRef(
        id=media.id,
        url=public_media_url(media.bucket, media.object_key),
        alt=alt_text,
        width=media.width,
        height=media.height,
    )
