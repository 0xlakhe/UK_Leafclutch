"""P2: the public content read API serves published content only.

Every test seeds rows directly because the admin content API does not exist yet.
The local Docker database is used and the transaction rolls back.
"""

import json
from datetime import UTC, datetime

from sqlalchemy import text

from app.db.ids import uuid7
from tests.conftest import create_private_media, create_user

CACHE_CONTROL = "public, s-maxage=60, stale-while-revalidate=300"


async def seed_site_settings(
    db,
    *,
    legal_name: str = "Leafclutch Ltd",
    meta_title: str = "Leafclutch - UK websites",
    version_number: int = 1,
    publish: bool = True,
    social_image_media_id=None,
) -> str:
    settings_id = await db.scalar(
        text("SELECT id FROM site_settings WHERE settings_key = 'site'")
    )
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO site_setting_versions "
            "(id, site_settings_id, version_number, legal_name, "
            "country_of_incorporation, geographic_address, contact_email, phone, "
            "home_registry, registration_number, head_office_location, legal_form, "
            "limited_liability_status, insolvency_information, vat_number, "
            "working_hours, footer_links, seo_defaults) "
            "VALUES (:id, :settings, :number, :legal_name, 'England and Wales', "
            "'1 Example Street, London', 'hello@example.org', '+44 20 0000 0000', "
            "'Companies House', '12345678', 'London', 'Limited company', "
            "'Limited liability', 'None', 'GB123456789', "
            "CAST(:hours AS jsonb), CAST(:links AS jsonb), CAST(:seo AS jsonb))"
        ),
        {
            "id": version_id,
            "settings": settings_id,
            "number": version_number,
            "legal_name": legal_name,
            "hours": json.dumps(
                [
                    {
                        "day": "Monday",
                        "closed": False,
                        "opens": "09:00",
                        "closes": "17:00",
                    },
                    {"day": "Tuesday", "closed": True},
                ]
            ),
            "links": json.dumps(
                [{"label": "Services", "href": "/#services"}]
            ),
            "seo": json.dumps(
                {
                    "meta_title": meta_title,
                    "meta_description": "Websites for UK businesses.",
                    "default_social_image_media_id": (
                        str(social_image_media_id)
                        if social_image_media_id is not None
                        else None
                    ),
                }
            ),
        },
    )
    if publish:
        await db.execute(
            text("UPDATE site_settings SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": settings_id},
        )
    else:
        await db.execute(
            text("UPDATE site_settings SET draft_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": settings_id},
        )
    return version_id


async def seed_legal_page(
    db,
    *,
    key: str,
    title: str,
    body: str,
    version_number: int = 1,
    approved: bool = True,
    publish: bool = True,
) -> str:
    author_id = await create_user(db, role="Editor")
    approver_id = await create_user(db, role="Admin") if approved else None
    page_id = await db.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = :key"), {"key": key}
    )
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO legal_page_versions "
            "(id, legal_page_id, version_number, title, body, effective_on, "
            "author_id, approver_id, approved_at) "
            "VALUES (:id, :page, :number, :title, :body, CURRENT_DATE - 3, "
            ":author, :approver, :approved_at)"
        ),
        {
            "id": version_id,
            "page": page_id,
            "number": version_number,
            "title": title,
            "body": body,
            "author": author_id,
            "approver": approver_id,
            "approved_at": None
            if approver_id is None
            else datetime(2026, 11, 20, 10, 0, tzinfo=UTC),
        },
    )
    if publish:
        await db.execute(
            text("UPDATE legal_pages SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": page_id},
        )
    else:
        await db.execute(
            text("UPDATE legal_pages SET draft_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": page_id},
        )
    return version_id


