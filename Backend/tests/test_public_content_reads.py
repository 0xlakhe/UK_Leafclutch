import json

from sqlalchemy import text

from app.db.ids import uuid7
from tests.conftest import create_private_media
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


async def test_public_site_returns_published_settings_only(api, db_session) -> None:
    await seed_site_settings(
        db_session, legal_name="Leafclutch Ltd", meta_title="Published title"
    )
    await seed_site_settings(
        db_session,
        legal_name="DRAFT-COMPANY-NAME",
        meta_title="DRAFT-SEO-TITLE",
        version_number=2,
        publish=False,
    )
    privacy_version = await seed_legal_page(
        db_session, key="privacy", title="Privacy notice", body="# Privacy"
    )
    await seed_legal_page(
        db_session, key="terms", title="DRAFT-TERMS", body="# Terms", publish=False
    )

    response = await api.client.get("/api/v1/public/site")

    assert response.status_code == 200
    assert response.headers["cache-control"] == CACHE_CONTROL
    assert response.headers["etag"].startswith('"')
    body = response.json()
    assert body["legal_name"] == "Leafclutch Ltd"
    assert body["country_of_incorporation"] == "England and Wales"
    assert body["geographic_address"] == "1 Example Street, London"
    assert body["contact_email"] == "hello@example.org"
    assert body["phone"] == "+44 20 0000 0000"
    assert body["vat_number"] == "GB123456789"
    assert body["home_registry"] == "Companies House"
    assert body["registration_number"] == "12345678"
    assert body["head_office_location"] == "London"
    assert body["legal_form"] == "Limited company"
    assert body["limited_liability_status"] == "Limited liability"
    assert body["insolvency_information"] == "None"
    assert body["working_hours"][0] == {
        "day": "Monday",
        "closed": False,
        "opens": "09:00",
        "closes": "17:00",
    }
    assert body["footer_links"] == [{"label": "Services", "href": "/#services"}]
    assert body["seo_defaults"]["meta_title"] == "Published title"
    assert body["legal_pages"] == [
        {
            "key": "privacy",
            "slug": "privacy",
            "title": "Privacy notice",
            "path": "/privacy",
        }
    ]
    assert body["privacy_notice"] == {
        "version_id": str(privacy_version),
        "version_label": "Version 1",
        "title": "Privacy notice",
        "path": "/privacy",
    }
    assert "DRAFT-COMPANY-NAME" not in response.text
    assert "DRAFT-SEO-TITLE" not in response.text
    assert "DRAFT-TERMS" not in response.text

async def test_public_site_is_404_when_settings_are_not_published(api, db_session) -> None:
    await seed_site_settings(db_session, publish=False)

    response = await api.client.get("/api/v1/public/site")

    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["error"]["code"] == "not_found"

