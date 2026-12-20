from __future__ import annotations

from uuid import UUID

from sqlalchemy import text

from tests.admin_media_helpers import (
    MEDIA,
    attach_as_evidence,
    create_media,
    staff_headers,
)


async def test_admin_soft_deletes_unreferenced_media_without_pii_in_audit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    admin_id, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        editor_headers,
        filename="deletable.jpg",
        alt_text="Deletable screenshot",
    )

    response = await api.client.delete(f"{MEDIA}/{media['id']}", headers=headers)

    assert response.status_code == 204, response.text
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"

    deleted_at = await api.session.scalar(
        text("SELECT deleted_at FROM media WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    assert deleted_at is not None
    assert api.storage.has_object(media["bucket"], media["object_key"]) is True
    assert api.storage.delete_calls == []
    assert (
        await api.client.get(f"{MEDIA}/{media['id']}", headers=headers)
    ).status_code == 404

    rows = (
        await api.session.execute(
            text(
                "SELECT action, entity_id, actor_user_id, summary, changes "
                "FROM audit_log WHERE entity_type = 'media' "
                "ORDER BY created_at, id"
            )
        )
    ).all()
    assert [row[0] for row in rows] == ["media.upload", "media.delete"]
    action, entity_id, actor_user_id, summary, changes = rows[-1]
    assert action == "media.delete"
    assert entity_id == UUID(media["id"])
    assert actor_user_id == admin_id
    assert changes == {"visibility": "public"}
    serialised = f"{summary} {changes} {entity_id}"
    for private_value in (
        media["object_key"],
        media["original_filename"],
        media["alt_text"],
    ):
        assert private_value not in serialised

    unknown = await api.client.delete(
        "/api/v1/admin/media/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    already_deleted = await api.client.delete(
        f"{MEDIA}/{media['id']}", headers=headers
    )
    assert unknown.status_code == 404
    assert already_deleted.status_code == 404

async def test_delete_returns_media_in_use_for_approval_evidence(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        editor_headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )
    await attach_as_evidence(api.session, UUID(media["id"]))

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    still_live = await api.session.scalar(
        text("SELECT deleted_at FROM media WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    assert still_live is None

async def test_delete_returns_media_in_use_for_project_media(
    api, db_session, keypair
) -> None:
    from app.db.ids import uuid7
    from tests.conftest import create_project

    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)
    _, version_id = await create_project(api.session)
    await api.session.execute(
        text(
            "INSERT INTO project_media "
            "(id, project_version_id, media_id, role, sort_order) "
            "VALUES (:id, :version, :media, 'cover', 0)"
        ),
        {
            "id": uuid7(),
            "version": version_id,
            "media": UUID(media["id"]),
        },
    )

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )

async def test_delete_returns_media_in_use_for_page_section_payload(
    api, db_session, keypair
) -> None:
    import json

    from app.db.ids import uuid7

    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)
    section_id = await api.session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'hero'")
    )
    await api.session.execute(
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
                    "media_id": media["id"],
                }
            ),
        },
    )

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )

async def test_delete_returns_media_in_use_for_a_service_icon(
    api, db_session, keypair
) -> None:
    from app.db.ids import uuid7

    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)
    category_id, service_id = uuid7(), uuid7()
    await db_session.execute(
        text(
            "INSERT INTO service_categories (id, slug) VALUES (:id, :slug)"
        ),
        {"id": category_id, "slug": f"category-{category_id.hex}"},
    )
    await db_session.execute(
        text("INSERT INTO services (id, slug) VALUES (:id, :slug)"),
        {"id": service_id, "slug": f"service-{service_id.hex}"},
    )
    await db_session.execute(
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
            "media": UUID(media["id"]),
        },
    )

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )

async def test_delete_returns_media_in_use_for_a_product_cover(
    api, db_session, keypair
) -> None:
    from app.db.ids import uuid7

    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)
    product_id = uuid7()
    await db_session.execute(
        text("INSERT INTO products (id, slug) VALUES (:id, :slug)"),
        {"id": product_id, "slug": f"product-{product_id.hex}"},
    )
    await db_session.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, cover_media_id, name, summary) "
            "VALUES (:id, :product, 1, :media, 'Product', 'Summary')"
        ),
        {"id": uuid7(), "product": product_id, "media": UUID(media["id"])},
    )

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )

async def test_delete_returns_media_in_use_for_the_site_social_image(
    api, db_session, keypair
) -> None:
    import json

    from app.db.ids import uuid7

    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)
    await db_session.execute(
        text(
            "INSERT INTO site_setting_versions "
            "(id, site_settings_id, version_number, legal_name, "
            "country_of_incorporation, geographic_address, contact_email, "
            "seo_defaults) "
            "SELECT :id, id, 800, 'Leafclutch', 'England and Wales', "
            "'London', 'hello@example.test', CAST(:seo AS jsonb) "
            "FROM site_settings LIMIT 1"
        ),
        {
            "id": uuid7(),
            "seo": json.dumps(
                {"default_social_image_media_id": media["id"]}
            ),
        },
    )

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )

async def test_delete_returns_media_in_use_for_a_proof_version(
    api, db_session, keypair
) -> None:
    import json

    from app.db.ids import uuid7
    from tests.conftest import create_proof_item

    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)
    item_id, _ = await create_proof_item(api.session)
    await api.session.execute(
        text(
            "INSERT INTO proof_item_versions "
            "(id, proof_item_id, version_number, media_id, payload) "
            "VALUES (:id, :item, 2, :media, CAST(:payload AS jsonb))"
        ),
        {
            "id": uuid7(),
            "item": item_id,
            "media": UUID(media["id"]),
            "payload": json.dumps(
                {"kind": "figure", "value": "2", "label": "Label"}
            ),
        },
    )

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "media_in_use"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )


async def test_editor_soft_deletes_own_public_media_without_pii_in_audit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    media = await create_media(
        api,
        headers,
        filename="own-public.jpg",
        alt_text="Own public screenshot",
    )

    response = await api.client.delete(f"{MEDIA}/{media['id']}", headers=headers)

    assert response.status_code == 204, response.text
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    deleted_at = await api.session.scalar(
        text("SELECT deleted_at FROM media WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    assert deleted_at is not None
    assert api.storage.has_object(media["bucket"], media["object_key"]) is True
    assert api.storage.delete_calls == []
    assert (
        await api.client.get(f"{MEDIA}/{media['id']}", headers=headers)
    ).status_code == 404
    assert (await api.client.get(MEDIA, headers=headers)).json()["items"] == []

    rows = (
        await api.session.execute(
            text(
                "SELECT action, entity_id, actor_user_id, summary, changes "
                "FROM audit_log WHERE entity_type = 'media' "
                "ORDER BY created_at, id"
            )
        )
    ).all()
    assert [row[0] for row in rows] == ["media.upload", "media.delete"]
    action, entity_id, actor_user_id, summary, changes = rows[-1]
    assert action == "media.delete"
    assert entity_id == UUID(media["id"])
    assert actor_user_id == editor_id
    assert summary == "Media soft-deleted."
    assert changes == {"visibility": "public"}
    serialised = f"{summary} {changes} {entity_id}"
    for private_value in (
        media["object_key"],
        media["original_filename"],
        media["alt_text"],
    ):
        assert private_value not in serialised


async def test_editor_soft_deletes_own_private_media(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="own-evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )

    response = await api.client.delete(f"{MEDIA}/{media['id']}", headers=headers)

    assert response.status_code == 204, response.text
    assert response.content == b""
    deleted_at = await api.session.scalar(
        text("SELECT deleted_at FROM media WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    assert deleted_at is not None
    assert api.storage.has_object(media["bucket"], media["object_key"]) is True
    assert api.storage.delete_calls == []
    assert (
        await api.client.get(f"{MEDIA}/{media['id']}", headers=headers)
    ).status_code == 404

    rows = (
        await api.session.execute(
            text(
                "SELECT action, entity_id, actor_user_id, summary, changes "
                "FROM audit_log WHERE entity_type = 'media' "
                "ORDER BY created_at, id"
            )
        )
    ).all()
    assert [row[0] for row in rows] == ["media.upload", "media.delete"]
    action, entity_id, actor_user_id, summary, changes = rows[-1]
    assert action == "media.delete"
    assert entity_id == UUID(media["id"])
    assert actor_user_id == editor_id
    assert changes == {"visibility": "private"}
    serialised = f"{summary} {changes} {entity_id}"
    for private_value in (media["object_key"], media["original_filename"]):
        assert private_value not in serialised


async def test_editor_cannot_delete_another_uploaders_media(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_a_id, editor_a_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, editor_b_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    admin_id, admin_headers = await staff_headers(db_session, private_key)
    media_a = await create_media(
        api, editor_a_headers, filename="editor-a.jpg"
    )
    media_admin = await create_media(
        api, admin_headers, filename="admin-upload.jpg"
    )

    for media, headers in (
        (media_a, editor_b_headers),
        (media_admin, editor_a_headers),
    ):
        response = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"
        assert (
            await api.session.scalar(
                text("SELECT deleted_at FROM media WHERE id = :id"),
                {"id": UUID(media["id"])},
            )
            is None
        )

    rows = (
        await api.session.execute(
            text(
                "SELECT action, actor_user_id FROM audit_log "
                "WHERE entity_type = 'media' ORDER BY created_at, id"
            )
        )
    ).all()
    assert [(row[0], row[1]) for row in rows] == [
        ("media.upload", editor_a_id),
        ("media.upload", admin_id),
    ]


async def test_editor_cannot_delete_null_uploader_media_but_admin_can(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    admin_id, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers, filename="legacy.jpg")
    await api.session.execute(
        text("UPDATE media SET uploader_user_id = NULL WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    fetched = await api.client.get(
        f"{MEDIA}/{media['id']}", headers=editor_headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["uploader"] is None

    refused = await api.client.delete(
        f"{MEDIA}/{media['id']}", headers=editor_headers
    )
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "forbidden"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )

    allowed = await api.client.delete(
        f"{MEDIA}/{media['id']}", headers=admin_headers
    )
    assert allowed.status_code == 204, allowed.text
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is not None
    )
    rows = (
        await api.session.execute(
            text(
                "SELECT action, actor_user_id FROM audit_log "
                "WHERE entity_type = 'media' ORDER BY created_at, id"
            )
        )
    ).all()
    assert [(row[0], row[1]) for row in rows] == [
        ("media.upload", editor_id),
        ("media.delete", admin_id),
    ]


async def test_delete_missing_or_already_deleted_returns_404_for_both_roles(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, editor_headers)

    first = await api.client.delete(f"{MEDIA}/{media['id']}", headers=editor_headers)
    assert first.status_code == 204, first.text
    for headers in (editor_headers, admin_headers):
        already_deleted = await api.client.delete(
            f"{MEDIA}/{media['id']}", headers=headers
        )
        unknown = await api.client.delete(
            "/api/v1/admin/media/00000000-0000-0000-0000-000000000000",
            headers=headers,
        )
        assert already_deleted.status_code == 404
        assert already_deleted.json()["error"]["code"] == "not_found"
        assert unknown.status_code == 404
        assert unknown.json()["error"]["code"] == "not_found"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is not None
    )


async def test_delete_auth_refusals_are_unchanged(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, role="Editor", aal="aal1"
    )
    media = await create_media(api, editor_headers)

    anonymous = await api.client.delete(f"{MEDIA}/{media['id']}")
    aal1 = await api.client.delete(
        f"{MEDIA}/{media['id']}", headers=aal1_headers
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"
    assert aal1.status_code == 403
    assert aal1.json()["error"]["code"] == "mfa_required"
    assert (
        await api.session.scalar(
            text("SELECT deleted_at FROM media WHERE id = :id"),
            {"id": UUID(media["id"])},
        )
        is None
    )
    rows = (
        await api.session.execute(
            text(
                "SELECT action FROM audit_log WHERE entity_type = 'media' "
                "ORDER BY created_at, id"
            )
        )
    ).all()
    assert [row[0] for row in rows] == ["media.upload"]


async def test_media_library_rbac(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, admin_headers)
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )

    assert (
        await api.client.get(MEDIA, headers=editor_headers)
    ).status_code == 200
    assert (
        await api.client.get(f"{MEDIA}/{media['id']}", headers=editor_headers)
    ).status_code == 200

    editor_delete = await api.client.delete(
        f"{MEDIA}/{media['id']}", headers=editor_headers
    )
    assert editor_delete.status_code == 403
    assert editor_delete.json()["error"]["code"] == "forbidden"

    aal1_list = await api.client.get(MEDIA, headers=aal1_headers)
    assert aal1_list.status_code == 403
    assert aal1_list.json()["error"]["code"] == "mfa_required"

    anonymous = await api.client.get(MEDIA)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"
