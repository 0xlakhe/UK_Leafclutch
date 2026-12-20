from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.admin_collections_helpers import (
    CATEGORIES,
    FAQS,
    LEGAL,
    PROJECTS,
    PROOF_ITEMS,
    SERVICES,
    SETTINGS,
    content_audit,
    create_category,
    create_faq,
    create_service,
    faq_data,
    landing_faqs,
    landing_services,
    order,
    publish,
    save_draft,
    service_data,
    staff_headers,
)


async def test_registry_exposes_the_implemented_collections(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    for path in (SERVICES, CATEGORIES, PROJECTS, PROOF_ITEMS, FAQS, LEGAL, SETTINGS):
        response = await api.client.get(path, headers=headers)
        assert response.status_code == 200, path
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-robots-tag"] == "noindex"

    products = await api.client.get(
        "/api/v1/admin/content/products", headers=headers
    )
    assert products.status_code == 200
    assert products.json()["items"] == []

async def test_editor_creates_a_category_and_service_with_immutable_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )

    category = await create_category(
        api, headers, slug="build", name="CATEGORY-COPY"
    )
    service = await create_service(
        api,
        headers,
        slug="web-development",
        category_id=category["id"],
        title="SERVICE-COPY",
    )

    assert category["collection"] == "service-categories"
    assert category["slug"] == "build"
    assert category["key"] is None
    assert category["draft"]["version_number"] == 1
    assert category["draft"]["data"]["name"] == "CATEGORY-COPY"
    assert category["draft"]["created_by"]["id"] == str(editor_id)
    assert category["published"] is None

    assert service["collection"] == "services"
    assert service["slug"] == "web-development"
    assert service["draft"]["version_number"] == 1
    assert service["draft"]["data"]["category_id"] == category["id"]
    assert service["draft"]["data"]["title"] == "SERVICE-COPY"

    first_id = service["draft"]["id"]
    second = await save_draft(
        api,
        SERVICES,
        service["id"],
        headers,
        service_data(category["id"], title="SECOND-COPY"),
        expected_version_id=first_id,
    )
    assert second.status_code == 200, second.text
    assert second.json()["version_number"] == 2

    stale = await save_draft(
        api,
        SERVICES,
        service["id"],
        headers,
        service_data(category["id"], title="STALE-COPY"),
        expected_version_id=first_id,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    versions = await api.client.get(
        f"{SERVICES}/{service['id']}/versions", headers=headers
    )
    assert [item["version_number"] for item in versions.json()["items"]] == [2, 1]
    first = await api.client.get(
        f"{SERVICES}/{service['id']}/versions/{first_id}", headers=headers
    )
    assert first.json()["data"]["title"] == "SERVICE-COPY"

    with pytest.raises(DBAPIError):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE service_versions SET title = 'MUTATED' WHERE id = :id"),
                {"id": first_id},
            )

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.create",
        "content.create",
        "content.draft",
    ]
    assert all(row["actor_user_id"] == editor_id for row in audit)
    assert all("COPY" not in row["summary"] for row in audit)
    assert all("COPY" not in row["changes"] for row in audit)

async def test_editor_cannot_publish_or_order_but_can_delete_own_category(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    category = await create_category(api, headers, slug="editor-category")

    publish_response = await publish(api, CATEGORIES, category["id"], headers)
    order_response = await order(
        api, CATEGORIES, headers, [(category["id"], 1)]
    )
    delete_response = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )

    for response in (publish_response, order_response):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"
    assert delete_response.status_code == 204, delete_response.text
    stored = await db_session.scalar(
        text("SELECT deleted_at FROM service_categories WHERE id = :id"),
        {"id": category["id"]},
    )
    assert stored is not None
    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == ["content.create", "content.delete"]
    assert audit[-1]["actor_user_id"] == editor_id

