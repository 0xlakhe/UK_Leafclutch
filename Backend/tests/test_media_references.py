"""P7.1d: media references are guarded by the database, not only the service.

Every editorial reference to ``media`` takes a shared row lock and rejects a
soft-deleted row, so a concurrent version insert serialises with media deletion.
The concurrent test uses its own committed media row and two real connections;
it rolls back every version insert and deletes the media row afterwards.
"""

from __future__ import annotations

import asyncio
import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.ids import uuid7
from tests.conftest import TEST_DATABASE_URL, create_private_media, expect_db_error

DELETED_MESSAGE = "cannot be referenced because it is deleted"


async def create_public_media(db):
    media_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO media (id, bucket, object_key, original_filename, "
            "mime_type, byte_size, checksum, alt_text, visibility) "
            "VALUES (:id, 'site-media', :key, 'image.jpg', 'image/jpeg', 1, "
            "'abc', 'An image', 'public')"
        ),
        {"id": media_id, "key": f"{media_id.hex}.jpg"},
    )
    return media_id


async def soft_delete(db, media_id: UUID) -> None:
    await db.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": media_id},
    )


async def test_deleted_media_cannot_be_referenced_by_project_media(db) -> None:
    from tests.conftest import create_project

    media_id = await create_public_media(db)
    await soft_delete(db, media_id)
    _, version_id = await create_project(db)

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO project_media "
                "(id, project_version_id, media_id, role, sort_order) "
                "VALUES (:id, :version, :media, 'cover', 0)"
            ),
            {"id": uuid7(), "version": version_id, "media": media_id},
        )


async def test_deleted_media_cannot_be_referenced_by_a_proof_version(db) -> None:
    from tests.conftest import create_proof_item

    media_id = await create_public_media(db)
    await soft_delete(db, media_id)
    item_id, _ = await create_proof_item(db)

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO proof_item_versions "
                "(id, proof_item_id, version_number, media_id, payload) "
                "VALUES (:id, :item, 2, :media, CAST(:payload AS jsonb))"
            ),
            {
                "id": uuid7(),
                "item": item_id,
                "media": media_id,
                "payload": json.dumps(
                    {"kind": "figure", "value": "2", "label": "Label"}
                ),
            },
        )


async def test_deleted_media_cannot_be_a_service_icon(db) -> None:
    media_id = await create_public_media(db)
    await soft_delete(db, media_id)
    category_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO service_categories (id, slug) VALUES (:id, :slug)"
        ),
        {"id": category_id, "slug": f"category-{category_id.hex}"},
    )
    service_id = uuid7()
    await db.execute(
        text("INSERT INTO services (id, slug) VALUES (:id, :slug)"),
        {"id": service_id, "slug": f"service-{service_id.hex}"},
    )

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO service_versions "
                "(id, service_id, version_number, service_category_id, "
                "icon_media_id, title, short_description) "
                "VALUES (:id, :service, 1, :category, :media, 'Title', 'Summary')"
            ),
            {
                "id": uuid7(),
                "service": service_id,
                "category": category_id,
                "media": media_id,
            },
        )


async def test_deleted_media_cannot_be_a_product_cover(db) -> None:
    media_id = await create_public_media(db)
    await soft_delete(db, media_id)
    product_id = uuid7()
    await db.execute(
        text("INSERT INTO products (id, slug) VALUES (:id, :slug)"),
        {"id": product_id, "slug": f"product-{product_id.hex}"},
    )

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO product_versions "
                "(id, product_id, version_number, cover_media_id, name, summary) "
                "VALUES (:id, :product, 1, :media, 'Product', 'Summary')"
            ),
            {"id": uuid7(), "product": product_id, "media": media_id},
        )


async def test_deleted_media_cannot_be_a_page_section_image(db) -> None:
    media_id = await create_public_media(db)
    await soft_delete(db, media_id)
    section_id = await db.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'hero'")
    )

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO page_section_versions "
                "(id, page_section_id, version_number, payload) "
                "VALUES (:id, :section, 1, CAST(:payload AS jsonb))"
            ),
            {
                "id": uuid7(),
                "section": section_id,
                "payload": json.dumps(
                    {
                        "section_key": "hero",
                        "headline": "Headline",
                        "media_id": str(media_id),
                    }
                ),
            },
        )