async def seed_public_media(
    db,
    *,
    object_key: str | None = None,
    alt_text: str = "Descriptive alt text",
    deleted: bool = False,
) -> str:
    media_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO media "
            "(id, bucket, object_key, original_filename, mime_type, byte_size, "
            "width, height, checksum, alt_text, visibility, deleted_at) "
            "VALUES (:id, 'public', :key, 'image.png', 'image/png', 1024, "
            "1200, 800, 'abc', :alt, 'public', :deleted_at)"
        ),
        {
            "id": media_id,
            "key": object_key or f"{media_id.hex}.png",
            "alt": alt_text,
            "deleted_at": datetime.now(UTC) if deleted else None,
        },
    )
    return media_id


async def seed_page_section(
    db,
    *,
    key: str,
    position: int,
    payload: dict,
    publish: bool = True,
) -> str:
    section_id = await db.scalar(
        text("SELECT id FROM page_sections WHERE section_key = :key"), {"key": key}
    )
    assert section_id is not None
    await db.execute(
        text("UPDATE page_sections SET position = :position WHERE id = :id"),
        {"position": position, "id": section_id},
    )
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO page_section_versions "
            "(id, page_section_id, version_number, payload) "
            "VALUES (:id, :section, 1, CAST(:payload AS jsonb))"
        ),
        {"id": version_id, "section": section_id, "payload": json.dumps(payload)},
    )
    column = "published_version_id" if publish else "draft_version_id"
    await db.execute(
        text(f"UPDATE page_sections SET {column} = :version WHERE id = :id"),
        {"version": version_id, "id": section_id},
    )
    return version_id


async def seed_category(
    db, *, slug: str, name: str, order: int = 0, publish: bool = True
) -> str:
    category_id = uuid7()
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO service_categories (id, slug, published_sort_order) "
            "VALUES (:id, :slug, :order)"
        ),
        {"id": category_id, "slug": slug, "order": order},
    )
    await db.execute(
        text(
            "INSERT INTO service_category_versions "
            "(id, service_category_id, version_number, name, description) "
            "VALUES (:id, :category, 1, :name, 'Category description')"
        ),
        {"id": version_id, "category": category_id, "name": name},
    )
    column = "published_version_id" if publish else "draft_version_id"
    await db.execute(
        text(f"UPDATE service_categories SET {column} = :version WHERE id = :id"),
        {"version": version_id, "id": category_id},
    )
    return category_id


async def seed_service(
    db,
    *,
    category_id: str,
    slug: str,
    title: str,
    order: int = 0,
    publish: bool = True,
    deleted: bool = False,
    icon_media_id: str | None = None,
) -> str:
    service_id = uuid7()
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO services (id, slug, published_sort_order, deleted_at) "
            "VALUES (:id, :slug, :order, :deleted_at)"
        ),
        {
            "id": service_id,
            "slug": slug,
            "order": order,
            "deleted_at": datetime.now(UTC) if deleted else None,
        },
    )
    await db.execute(
        text(
            "INSERT INTO service_versions "
            "(id, service_id, version_number, service_category_id, icon_media_id, "
            "title, short_description) "
            "VALUES (:id, :service, 1, :category, :icon, :title, 'Short description')"
        ),
        {
            "id": version_id,
            "service": service_id,
            "category": category_id,
            "icon": icon_media_id,
            "title": title,
        },
    )
    column = (
        "published_version_id" if publish and not deleted else "draft_version_id"
    )
    await db.execute(
        text(f"UPDATE services SET {column} = :version WHERE id = :id"),
        {"version": version_id, "id": service_id},
    )
    return service_id


async def seed_approval(
    db, *, project_version_id: str | None, proof_item_version_id: str | None
) -> str:
    evidence_id = await create_private_media(db)
    approval_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO approvals "
            "(id, project_version_id, proof_item_version_id, evidence_media_id, "
            "approved_by, approved_on, expires_on) "
            "VALUES (:id, :project, :proof, :media, 'Client approver', "
            "CURRENT_DATE - 2, NULL)"
        ),
        {
            "id": approval_id,
            "project": project_version_id,
            "proof": proof_item_version_id,
            "media": evidence_id,
        },
    )
    return approval_id