async def test_public_landing_returns_published_sections_in_fixed_order(
    api, db_session
) -> None:
    await seed_site_settings(db_session, meta_title="Landing SEO title")
    await seed_page_section(
        db_session,
        key="contact",
        position=10,
        payload={"section_key": "contact", "heading": "Contact us"},
    )
    await seed_page_section(
        db_session,
        key="hero",
        position=1,
        payload={"section_key": "hero", "headline": "Hero headline"},
    )
    await seed_page_section(
        db_session,
        key="about",
        position=7,
        payload={"section_key": "about", "body": "DRAFT-ABOUT-BODY"},
        publish=False,
    )
    await seed_page_section(
        db_session,
        key="services",
        position=3,
        payload={"section_key": "services", "heading": "Services"},
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    assert response.headers["cache-control"] == CACHE_CONTROL
    body = response.json()
    assert body["seo"]["meta_title"] == "Landing SEO title"
    assert [section["key"] for section in body["sections"]] == [
        "hero",
        "services",
        "contact",
    ]
    assert [section["position"] for section in body["sections"]] == [1, 3, 10]
    assert body["sections"][0]["payload"] == {
        "section_key": "hero",
        "headline": "Hero headline",
        "introduction": None,
        "primary_action": None,
        "secondary_action": None,
        "media_id": None,
    }
    assert "DRAFT-ABOUT-BODY" not in response.text

async def test_public_landing_groups_published_services_by_category(
    api, db_session
) -> None:
    await seed_site_settings(db_session)
    web = await seed_category(db_session, slug="web", name="Web", order=1)
    brand = await seed_category(db_session, slug="brand", name="Brand", order=2)
    await seed_category(
        db_session,
        slug="hidden",
        name="DRAFT-CATEGORY",
        order=3,
        publish=False,
    )
    await seed_category(db_session, slug="empty", name="Empty category", order=4)
    icon_id = await seed_public_media(db_session, alt_text="Code icon")
    private_icon_id = await create_private_media(db_session)

    await seed_service(
        db_session,
        category_id=web,
        slug="web-development",
        title="Web development",
        order=2,
        icon_media_id=icon_id,
    )
    await seed_service(
        db_session,
        category_id=web,
        slug="web-design",
        title="Web design",
        order=1,
    )
    await seed_service(
        db_session,
        category_id=web,
        slug="draft-service",
        title="DRAFT-SERVICE-TITLE",
        order=0,
        publish=False,
    )
    await seed_service(
        db_session,
        category_id=web,
        slug="deleted-service",
        title="DELETED-SERVICE-TITLE",
        order=3,
        deleted=True,
    )
    await seed_service(
        db_session,
        category_id=brand,
        slug="brand-work",
        title="Brand work",
        icon_media_id=private_icon_id,
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    groups = response.json()["services"]
    assert [group["category"]["slug"] for group in groups] == [
        "web",
        "brand",
    ]
    assert [item["slug"] for item in groups[0]["items"]] == [
        "web-design",
        "web-development",
    ]
    assert groups[0]["category"] == {
        "id": str(web),
        "slug": "web",
        "name": "Web",
        "description": "Category description",
    }
    icon = groups[0]["items"][1]["icon"]
    assert icon["id"] == str(icon_id)
    assert icon["alt"] == "Code icon"
    assert icon["width"] == 1200
    assert icon["height"] == 800
    assert icon["url"].startswith(
        "https://test-project.supabase.co/storage/v1/object/public/public/"
    )
    assert groups[0]["items"][0]["icon"] is None
    assert groups[1]["items"][0]["icon"] is None
    assert "DRAFT-SERVICE-TITLE" not in response.text
    assert "DELETED-SERVICE-TITLE" not in response.text
    assert "DRAFT-CATEGORY" not in response.text
    assert "Empty category" not in response.text

async def test_public_site_survives_invalid_optional_settings_json(
    api, db_session
) -> None:
    settings_id = await db_session.scalar(
        text("SELECT id FROM site_settings WHERE settings_key = 'site'")
    )
    version_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO site_setting_versions "
            "(id, site_settings_id, version_number, legal_name, "
            "country_of_incorporation, geographic_address, contact_email, "
            "working_hours, footer_links, seo_defaults) "
            "VALUES (:id, :settings, 1, 'Leafclutch Ltd', 'England and Wales', "
            "'London', 'hello@example.org', CAST(:hours AS jsonb), "
            "CAST(:links AS jsonb), CAST(:seo AS jsonb))"
        ),
        {
            "id": version_id,
            "settings": settings_id,
            "hours": json.dumps([{"day": "Monday", "closed": False}]),
            "links": json.dumps([{"label": "No href"}]),
            "seo": json.dumps({"meta_title": "Valid title"}),
        },
    )
    await db_session.execute(
        text("UPDATE site_settings SET published_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": settings_id},
    )

    response = await api.client.get("/api/v1/public/site")

    assert response.status_code == 200
    assert response.json()["working_hours"] == []
    assert response.json()["footer_links"] == []
    assert response.json()["seo_defaults"]["meta_title"] == "Valid title"

