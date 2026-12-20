from __future__ import annotations

from app.features.content.publication import legal_version_approved_condition
from app.features.public_site import published


def test_published_read_seam_owns_queries_and_hydration() -> None:
    for name in (
        "published_projects_query",
        "published_proof_items_query",
        "load_published_sections",
        "load_published_service_groups",
        "load_published_projects",
        "load_published_proof_items",
        "load_published_faqs",
        "load_published_seo_defaults",
        "load_published_legal_page",
        "load_published_site_settings",
    ):
        assert callable(getattr(published, name, None))

    from app.db.models import LegalPageVersion

    assert legal_version_approved_condition(LegalPageVersion) is not None