async def test_aal1_admin_cannot_publish_or_order(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    _, headers = await staff_headers(db_session, private_key, aal="aal1")
    category = await create_category(api, admin_headers, slug="aal1-category")

    publish_response = await publish(api, CATEGORIES, category["id"], headers)
    order_response = await order(
        api, CATEGORIES, headers, [(category["id"], 1)]
    )

    for response in (publish_response, order_response):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "mfa_required"

async def test_category_and_service_order_drive_the_public_landing(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    build = await create_category(api, headers, slug="build", name="Build")
    brand = await create_category(api, headers, slug="brand", name="Brand")
    for category in (build, brand):
        assert (await publish(api, CATEGORIES, category["id"], headers)).status_code == 200

    build_one = await create_service(
        api, headers, slug="build-one", category_id=build["id"], title="Build one"
    )
    build_two = await create_service(
        api, headers, slug="build-two", category_id=build["id"], title="Build two"
    )
    brand_one = await create_service(
        api, headers, slug="brand-one", category_id=brand["id"], title="Brand one"
    )
    for service in (build_one, build_two, brand_one):
        assert (await publish(api, SERVICES, service["id"], headers)).status_code == 200

    initial = await landing_services(api)
    assert [group["category"]["name"] for group in initial] == ["Build", "Brand"]
    assert [item["title"] for item in initial[0]["items"]] == [
        "Build one",
        "Build two",
    ]

    category_order = await order(
        api, CATEGORIES, headers, [(brand["id"], 1), (build["id"], 2)]
    )
    service_order = await order(
        api, SERVICES, headers, [(build_two["id"], 1), (build_one["id"], 2)]
    )

    assert category_order.status_code == 200, category_order.text
    assert service_order.status_code == 200, service_order.text
    assert [item["id"] for item in category_order.json()["items"]] == [
        brand["id"],
        build["id"],
    ]
    assert [item["id"] for item in service_order.json()["items"]][:2] == [
        build_two["id"],
        build_one["id"],
    ]

    reordered = await landing_services(api)
    assert [group["category"]["name"] for group in reordered] == ["Brand", "Build"]
    assert [item["title"] for item in reordered[1]["items"]] == [
        "Build two",
        "Build one",
    ]

    audit = await content_audit(db_session)
    order_rows = [row for row in audit if row["action"] == "content.order"]
    assert len(order_rows) == 4
    assert all("COPY" not in row["changes"] for row in order_rows)

async def test_service_list_filters_by_category_and_search(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    build = await create_category(api, headers, slug="build", name="Build")
    brand = await create_category(api, headers, slug="brand", name="Brand")
    await create_service(
        api, headers, slug="web-development", category_id=build["id"], title="Web"
    )
    await create_service(
        api, headers, slug="logo-design", category_id=brand["id"], title="Logo"
    )

    filtered = await api.client.get(
        SERVICES, params={"category_id": brand["id"]}, headers=headers
    )
    searched = await api.client.get(SERVICES, params={"q": "logo"}, headers=headers)

    assert filtered.status_code == 200
    assert [item["slug"] for item in filtered.json()["items"]] == ["logo-design"]
    assert [item["slug"] for item in searched.json()["items"]] == ["logo-design"]

async def test_service_publish_requires_a_published_category(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    category = await create_category(api, headers, slug="draft-category")
    service = await create_service(
        api, headers, slug="draft-service", category_id=category["id"]
    )

    blocked = await publish(api, SERVICES, service["id"], headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"
    assert await landing_services(api) == []

    published_category = await publish(api, CATEGORIES, category["id"], headers)
    assert published_category.status_code == 200
    published_service = await publish(api, SERVICES, service["id"], headers)
    assert published_service.status_code == 200, published_service.text

    groups = await landing_services(api)
    assert [group["category"]["slug"] for group in groups] == ["draft-category"]
    assert [item["slug"] for item in groups[0]["items"]] == ["draft-service"]

async def test_category_dependency_returns_category_in_use(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    category = await create_category(api, headers, slug="used-category")
    await publish(api, CATEGORIES, category["id"], headers)
    service = await create_service(
        api, headers, slug="used-service", category_id=category["id"]
    )
    await publish(api, SERVICES, service["id"], headers)

    unpublish = await api.client.post(
        f"{CATEGORIES}/{category['id']}/unpublish", headers=headers
    )
    delete = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )

    assert unpublish.status_code == 409
    assert unpublish.json()["error"]["code"] == "category_in_use"
    assert delete.status_code == 409
    assert delete.json()["error"]["code"] == "category_in_use"

    draft_category = await create_category(api, headers, slug="draft-reference")
    await create_service(
        api, headers, slug="draft-reference-service", category_id=draft_category["id"]
    )
    draft_delete = await api.client.delete(
        f"{CATEGORIES}/{draft_category['id']}", headers=headers
    )
    assert draft_delete.status_code == 409
    assert draft_delete.json()["error"]["code"] == "category_in_use"

    with pytest.raises(DBAPIError, match="cannot be unpublished"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE service_categories SET published_version_id = NULL "
                    "WHERE id = :id"
                ),
                {"id": category["id"]},
            )

    with pytest.raises(DBAPIError, match="cannot be deleted"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE service_categories SET deleted_at = now() WHERE id = :id"
                ),
                {"id": draft_category["id"]},
            )

    # A category with no referring versions can be unpublished and deleted.
    free = await create_category(api, headers, slug="free-category")
    await publish(api, CATEGORIES, free["id"], headers)
    assert (
        await api.client.post(
            f"{CATEGORIES}/{free['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    deleted = await api.client.delete(f"{CATEGORIES}/{free['id']}", headers=headers)
    assert deleted.status_code == 204
    assert [row["action"] for row in await content_audit(db_session)][-2:] == [
        "content.unpublish",
        "content.delete",
    ]

async def test_faq_lifecycle_versions_rollback_and_public_reads(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)

    first = await create_faq(
        api, headers, question="FIRST-QUESTION", answer="FIRST-ANSWER"
    )
    second = await create_faq(api, headers, question="SECOND-QUESTION")
    assert first["slug"] is None
    assert first["key"] is None
    assert first["draft"]["data"]["question"] == "FIRST-QUESTION"

    published_first = await publish(api, FAQS, first["id"], headers)
    assert published_first.status_code == 200, published_first.text
    assert published_first.json()["published_version_id"] == first["draft"]["id"]

    second_version = await save_draft(
        api,
        FAQS,
        first["id"],
        headers,
        faq_data(question="EDITED-QUESTION", answer="EDITED-ANSWER"),
        expected_version_id=first["draft"]["id"],
    )
    assert second_version.status_code == 200
    submitted = await api.client.post(
        f"{FAQS}/{first['id']}/submit", headers=headers
    )
    assert submitted.status_code == 200
    assert submitted.json()["draft_state"] == "in_review"
    published_second = await publish(api, FAQS, first["id"], headers)
    assert published_second.status_code == 200
    assert published_second.json()["published_version_id"] == second_version.json()["id"]

    first_faq = next(
        item for item in await landing_faqs(api) if item["id"] == first["id"]
    )
    assert first_faq["question"] == "EDITED-QUESTION"
    assert first_faq["answer"] == "EDITED-ANSWER"

    published_other = await publish(api, FAQS, second["id"], headers)
    assert published_other.status_code == 200
    assert [item["id"] for item in await landing_faqs(api)] == [
        first["id"],
        second["id"],
    ]

    reordered = await order(
        api, FAQS, headers, [(second["id"], 1), (first["id"], 2)]
    )
    assert reordered.status_code == 200, reordered.text
    assert [item["id"] for item in reordered.json()["items"]] == [
        second["id"],
        first["id"],
    ]
    assert [item["id"] for item in await landing_faqs(api)] == [
        second["id"],
        first["id"],
    ]

    rolled_back = await api.client.post(
        f"{FAQS}/{first['id']}/rollback",
        json={"version_id": first["draft"]["id"]},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    assert rolled_back.json()["published"]["data"]["question"] == "FIRST-QUESTION"
    assert [
        item["question"] for item in await landing_faqs(api) if item["id"] == first["id"]
    ] == ["FIRST-QUESTION"]

    unpublished = await api.client.post(
        f"{FAQS}/{second['id']}/unpublish", headers=headers
    )
    assert unpublished.status_code == 200
    assert [item["id"] for item in await landing_faqs(api)] == [first["id"]]

    versions = await api.client.get(
        f"{FAQS}/{first['id']}/versions", headers=headers
    )
    assert [item["version_number"] for item in versions.json()["items"]] == [2, 1]

    detail = await api.client.get(f"{FAQS}/{first['id']}", headers=headers)
    assert detail.json()["published"]["version_number"] == 1
    assert detail.json()["draft"]["version_number"] == 2

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.create",
        "content.create",
        "content.publish",
        "content.draft",
        "content.submit",
        "content.publish",
        "content.publish",
        "content.order",
        "content.order",
        "content.rollback",
        "content.unpublish",
    ]
    assert all(row["actor_user_id"] == admin_id for row in audit)
    assert all("QUESTION" not in row["changes"] for row in audit)
    assert all("ANSWER" not in row["changes"] for row in audit)
    assert all("QUESTION" not in row["summary"] for row in audit)

async def test_faq_delete_is_a_soft_delete_and_hides_the_item(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    faq = await create_faq(api, headers, question="DELETE-QUESTION")

    response = await api.client.delete(f"{FAQS}/{faq['id']}", headers=headers)

    assert response.status_code == 204
    listed = await api.client.get(FAQS, headers=headers)
    assert listed.json()["items"] == []
    stored = await db_session.scalar(
        text("SELECT deleted_at FROM faqs WHERE id = :id"), {"id": faq["id"]}
    )
    assert stored is not None
    audit = await content_audit(db_session)
    assert audit[-1]["action"] == "content.delete"
    assert "DELETE-QUESTION" not in audit[-1]["changes"]
