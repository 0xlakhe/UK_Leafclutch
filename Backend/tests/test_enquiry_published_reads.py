from __future__ import annotations

from app.features.public_site.published import (
    load_privacy_notice_version,
    load_published_service_title,
)
from tests.public_content_helpers import (
    seed_category,
    seed_legal_page,
    seed_service,
    seed_site_settings,
)


async def test_published_seam_serves_enquiry_privacy_and_service_reads(
    api, db_session
) -> None:
    await seed_site_settings(db_session)
    privacy_version_id = await seed_legal_page(
        db_session,
        key="privacy",
        title="Privacy notice",
        body="# Privacy",
    )

    privacy = await load_privacy_notice_version(db_session)
    assert privacy is not None
    assert privacy.version_id == privacy_version_id
    assert privacy.version_number == 1

    category_id = await seed_category(db_session, slug="web", name="Web")
    service_id = await seed_service(
        db_session,
        category_id=category_id,
        slug="web-development",
        title="Web development",
    )
    assert (
        await load_published_service_title(db_session, service_id)
        == "Web development"
    )

    draft_id = await seed_service(
        db_session,
        category_id=category_id,
        slug="draft-service",
        title="Draft service",
        publish=False,
    )
    assert (
        await load_published_service_title(db_session, draft_id) is None
    )
