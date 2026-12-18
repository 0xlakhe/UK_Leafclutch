from __future__ import annotations

from app.features.media import lifecycle
from app.features.media.policy import load_live_public_media, require_live_public_media
from app.features.media.references import MEDIA_REFERENCE_MAP, media_is_referenced


def test_media_lifecycle_owns_complete_operations() -> None:
    for name in (
        "presign_upload",
        "complete_upload",
        "update_media",
        "delete_media",
        "reconcile_media_object",
        "repair_media_storage",
    ):
        assert callable(getattr(lifecycle, name, None))


def test_media_reference_map_lists_every_service_checked_reference() -> None:
    assert [reference.name for reference in MEDIA_REFERENCE_MAP] == [
        "approval_evidence",
        "project_media",
        "proof_item_version",
        "service_icon",
        "product_cover",
        "page_section_payload",
        "site_social_image",
    ]
    assert callable(media_is_referenced)
    assert callable(load_live_public_media)
    assert callable(require_live_public_media)
