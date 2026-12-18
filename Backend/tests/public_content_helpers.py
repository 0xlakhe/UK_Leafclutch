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

async def set_replication_role(db, role: str) -> None:
    """Simulate pre-existing rows that the live publish triggers now reject.

    Only used to prove the public reads defend themselves against bad legacy
    state: a soft-deleted row that still has a published pointer, or a legal
    page published without approval. Every caller restores ``origin``.
    """
    await db.execute(text(f"SET LOCAL session_replication_role = {role}"))