async def test_deleted_media_cannot_be_the_site_social_image(db) -> None:
    media_id = await create_public_media(db)
    await soft_delete(db, media_id)
    settings_id = await db.scalar(text("SELECT id FROM site_settings LIMIT 1"))

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO site_setting_versions "
                "(id, site_settings_id, version_number, legal_name, "
                "country_of_incorporation, geographic_address, contact_email, "
                "seo_defaults) "
                "VALUES (:id, :settings, 1, 'Leafclutch', 'England and Wales', "
                "'London', 'hello@example.test', CAST(:seo AS jsonb))"
            ),
            {
                "id": uuid7(),
                "settings": settings_id,
                "seo": json.dumps(
                    {"default_social_image_media_id": str(media_id)}
                ),
            },
        )


async def test_deleted_media_is_still_rejected_for_a_live_reference(db) -> None:
    """A reference inserted before deletion cannot be added again after it."""
    media_id = await create_public_media(db)
    await db.execute(
        text(
            "INSERT INTO site_setting_versions "
            "(id, site_settings_id, version_number, legal_name, "
            "country_of_incorporation, geographic_address, contact_email, "
            "seo_defaults) "
            "SELECT :id, id, 900, 'Leafclutch', 'England and Wales', "
            "'London', 'hello@example.test', CAST(:seo AS jsonb) "
            "FROM site_settings LIMIT 1"
        ),
        {
            "id": uuid7(),
            "seo": json.dumps({"default_social_image_media_id": str(media_id)}),
        },
    )
    await soft_delete(db, media_id)

    async with expect_db_error(db, DELETED_MESSAGE):
        await db.execute(
            text(
                "INSERT INTO site_setting_versions "
                "(id, site_settings_id, version_number, legal_name, "
                "country_of_incorporation, geographic_address, contact_email, "
                "seo_defaults) "
                "SELECT :id, id, 901, 'Leafclutch', 'England and Wales', "
                "'London', 'hello@example.test', CAST(:seo AS jsonb) "
                "FROM site_settings LIMIT 1"
            ),
            {
                "id": uuid7(),
                "seo": json.dumps(
                    {"default_social_image_media_id": str(media_id)}
                ),
            },
        )


async def test_approval_evidence_guard_still_blocks_deletion(db) -> None:
    _, version_id = await _project_with_approval(db)

    media_id = await db.scalar(
        text(
            "SELECT evidence_media_id FROM approvals "
            "WHERE project_version_id = :version"
        ),
        {"version": version_id},
    )
    async with expect_db_error(db, "must remain private and not deleted"):
        await db.execute(
            text("UPDATE media SET deleted_at = now() WHERE id = :id"),
            {"id": media_id},
        )


async def _project_with_approval(db) -> tuple[UUID, UUID]:
    from tests.conftest import create_project

    project_id, version_id = await create_project(db)
    media_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals "
            "(id, project_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE)"
        ),
        {"id": uuid7(), "version": version_id, "media": media_id},
    )
    return project_id, version_id


async def _wait_until_a_backend_waits_on_a_lock(engine) -> None:
    for _ in range(100):
        async with engine.connect() as probe:
            waiting = await probe.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND wait_event_type = 'Lock'"
                )
            )
        if waiting:
            return
        await asyncio.sleep(0.05)
    raise AssertionError("the reference insert never waited for the media lock")