async def seed_project(
    db,
    *,
    title: str,
    order: int = 0,
    publish: bool = True,
    category_id: str | None = None,
    media: list[tuple[str, str, int]] | None = None,
) -> tuple[str, str]:
    project_id = uuid7()
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO projects (id, slug, published_sort_order) "
            "VALUES (:id, :slug, :order)"
        ),
        {"id": project_id, "slug": f"project-{project_id.hex}", "order": order},
    )
    await db.execute(
        text(
            "INSERT INTO project_versions "
            "(id, project_id, version_number, service_category_id, title, "
            "client_need, work_done, result, technologies) "
            "VALUES (:id, :project, 1, :category, :title, 'Client need', "
            "'Work done', 'Result', ARRAY['Python'])"
        ),
        {
            "id": version_id,
            "project": project_id,
            "category": category_id,
            "title": title,
        },
    )
    for role, media_id, sort_order in media or []:
        await db.execute(
            text(
                "INSERT INTO project_media "
                "(id, project_version_id, media_id, role, sort_order) "
                "VALUES (:id, :version, :media, :role, :sort_order)"
            ),
            {
                "id": uuid7(),
                "version": version_id,
                "media": media_id,
                "role": role,
                "sort_order": sort_order,
            },
        )
    if publish:
        await seed_approval(db, project_version_id=version_id, proof_item_version_id=None)
        await db.execute(
            text("UPDATE projects SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": project_id},
        )
    return project_id, version_id


async def seed_proof_item(
    db,
    *,
    kind: str,
    payload: dict,
    order: int = 0,
    publish: bool = True,
    media_id: str | None = None,
) -> tuple[str, str]:
    item_id = uuid7()
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO proof_items (id, kind, published_sort_order) "
            "VALUES (:id, :kind, :order)"
        ),
        {"id": item_id, "kind": kind, "order": order},
    )
    await db.execute(
        text(
            "INSERT INTO proof_item_versions "
            "(id, proof_item_id, version_number, media_id, payload) "
            "VALUES (:id, :item, 1, :media, CAST(:payload AS jsonb))"
        ),
        {
            "id": version_id,
            "item": item_id,
            "media": media_id,
            "payload": json.dumps(payload),
        },
    )
    if publish:
        await seed_approval(
            db, project_version_id=None, proof_item_version_id=version_id
        )
        await db.execute(
            text("UPDATE proof_items SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": item_id},
        )
    return item_id, version_id


async def seed_faq(
    db,
    *,
    question: str,
    answer: str,
    order: int = 0,
    publish: bool = True,
    deleted: bool = False,
) -> str:
    faq_id = uuid7()
    version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO faqs (id, published_sort_order, deleted_at) "
            "VALUES (:id, :order, :deleted_at)"
        ),
        {
            "id": faq_id,
            "order": order,
            "deleted_at": datetime.now(UTC) if deleted else None,
        },
    )
    await db.execute(
        text(
            "INSERT INTO faq_versions (id, faq_id, version_number, question, answer) "
            "VALUES (:id, :faq, 1, :question, :answer)"
        ),
        {"id": version_id, "faq": faq_id, "question": question, "answer": answer},
    )
    column = (
        "published_version_id" if publish and not deleted else "draft_version_id"
    )
    await db.execute(
        text(f"UPDATE faqs SET {column} = :version WHERE id = :id"),
        {"version": version_id, "id": faq_id},
    )
    return faq_id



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



async def set_replication_role(db, role: str) -> None:
    """Simulate pre-existing rows that the live publish triggers now reject.

    Only used to prove the public reads defend themselves against bad legacy
    state: a soft-deleted row that still has a published pointer, or a legal
    page published without approval. Every caller restores ``origin``.
    """
    await db.execute(text(f"SET LOCAL session_replication_role = {role}"))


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
        "app.features.public_site.loaders.get_settings",
        settings,
    )

    response = await api.client.get("/api/v1/public/landing")

    assert response.status_code == 200
    seo = response.json()["seo"]
    assert seo["default_social_image_media_id"] == str(media_id)
    assert seo["default_social_image_url"] is None
