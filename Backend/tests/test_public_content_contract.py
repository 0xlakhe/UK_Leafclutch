import json

from sqlalchemy import text

from app.db.ids import uuid7
from tests.conftest import create_private_media, create_user
from tests.public_content_helpers import (
    CACHE_CONTROL,
    seed_category,
    seed_faq,
    seed_legal_page,
    seed_page_section,
    seed_project,
    seed_proof_item,
    seed_public_media,
    seed_service,
    seed_site_settings,
    set_replication_role,
)


async def test_public_reads_have_stable_etags_and_support_304(api, db_session) -> None:
    await seed_site_settings(db_session)
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={"section_key": "hero", "headline": "Hero headline"},
    )
    await seed_legal_page(
        db_session, key="privacy", title="Privacy notice", body="# Privacy"
    )

    for path in (
        "/api/v1/public/site",
        "/api/v1/public/landing",
        "/api/v1/public/legal/privacy",
    ):
        first = await api.client.get(path)
        again = await api.client.get(path)
        assert first.status_code == 200, path
        etag = first.headers["etag"]
        assert etag == again.headers["etag"]
        assert first.headers["cache-control"] == CACHE_CONTROL

        not_modified = await api.client.get(
            path, headers={"If-None-Match": etag}
        )
        assert not_modified.status_code == 304, path
        assert not_modified.content == b""
        assert not_modified.headers["etag"] == etag
        assert not_modified.headers["cache-control"] == CACHE_CONTROL

        weak_or_list = await api.client.get(
            path, headers={"If-None-Match": f'"stale", W/{etag}'}
        )
        assert weak_or_list.status_code == 304, path

        stale = await api.client.get(
            path, headers={"If-None-Match": '"stale"'}
        )
        assert stale.status_code == 200, path
        assert stale.headers["etag"] == etag

async def test_publishing_changes_the_etag(api, db_session) -> None:
    await seed_site_settings(
        db_session, legal_name="Leafclutch Ltd", version_number=1
    )
    path = "/api/v1/public/site"
    before = await api.client.get(path)
    assert before.status_code == 200
    assert before.json()["legal_name"] == "Leafclutch Ltd"

    await seed_site_settings(
        db_session,
        legal_name="Leafclutch Trading Ltd",
        meta_title="Changed title",
        version_number=2,
    )
    after = await api.client.get(path)
    changed = await api.client.get(
        path, headers={"If-None-Match": before.headers["etag"]}
    )

    assert after.status_code == 200
    assert after.json()["legal_name"] == "Leafclutch Trading Ltd"
    assert after.headers["etag"] != before.headers["etag"]
    assert changed.status_code == 200
    assert changed.headers["etag"] == after.headers["etag"]

async def test_admin_auth_and_enquiry_responses_stay_no_store(api) -> None:
    for path in ("/api/v1/auth/me", "/api/v1/admin/users"):
        response = await api.client.get(path)
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store", path

    enquiry = await api.client.post("/api/v1/public/enquiries", json={})
    # The enquiry endpoint lands in P3; the no-store rule already covers its path.
    assert enquiry.status_code in {404, 422}
    assert enquiry.headers["cache-control"] == "no-store"

async def test_public_payloads_never_include_private_or_editorial_rows(
    api, db_session
) -> None:
    await seed_site_settings(db_session)
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={"section_key": "hero", "headline": "Published hero"},
    )
    await seed_page_section(
        db_session,
        key="about",
        position=7,
        payload={"section_key": "about", "body": "SOFT-DELETED-SECTION"},
    )
    about_id = await db_session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'about'")
    )
    await set_replication_role(db_session, "replica")
    await db_session.execute(
        text("UPDATE page_sections SET deleted_at = now() WHERE id = :id"),
        {"id": about_id},
    )
    await set_replication_role(db_session, "origin")
    await seed_legal_page(
        db_session, key="privacy", title="Privacy notice", body="# Privacy"
    )
    staff_id = await create_user(db_session)
    await db_session.execute(
        text(
            "UPDATE users SET name = 'SECRET-STAFF-NAME', "
            "email = 'secret-staff@example.org' WHERE id = :id"
        ),
        {"id": staff_id},
    )
    await db_session.execute(
        text(
            "INSERT INTO audit_log "
            "(id, actor_user_id, action, entity_type, summary, changes) "
            "VALUES (:id, :actor, 'content.publish', 'page_sections', "
            "'SECRET-AUDIT-SUMMARY', CAST(:changes AS jsonb))"
        ),
        {
            "id": uuid7(),
            "actor": staff_id,
            "changes": json.dumps({"secret": "SECRET-AUDIT-CHANGE"}),
        },
    )
    await seed_site_settings(
        db_session,
        legal_name="SECRET-DRAFT-SETTINGS",
        version_number=2,
        publish=False,
    )
    await seed_page_section(
        db_session,
        key="services",
        position=3,
        payload={"section_key": "services", "heading": "SECRET-DRAFT-SECTION"},
        publish=False,
    )
    category_id = await seed_category(db_session, slug="web", name="Web")
    await seed_service(
        db_session,
        category_id=category_id,
        slug="draft-service",
        title="SECRET-DRAFT-SERVICE",
        publish=False,
    )
    await seed_faq(
        db_session,
        question="SECRET-DRAFT-FAQ",
        answer="Draft answer.",
        publish=False,
    )
    await seed_project(db_session, title="SECRET-DRAFT-PROJECT", publish=False)
    await seed_proof_item(
        db_session,
        kind="figure",
        payload={"kind": "figure", "value": "1", "label": "SECRET-DRAFT-PROOF"},
        publish=False,
    )
    await seed_legal_page(
        db_session,
        key="terms",
        title="SECRET-DRAFT-TERMS",
        body="# Draft terms",
        publish=False,
    )
    await create_private_media(db_session)

    responses = [
        await api.client.get("/api/v1/public/site"),
        await api.client.get("/api/v1/public/landing"),
        await api.client.get("/api/v1/public/legal/privacy"),
    ]

    for response in responses:
        assert response.status_code == 200
        for marker in (
            "SECRET-STAFF-NAME",
            "secret-staff@example.org",
            "SECRET-AUDIT-SUMMARY",
            "SECRET-AUDIT-CHANGE",
            "SOFT-DELETED-SECTION",
            "SECRET-DRAFT-SETTINGS",
            "SECRET-DRAFT-SECTION",
            "SECRET-DRAFT-SERVICE",
            "SECRET-DRAFT-FAQ",
            "SECRET-DRAFT-PROJECT",
            "SECRET-DRAFT-PROOF",
            "SECRET-DRAFT-TERMS",
            "evidence.pdf",
        ):
            assert marker not in response.text