async def test_concurrent_delete_and_reference_insert_serialise() -> None:
    """The exact M-4 race: delete commits while a reference insert waits.

    The version insert is never committed, so no immutable row is left behind;
    the media row is committed only so a second connection can see it.
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    media_id = uuid7()
    try:
        async with engine.begin() as setup:
            await setup.execute(
                text(
                    "INSERT INTO media (id, bucket, object_key, "
                    "original_filename, mime_type, byte_size, checksum, "
                    "alt_text, visibility) VALUES (:id, 'site-media', :key, "
                    "'image.jpg', 'image/jpeg', 1, 'abc', 'An image', 'public')"
                ),
                {"id": media_id, "key": f"{media_id.hex}.jpg"},
            )

        insert_error: list[Exception] = []
        insert_started = asyncio.Event()

        async def insert_reference() -> None:
            async with engine.connect() as inserter:
                transaction = await inserter.begin()
                try:
                    insert_started.set()
                    await inserter.execute(
                        text(
                            "INSERT INTO site_setting_versions "
                            "(id, site_settings_id, version_number, legal_name, "
                            "country_of_incorporation, geographic_address, "
                            "contact_email, seo_defaults) "
                            "SELECT :id, id, 950, 'Leafclutch', "
                            "'England and Wales', 'London', "
                            "'hello@example.test', CAST(:seo AS jsonb) "
                            "FROM site_settings LIMIT 1"
                        ),
                        {
                            "id": uuid7(),
                            "seo": json.dumps(
                                {
                                    "default_social_image_media_id": str(
                                        media_id
                                    )
                                }
                            ),
                        },
                    )
                except Exception as exc:  # pragma: no cover - asserted below
                    insert_error.append(exc)
                finally:
                    if transaction.is_active:
                        await transaction.rollback()

        async with engine.connect() as deleter:
            transaction = await deleter.begin()
            await deleter.execute(
                text("UPDATE media SET deleted_at = now() WHERE id = :id"),
                {"id": media_id},
            )

            task = asyncio.create_task(insert_reference())
            await insert_started.wait()
            await _wait_until_a_backend_waits_on_a_lock(engine)
            assert not task.done()

            await transaction.commit()
            await asyncio.wait_for(task, timeout=10)

        assert len(insert_error) == 1
        assert isinstance(insert_error[0], DBAPIError)
        assert DELETED_MESSAGE in str(insert_error[0])
    finally:
        async with engine.begin() as cleanup:
            await cleanup.execute(
                text("DELETE FROM media WHERE id = :id"), {"id": media_id}
            )
        await engine.dispose()


async def test_draft_with_a_deleted_icon_is_a_validation_error(
    api, db_session, keypair
) -> None:
    """A save that loses the media race returns 422, not a 500 or a broken row."""
    from datetime import UTC, datetime

    from tests.auth_helpers import create_profile, mint_token

    user_id = await create_profile(
        db_session,
        role="Editor",
        last_seen_at=datetime.now(UTC),
    )
    headers = {
        "Authorization": f"Bearer {mint_token(keypair[0], sub=user_id, aal='aal2')}"
    }
    media_id = await create_public_media(db_session)
    category_id = uuid7()
    await db_session.execute(
        text("INSERT INTO service_categories (id, slug) VALUES (:id, :slug)"),
        {"id": category_id, "slug": f"category-{category_id.hex}"},
    )
    created = await api.client.post(
        "/api/v1/admin/content/services",
        json={
            "slug": "icon-service",
            "data": {
                "collection": "services",
                "category_id": str(category_id),
                "title": "Icon service",
                "short_description": "A service with an icon.",
                "icon_media_id": str(media_id),
            },
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    service = created.json()

    await soft_delete(db_session, media_id)

    draft = await api.client.put(
        f"/api/v1/admin/content/services/{service['id']}/draft",
        json={
            "expected_version_id": service["draft"]["id"],
            "data": {
                "collection": "services",
                "category_id": str(category_id),
                "title": "Icon service again",
                "short_description": "A service with a deleted icon.",
                "icon_media_id": str(media_id),
            },
        },
        headers=headers,
    )

    assert draft.status_code == 422, draft.text
    assert draft.json()["error"]["code"] == "validation_error"
    assert "data" in draft.json()["error"]["fields"]
    version_count = await db_session.scalar(
        text(
            "SELECT count(*) FROM service_versions WHERE service_id = :id"
        ),
        {"id": service["id"]},
    )
    assert version_count == 1

