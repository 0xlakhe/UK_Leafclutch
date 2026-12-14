"""Shared helpers for the public content reads."""

from __future__ import annotations

from urllib.parse import quote

from app.core.config import get_settings
from app.features.public_site.schemas import MediaRef


def public_media_url(bucket: str, object_key: str) -> str:
    base = (get_settings().supabase_url or "").rstrip("/")
    path = (
        "/storage/v1/object/public/"
        f"{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    )
    return f"{base}{path}"


def _media_ref(row) -> MediaRef | None:
    alt_text = row["alt_text"]
    if not isinstance(alt_text, str) or not alt_text.strip():
        return None
    return MediaRef(
        id=row["id"],
        url=public_media_url(row["bucket"], row["object_key"]),
        alt=alt_text,
        width=row["width"],
        height=row["height"],
    )