async def test_public_landing_hides_unapproved_projects(api, db_session) -> None:
    await seed_site_settings(db_session)
    category = await seed_category(db_session, slug="web", name="Web")
    hidden_category = await seed_category(
        db_session, slug="hidden", name="DRAFT-CATEGORY-NAME", publish=False
    )
    cover_id = await seed_public_media(db_session, alt_text="Project cover")
    screenshot_id = await seed_public_media(db_session, alt_text="Screenshot")
    private_id = await create_private_media(db_session)
    deleted_media_id = await seed_public_media(
        db_session, alt_text="Deleted screenshot"
    )

    approved_id, approved_version = await seed_project(
        db_session,
        title="Approved project",
        order=1,
        category_id=category,
        media=[
            ("screenshot", screenshot_id, 1),
            ("cover", cover_id, 0),
            ("screenshot", private_id, 2),
            ("screenshot", deleted_media_id, 3),
        ],
    )
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": deleted_media_id},
    )
    expired_id, expired_version = await seed_project(
        db_session, title="EXPIRED-PROJECT", order=2
    )
    revoked_id, revoked_version = await seed_project(
        db_session, title="REVOKED-PROJECT", order=3
    )
    future_id, future_version = await seed_project(
        db_session, title="FUTURE-PROJECT", order=4
    )
    await seed_project(db_session, title="DRAFT-PROJECT", order=5, publish=False)
    hidden_id, _ = await seed_project(
        db_session, title="Hidden category project", order=6, category_id=hidden_category
    )
    deleted_id, _ = await seed_project(db_session, title="DELETED-PROJECT", order=7)

    await db_session.execute(
        text("UPDATE approvals SET expires_on = CURRENT_DATE - 1 WHERE project_version_id = :v"),
        {"v": expired_version},
    )
    await db_session.execute(
        text("UPDATE approvals SET revoked_at = now() WHERE project_version_id = :v"),
        {"v": revoked_version},
    )
    await db_session.execute(
        text(
            "UPDATE approvals SET approved_on = CURRENT_DATE + 2 "
            "WHERE project_version_id = :v"
        ),
        {"v": future_version},
    )
    await set_replication_role(db_session, "replica")
    await db_session.execute(
        text("UPDATE projects SET deleted_at = now() WHERE id = :id"),
        {"id": deleted_id},
    )
    await set_replication_role(db_session, "origin")

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    projects = response.json()["featured_projects"]
    assert [project["title"] for project in projects] == [
        "Approved project",
        "Hidden category project",
    ]
    approved = projects[0]
    assert approved["id"] == str(approved_id)
    assert approved["slug"].startswith("project-")
    assert approved["client_need"] == "Client need"
    assert approved["work_done"] == "Work done"
    assert approved["result"] == "Result"
    assert approved["technologies"] == ["Python"]
    assert approved["category"]["slug"] == "web"
    assert [item["role"] for item in approved["media"]] == ["cover", "screenshot"]
    assert approved["media"][0]["media"]["id"] == str(cover_id)
    assert approved["media"][0]["media"]["alt"] == "Project cover"
    assert approved["media"][1]["media"]["id"] == str(screenshot_id)
    assert projects[1]["category"] is None
    for marker in (
        "EXPIRED-PROJECT",
        "REVOKED-PROJECT",
        "FUTURE-PROJECT",
        "DRAFT-PROJECT",
        "DELETED-PROJECT",
        "DRAFT-CATEGORY-NAME",
    ):
        assert marker not in response.text

async def test_public_landing_limits_featured_projects_to_six_in_order(
    api, db_session
) -> None:
    await seed_site_settings(db_session)
    for index in range(1, 8):
        await seed_project(
            db_session, title=f"Project {index}", order=index, publish=True
        )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    projects = response.json()["featured_projects"]
    assert len(projects) == 6
    assert [project["title"] for project in projects] == [
        "Project 1",
        "Project 2",
        "Project 3",
        "Project 4",
        "Project 5",
        "Project 6",
    ]