async def test_public_site_lists_legal_pages_in_fixed_order(api, db_session) -> None:
    await seed_site_settings(db_session)
    for key, title in (
        ("accessibility", "Accessibility statement"),
        ("terms", "Terms of use"),
        ("cookies", "Cookie information"),
    ):
        await seed_legal_page(db_session, key=key, title=title, body=f"# {title}")

    without_privacy = await api.client.get("/api/v1/public/site")

    assert without_privacy.status_code == 200
    assert [
        link["key"] for link in without_privacy.json()["legal_pages"]
    ] == ["cookies", "terms", "accessibility"]
    assert without_privacy.json()["privacy_notice"] is None

    privacy_version = await seed_legal_page(
        db_session, key="privacy", title="Privacy notice", body="# Privacy"
    )
    with_privacy = await api.client.get("/api/v1/public/site")

    assert with_privacy.status_code == 200
    assert [link["key"] for link in with_privacy.json()["legal_pages"]] == [
        "privacy",
        "cookies",
        "terms",
        "accessibility",
    ]
    assert with_privacy.json()["privacy_notice"]["version_id"] == str(
        privacy_version
    )

async def test_public_landing_without_settings_serves_empty_seo(
    api, db_session
) -> None:
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={"section_key": "hero", "headline": "Hero headline"},
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    assert response.json()["seo"] == {
        "meta_title": None,
        "meta_description": None,
        "default_social_image_media_id": None,
        "default_social_image_url": None,
    }
    assert [section["key"] for section in response.json()["sections"]] == ["hero"]

async def test_public_payloads_strip_non_public_media_references(
    api, db_session
) -> None:
    private_media = await create_private_media(db_session)
    public_media = await seed_public_media(db_session, alt_text="Public image")
    await seed_site_settings(db_session, social_image_media_id=private_media)
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={
            "section_key": "hero",
            "headline": "Hero",
            "media_id": str(public_media),
        },
    )
    await seed_page_section(
        db_session,
        key="about",
        position=7,
        payload={
            "section_key": "about",
            "body": "About",
            "media_id": str(private_media),
        },
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    body = response.json()
    assert body["seo"]["default_social_image_media_id"] is None
    assert body["seo"]["default_social_image_url"] is None
    by_key = {section["key"]: section["payload"] for section in body["sections"]}
    assert by_key["hero"]["media_id"] == str(public_media)
    assert by_key["about"]["media_id"] is None
    assert str(private_media) not in response.text

async def test_public_social_image_returns_an_absolute_url(api, db_session) -> None:
    media_id = await seed_public_media(
        db_session, object_key="sample/social-share.png", alt_text="Sample share"
    )
    await seed_site_settings(db_session, social_image_media_id=media_id)
    await seed_legal_page(
        db_session,
        key="privacy",
        title="Privacy notice",
        body="# Privacy",
    )
    expected = (
        "https://test-project.supabase.co/storage/v1/object/public/"
        "public/sample/social-share.png"
    )

    landing = await api.client.get("/api/v1/public/landing")
    site = await api.client.get("/api/v1/public/site")
    legal = await api.client.get("/api/v1/public/legal/privacy")

    for response in (landing, site, legal):
        assert response.status_code == 200
    assert landing.json()["seo"]["default_social_image_media_id"] == str(media_id)
    assert landing.json()["seo"]["default_social_image_url"] == expected
    assert site.json()["seo_defaults"]["default_social_image_media_id"] == str(
        media_id
    )
    assert site.json()["seo_defaults"]["default_social_image_url"] == expected
    assert legal.json()["seo"]["default_social_image_url"] == expected

async def test_deleted_social_image_returns_null_for_both_fields(
    api, db_session
) -> None:
    media_id = await seed_public_media(db_session)
    await seed_site_settings(db_session, social_image_media_id=media_id)
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": media_id},
    )
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={"section_key": "hero", "headline": "Hero headline"},
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    seo = response.json()["seo"]
    assert seo["default_social_image_media_id"] is None
    assert seo["default_social_image_url"] is None

async def test_social_image_url_is_null_without_a_supabase_url(
    api, db_session, monkeypatch
) -> None:
    from app.core.config import Settings

    media_id = await seed_public_media(
        db_session, object_key="sample/social-share.png"
    )
    await seed_site_settings(db_session, social_image_media_id=media_id)
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={"section_key": "hero", "headline": "Hero headline"},
    )
    def settings():
        return Settings(supabase_url=None, _env_file=None)

    monkeypatch.setattr(
        "app.features.public_site.helpers.get_settings",
        settings,
    )
    monkeypatch.setattr(
        "app.features.public_site.published.get_settings",
        settings,
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    seo = response.json()["seo"]
    assert seo["default_social_image_media_id"] == str(media_id)
    assert seo["default_social_image_url"] is None
