"""B1: content deletion ownership, state and role rules."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

from sqlalchemy import text

from tests.admin_collections_helpers import (
    CATEGORIES,
    FAQS,
    LEGAL,
    SETTINGS,
    content_audit,
    create_category,
    create_faq,
    create_service,
    faq_data,
    legal_id,
    publish,
    save_draft,
    settings_id,
    staff_headers,
)

PAGE_SECTIONS = "/api/v1/admin/content/page-sections"


async def hero_id(db_session) -> UUID:
    value = await db_session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'hero'")
    )
    assert value is not None
    return value


async def stored_deleted_at(db_session, table: str, item_id: UUID):
    value = await db_session.scalar(
        text(f"SELECT deleted_at FROM {table} WHERE id = :id"),
        {"id": item_id},
    )
    return value


async def test_editor_deletes_own_faq_draft_softly_and_keeps_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    faq = await create_faq(api, headers, question="OWN-DRAFT-COPY")
    assert faq["created_by"] == {"id": str(editor_id), "name": "Editor user"}
    versions_before = await db_session.scalar(
        text("SELECT count(*) FROM faq_versions WHERE faq_id = :id"),
        {"id": UUID(faq["id"])},
    )

    response = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=headers
    )

    assert response.status_code == 204, response.text
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    assert await stored_deleted_at(db_session, "faqs", UUID(faq["id"])) is not None
    versions_after = await db_session.scalar(
        text("SELECT count(*) FROM faq_versions WHERE faq_id = :id"),
        {"id": UUID(faq["id"])},
    )
    assert versions_after == versions_before == 1
    assert (
        await api.client.get(FAQS, headers=headers)
    ).json()["items"] == []
    assert (
        await api.client.get(f"{FAQS}/{faq['id']}", headers=headers)
    ).status_code == 404

    rows = await content_audit(db_session)
    assert [row["action"] for row in rows] == ["content.create", "content.delete"]
    deletion = rows[-1]
    assert deletion["entity_type"] == "faqs"
    assert deletion["entity_id"] == UUID(faq["id"])
    assert deletion["actor_user_id"] == editor_id
    assert deletion["summary"] == "Content item soft-deleted."
    assert json.loads(deletion["changes"]) == {"item_key": None}
    assert "OWN-DRAFT-COPY" not in deletion["summary"] + deletion["changes"]


async def test_admin_deletes_an_editor_created_in_review_draft(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    admin_id, admin_headers = await staff_headers(db_session, private_key)
    faq = await create_faq(api, editor_headers, question="REVIEW-DRAFT")
    submitted = await api.client.post(
        f"{FAQS}/{faq['id']}/submit", headers=editor_headers
    )
    assert submitted.status_code == 200
    assert submitted.json()["draft_state"] == "in_review"

    response = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=admin_headers
    )

    assert response.status_code == 204, response.text
    assert await stored_deleted_at(db_session, "faqs", UUID(faq["id"])) is not None
    rows = await content_audit(db_session)
    assert [row["action"] for row in rows] == [
        "content.create",
        "content.submit",
        "content.delete",
    ]
    assert rows[-1]["actor_user_id"] == admin_id


async def test_editor_cannot_delete_another_owner_or_admin_draft(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_a_headers = await staff_headers(
        db_session, private_key, role="Editor", name="Editor A"
    )
    _, editor_b_headers = await staff_headers(
        db_session, private_key, role="Editor", name="Editor B"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    faq_a = await create_faq(api, editor_a_headers, question="EDITOR-A-DRAFT")
    faq_admin = await create_faq(
        api, admin_headers, question="ADMIN-CREATED-DRAFT"
    )

    for faq, headers in (
        (faq_a, editor_b_headers),
        (faq_admin, editor_a_headers),
    ):
        response = await api.client.delete(
            f"{FAQS}/{faq['id']}", headers=headers
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"
        assert (
            await stored_deleted_at(db_session, "faqs", UUID(faq["id"]))
            is None
        )

    assert [row["action"] for row in await content_audit(db_session)] == [
        "content.create",
        "content.create",
    ]


async def test_editor_cannot_delete_null_creator_draft_but_admin_can(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    faq = await create_faq(api, editor_headers, question="NULL-CREATOR")
    await db_session.execute(
        text("UPDATE faqs SET created_by_user_id = NULL WHERE id = :id"),
        {"id": UUID(faq["id"])},
    )

    refused = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=editor_headers
    )
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "forbidden"
    assert await stored_deleted_at(db_session, "faqs", UUID(faq["id"])) is None

    allowed = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=admin_headers
    )
    assert allowed.status_code == 204, allowed.text
    assert await stored_deleted_at(db_session, "faqs", UUID(faq["id"])) is not None


async def test_editor_cannot_delete_own_item_in_review(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    faq = await create_faq(api, headers, question="IN-REVIEW-COPY")
    submitted = await api.client.post(
        f"{FAQS}/{faq['id']}/submit", headers=headers
    )
    assert submitted.status_code == 200

    response = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=headers
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_state"
    assert await stored_deleted_at(db_session, "faqs", UUID(faq["id"])) is None
    state = await db_session.scalar(
        text("SELECT draft_state FROM faqs WHERE id = :id"),
        {"id": UUID(faq["id"])},
    )
    assert state == "in_review"
    assert [row["action"] for row in await content_audit(db_session)] == [
        "content.create",
        "content.submit",
    ]


async def test_editor_and_admin_cannot_delete_a_published_item(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    faq = await create_faq(api, editor_headers, question="PUBLISHED-COPY")
    published = await publish(api, FAQS, faq["id"], admin_headers)
    assert published.status_code == 200, published.text

    for headers in (editor_headers, admin_headers):
        response = await api.client.delete(
            f"{FAQS}/{faq['id']}", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invalid_state"

    assert await stored_deleted_at(db_session, "faqs", UUID(faq["id"])) is None
    assert [row["action"] for row in await content_audit(db_session)] == [
        "content.create",
        "content.publish",
    ]


async def test_editor_deletes_own_draft_after_admin_unpublish(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, editor_headers = await staff_headers(
        db_session, private_key, role="Editor", name="Editor user"
    )
    admin_id, admin_headers = await staff_headers(db_session, private_key)
    faq = await create_faq(api, editor_headers, question="UNPUBLISHED-COPY")
    faq_id = UUID(faq["id"])
    original_version_id = faq["draft"]["id"]

    published = await publish(api, FAQS, faq["id"], admin_headers)
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == original_version_id
    assert published.json()["draft_version_id"] == original_version_id

    unpublished = await api.client.post(
        f"{FAQS}/{faq['id']}/unpublish", headers=admin_headers
    )
    assert unpublished.status_code == 200, unpublished.text
    unpublished_body = unpublished.json()
    assert unpublished_body["published_version_id"] is None
    assert unpublished_body["published"] is None
    assert unpublished_body["draft_state"] == "draft"
    clone_version_id = unpublished_body["draft_version_id"]
    assert clone_version_id != original_version_id
    assert unpublished_body["draft"]["version_number"] == 2

    versions = await api.client.get(
        f"{FAQS}/{faq['id']}/versions", headers=editor_headers
    )
    assert versions.status_code == 200
    versions_by_id = {
        item["id"]: item for item in versions.json()["items"]
    }
    assert set(versions_by_id) == {original_version_id, clone_version_id}
    assert versions_by_id[original_version_id]["version_number"] == 1
    assert versions_by_id[clone_version_id]["version_number"] == 2

    response = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=editor_headers
    )
    assert response.status_code == 204, response.text
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"

    stored = (
        await db_session.execute(
            text(
                "SELECT deleted_at, draft_state, published_version_id, "
                "draft_version_id FROM faqs WHERE id = :id"
            ),
            {"id": faq_id},
        )
    ).one()
    assert stored.deleted_at is not None
    assert stored.published_version_id is None
    assert stored.draft_state == "draft"
    assert str(stored.draft_version_id) == clone_version_id

    retained = (
        await db_session.execute(
            text(
                "SELECT id, version_number FROM faq_versions "
                "WHERE faq_id = :id ORDER BY version_number"
            ),
            {"id": faq_id},
        )
    ).all()
    assert [(str(row.id), row.version_number) for row in retained] == [
        (original_version_id, 1),
        (clone_version_id, 2),
    ]

    rows = await content_audit(db_session)
    assert [row["action"] for row in rows] == [
        "content.create",
        "content.publish",
        "content.unpublish",
        "content.delete",
    ]
    assert [row["actor_user_id"] for row in rows] == [
        editor_id,
        admin_id,
        admin_id,
        editor_id,
    ]
    publish_changes = json.loads(rows[1]["changes"])
    assert publish_changes["version_id"] == original_version_id
    unpublish_changes = json.loads(rows[2]["changes"])
    assert unpublish_changes["former_version_id"] == original_version_id
    assert unpublish_changes["draft_version_id"] == clone_version_id
    assert json.loads(rows[3]["changes"]) == {"item_key": None}
    assert rows[3]["summary"] == "Content item soft-deleted."
    for row in rows:
        audit_text = row["summary"] + row["changes"]
        assert "UNPUBLISHED-COPY" not in audit_text
        assert "An answer." not in audit_text

    listed = await api.client.get(FAQS, headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()["items"] == []
    detail = await api.client.get(
        f"{FAQS}/{faq['id']}", headers=admin_headers
    )
    assert detail.status_code == 404
    assert detail.json()["error"]["code"] == "not_found"


async def test_fixed_collections_refuse_delete_for_both_roles(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    items = (
        (PAGE_SECTIONS, await hero_id(db_session)),
        (LEGAL, await legal_id(db_session, "privacy")),
        (SETTINGS, await settings_id(db_session)),
    )

    for path, item_id in items:
        for headers in (editor_headers, admin_headers):
            response = await api.client.delete(
                f"{path}/{item_id}", headers=headers
            )
            assert response.status_code == 409, (path, response.text)
            assert response.json()["error"]["code"] == "invalid_state"

    assert await content_audit(db_session) == []


async def test_editor_own_referenced_category_returns_category_in_use(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    category = await create_category(api, headers, slug="own-used-category")
    service = await create_service(
        api,
        headers,
        slug="own-used-service",
        category_id=category["id"],
    )

    response = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "category_in_use"
    assert (
        await stored_deleted_at(
            db_session, "service_categories", UUID(category["id"])
        )
        is None
    )
    assert [row["action"] for row in await content_audit(db_session)] == [
        "content.create",
        "content.create",
    ]
    assert service["draft"]["data"]["category_id"] == category["id"]


async def test_delete_missing_deleted_and_auth_refusals(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    _, aal1_headers = await staff_headers(
        db_session, private_key, role="Editor", aal="aal1"
    )
    faq = await create_faq(api, editor_headers, question="DELETE-TWICE")

    first = await api.client.delete(f"{FAQS}/{faq['id']}", headers=editor_headers)
    second = await api.client.delete(f"{FAQS}/{faq['id']}", headers=editor_headers)
    unknown = await api.client.delete(
        f"{FAQS}/{uuid4()}", headers=editor_headers
    )
    assert first.status_code == 204
    assert second.status_code == 404
    assert second.json()["error"]["code"] == "not_found"
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"

    admin_faq = await create_faq(api, admin_headers, question="AUTH-COPY")
    anonymous = await api.client.delete(f"{FAQS}/{admin_faq['id']}")
    aal1 = await api.client.delete(
        f"{FAQS}/{admin_faq['id']}", headers=aal1_headers
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"
    assert aal1.status_code == 403
    assert aal1.json()["error"]["code"] == "mfa_required"
    assert (
        await stored_deleted_at(db_session, "faqs", UUID(admin_faq["id"]))
        is None
    )


async def test_list_and_detail_hydrate_identity_creator_not_version_author(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    admin_id, admin_headers = await staff_headers(db_session, private_key)
    faq = await create_faq(api, editor_headers, question="CREATOR-COPY")
    assert faq["created_by"] == {"id": str(editor_id), "name": "Editor user"}
    saved = await save_draft(
        api,
        FAQS,
        faq["id"],
        admin_headers,
        faq_data(question="ADMIN-EDITED-COPY"),
        expected_version_id=faq["draft"]["id"],
    )
    assert saved.status_code == 200, saved.text

    listed = await api.client.get(FAQS, headers=editor_headers)
    assert listed.status_code == 200
    item = listed.json()["items"][0]
    assert item["created_by"] == {"id": str(editor_id), "name": "Editor user"}
    assert item["updated_by"] == {"id": str(admin_id), "name": "Admin user"}

    detail = await api.client.get(f"{FAQS}/{faq['id']}", headers=editor_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["created_by"] == {"id": str(editor_id), "name": "Editor user"}
    assert body["updated_by"] == {"id": str(admin_id), "name": "Admin user"}
    assert body["draft"]["created_by"] == {
        "id": str(admin_id),
        "name": "Admin user",
    }

    deleted = await api.client.delete(
        f"{FAQS}/{faq['id']}", headers=editor_headers
    )
    assert deleted.status_code == 204, deleted.text