async def test_public_landing_separates_published_proof_items(api, db_session) -> None:
    await seed_site_settings(db_session)
    logo_media = await seed_public_media(db_session, alt_text="Acme logo")
    deleted_logo_media = await seed_public_media(
        db_session, alt_text="Deleted logo"
    )
    private_logo_media = await create_private_media(db_session)

    figure_id, _ = await seed_proof_item(
        db_session,
        kind="figure",
        payload={"kind": "figure", "value": "12", "label": "Projects delivered"},
        order=1,
    )
    await seed_proof_item(
        db_session,
        kind="figure",
        payload={"kind": "figure", "value": "", "label": "EMPTY-FIGURE"},
        order=2,
    )
    testimonial_id, _ = await seed_proof_item(
        db_session,
        kind="testimonial",
        payload={
            "kind": "testimonial",
            "quote": "They shipped on time.",
            "attribution_name": "Alex Example",
            "attribution_role": "Founder",
            "attribution_organisation": "Example Ltd",
        },
        order=3,
    )
    await seed_proof_item(
        db_session,
        kind="testimonial",
        payload={
            "kind": "testimonial",
            "quote": "   ",
            "attribution_name": "EMPTY-TESTIMONIAL",
        },
        order=4,
    )
    logo_id, _ = await seed_proof_item(
        db_session,
        kind="logo",
        payload={
            "kind": "logo",
            "organisation_name": "Acme",
            "website_url": "https://acme.example",
        },
        media_id=logo_media,
        order=5,
    )
    await seed_proof_item(
        db_session,
        kind="logo",
        payload={"kind": "logo", "organisation_name": "DELETED-LOGO"},
        media_id=deleted_logo_media,
        order=6,
    )
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": deleted_logo_media},
    )
    await seed_proof_item(
        db_session,
        kind="logo",
        payload={"kind": "logo", "organisation_name": "PRIVATE-LOGO"},
        media_id=private_logo_media,
        order=7,
    )
    _, expired_version = await seed_proof_item(
        db_session,
        kind="figure",
        payload={"kind": "figure", "value": "98", "label": "EXPIRED-FIGURE"},
        order=9,
    )
    await db_session.execute(
        text(
            "UPDATE approvals SET expires_on = CURRENT_DATE - 1 "
            "WHERE proof_item_version_id = :v"
        ),
        {"v": expired_version},
    )
    await seed_proof_item(
        db_session,
        kind="figure",
        payload={"kind": "figure", "value": "97", "label": "DRAFT-FIGURE"},
        order=10,
        publish=False,
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    body = response.json()
    assert body["proof_figures"] == [
        {
            "id": str(figure_id),
            "value": "12",
            "label": "Projects delivered",
            "context": None,
        }
    ]
    assert body["testimonials"] == [
        {
            "id": str(testimonial_id),
            "quote": "They shipped on time.",
            "attribution_name": "Alex Example",
            "attribution_role": "Founder",
            "attribution_organisation": "Example Ltd",
        }
    ]
    [logo] = body["client_logos"]
    assert logo["id"] == str(logo_id)
    assert logo["organisation_name"] == "Acme"
    assert logo["website_url"] == "https://acme.example"
    assert logo["media"]["id"] == str(logo_media)
    assert logo["media"]["alt"] == "Acme logo"
    for marker in (
        "EMPTY-FIGURE",
        "EMPTY-TESTIMONIAL",
        "DELETED-LOGO",
        "PRIVATE-LOGO",
        "EXPIRED-FIGURE",
        "DRAFT-FIGURE",
    ):
        assert marker not in response.text

async def test_public_landing_returns_published_faqs_in_order(api, db_session) -> None:
    await seed_site_settings(db_session)
    first_id = await seed_faq(
        db_session, question="First question?", answer="First answer.", order=1
    )
    second_id = await seed_faq(
        db_session, question="Second question?", answer="Second answer.", order=2
    )
    await seed_faq(
        db_session,
        question="DRAFT-QUESTION",
        answer="Draft answer.",
        order=3,
        publish=False,
    )
    await seed_faq(
        db_session,
        question="DELETED-QUESTION",
        answer="Deleted answer.",
        order=4,
        deleted=True,
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    assert response.json()["faqs"] == [
        {"id": str(first_id), "question": "First question?", "answer": "First answer."},
        {
            "id": str(second_id),
            "question": "Second question?",
            "answer": "Second answer.",
        },
    ]
    assert "DRAFT-QUESTION" not in response.text
    assert "DELETED-QUESTION" not in response.text

async def test_public_legal_returns_only_the_published_version(api, db_session) -> None:
    await seed_site_settings(db_session, meta_title="Legal SEO title")
    privacy_version = await seed_legal_page(
        db_session,
        key="privacy",
        title="Privacy notice",
        body="# Privacy\n\nPublished body.",
    )
    await seed_legal_page(
        db_session,
        key="privacy",
        title="DRAFT-PRIVACY-TITLE",
        body="# Draft privacy body",
        version_number=2,
        publish=False,
    )
    effective_on = await db_session.scalar(
        text("SELECT effective_on FROM legal_page_versions WHERE id = :id"),
        {"id": privacy_version},
    )

    response = await api.client.get("/api/v1/public/legal/privacy")

    assert response.status_code == 200
    assert response.headers["cache-control"] == CACHE_CONTROL
    assert response.headers["etag"].startswith('"')
    assert response.json() == {
        "key": "privacy",
        "slug": "privacy",
        "title": "Privacy notice",
        "body": "# Privacy\n\nPublished body.",
        "version_number": 1,
        "effective_on": effective_on.isoformat(),
        "seo": {
            "meta_title": "Legal SEO title",
            "meta_description": "Websites for UK businesses.",
            "default_social_image_media_id": None,
            "default_social_image_url": None,
        },
    }
    assert "DRAFT-PRIVACY-TITLE" not in response.text

async def test_public_legal_404_for_unknown_unpublished_or_unapproved(
    api, db_session
) -> None:
    unknown = await api.client.get("/api/v1/public/legal/refunds")
    assert unknown.status_code == 404
    assert unknown.headers["cache-control"] == "no-store"
    assert unknown.json()["error"]["code"] == "not_found"

    unpublished = await api.client.get("/api/v1/public/legal/cookies")
    assert unpublished.status_code == 404
    await seed_legal_page(
        db_session,
        key="cookies",
        title="DRAFT-COOKIES",
        body="# Cookies",
        publish=False,
    )
    still_unpublished = await api.client.get("/api/v1/public/legal/cookies")
    assert still_unpublished.status_code == 404
    assert "DRAFT-COOKIES" not in still_unpublished.text

    unapproved_version = await seed_legal_page(
        db_session,
        key="terms",
        title="UNAPPROVED-TERMS",
        body="# Terms",
        approved=False,
        publish=False,
    )
    terms_id = await db_session.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = 'terms'")
    )
    await set_replication_role(db_session, "replica")
    await db_session.execute(
        text("UPDATE legal_pages SET published_version_id = :version WHERE id = :id"),
        {"version": unapproved_version, "id": terms_id},
    )
    await set_replication_role(db_session, "origin")
    unapproved = await api.client.get("/api/v1/public/legal/terms")
    assert unapproved.status_code == 404
    assert "UNAPPROVED-TERMS" not in unapproved.text

async def test_public_legal_404_when_the_page_is_soft_deleted(api, db_session) -> None:
    await seed_legal_page(
        db_session,
        key="accessibility",
        title="Accessibility statement",
        body="# Accessibility",
    )
    page_id = await db_session.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = 'accessibility'")
    )
    await set_replication_role(db_session, "replica")
    await db_session.execute(
        text("UPDATE legal_pages SET deleted_at = now() WHERE id = :id"),
        {"id": page_id},
    )
    await set_replication_role(db_session, "origin")

    response = await api.client.get("/api/v1/public/legal/accessibility")

    assert response.status_code == 404
    assert "Accessibility statement" not in response.text
