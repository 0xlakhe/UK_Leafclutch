"""P4.3-P4.6: services, categories, FAQs, site settings and legal pages.

The tests use the local Docker PostgreSQL through the shared transactional
fixtures. Tokens are minted locally; no Supabase project or Next.js hook is
called. Audit assertions check that editorial copy never reaches an audit row.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.auth_helpers import create_profile, mint_token

SERVICES = "/api/v1/admin/content/services"
CATEGORIES = "/api/v1/admin/content/service-categories"
PROJECTS = "/api/v1/admin/content/projects"
PROOF_ITEMS = "/api/v1/admin/content/proof-items"
FAQS = "/api/v1/admin/content/faqs"
LEGAL = "/api/v1/admin/content/legal-pages"
SETTINGS = "/api/v1/admin/content/site-settings"
PREVIEW = "/api/v1/admin/preview"
PUBLIC_LANDING = "/api/v1/public/landing"
PUBLIC_SITE = "/api/v1/public/site"
PUBLIC_LEGAL = "/api/v1/public/legal"
LEGAL_KEYS = ["privacy", "cookies", "terms", "accessibility"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def staff_headers(
    db_session,
    private_key,
    *,
    role: str = "Admin",
    aal: str = "aal2",
    name: str | None = None,
) -> tuple[UUID, dict[str, str]]:
    user_id = await create_profile(
        db_session,
        role=role,
        name=name or f"{role} user",
        last_seen_at=datetime.now(UTC),
    )
    return user_id, bearer(mint_token(private_key, sub=user_id, aal=aal))


def service_data(
    category_id: UUID | str,
    *,
    title: str = "Web development",
    short_description: str = "Sites that convert.",
) -> dict[str, Any]:
    return {
        "collection": "services",
        "category_id": str(category_id),
        "title": title,
        "short_description": short_description,
    }


def category_data(*, name: str = "Build") -> dict[str, Any]:
    return {"collection": "service-categories", "name": name}


def faq_data(*, question: str = "How long?", answer: str = "Six weeks.") -> dict[str, Any]:
    return {"collection": "faqs", "question": question, "answer": answer}


def settings_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "collection": "site-settings",
        "legal_name": "Leafclutch UK Ltd",
        "country_of_incorporation": "England and Wales",
        "geographic_address": "1 Example Street, London",
        "contact_email": "hello@example.test",
        "phone": None,
        "home_registry": "Companies House",
        "registration_number": "00000000",
        "head_office_location": "London",
        "legal_form": "Private limited company",
        "limited_liability_status": "Limited liability",
        "insolvency_information": None,
        "vat_number": None,
        "working_hours": [
            {"day": "Monday", "closed": False, "opens": "09:00", "closes": "17:00"},
            {"day": "Sunday", "closed": True},
        ],
        "footer_links": [{"label": "Privacy", "href": "/privacy"}],
        "seo_defaults": {
            "meta_title": "Leafclutch",
            "meta_description": "Websites for UK clients.",
        },
    }
    data.update(overrides)
    return data


def legal_data(
    *,
    title: str = "Privacy notice",
    body: str = "# Privacy\n\nWe handle data carefully.",
    effective_on: str = "2026-11-28",
) -> dict[str, Any]:
    return {
        "collection": "legal-pages",
        "title": title,
        "body": body,
        "effective_on": effective_on,
    }


async def create_item(api, path: str, headers: dict[str, str], payload: dict[str, Any]):
    return await api.client.post(path, json=payload, headers=headers)


async def create_category(
    api, headers: dict[str, str], *, slug: str, name: str = "Build"
) -> dict[str, Any]:
    response = await create_item(
        api, CATEGORIES, headers, {"slug": slug, "data": category_data(name=name)}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_service(
    api,
    headers: dict[str, str],
    *,
    slug: str,
    category_id: UUID | str,
    title: str = "Web development",
) -> dict[str, Any]:
    response = await create_item(
        api,
        SERVICES,
        headers,
        {
            "slug": slug,
            "data": service_data(category_id, title=title),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def save_draft(
    api,
    path: str,
    item_id: UUID | str,
    headers: dict[str, str],
    data: dict[str, Any],
    *,
    expected_version_id: str | None = None,
    if_match: str | None = None,
):
    body: dict[str, Any] = {"data": data}
    if expected_version_id is not None:
        body["expected_version_id"] = expected_version_id
    request_headers = dict(headers)
    if if_match is not None:
        request_headers["If-Match"] = if_match
    return await api.client.put(
        f"{path}/{item_id}/draft", json=body, headers=request_headers
    )


async def publish(
    api, path: str, item_id: UUID | str, headers: dict[str, str]
):
    return await api.client.post(f"{path}/{item_id}/publish", headers=headers)


async def order(
    api, path: str, headers: dict[str, str], items: list[tuple[UUID | str, int]]
):
    return await api.client.post(
        f"{path}/order",
        json={"items": [{"id": str(item), "position": position} for item, position in items]},
        headers=headers,
    )


async def content_audit(db_session) -> list[dict[str, Any]]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_type, entity_id, actor_user_id, summary, "
                "changes::text AS changes FROM audit_log "
                "WHERE action LIKE 'content.%' OR action = 'legal.approve' "
                "ORDER BY created_at, id"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


async def legal_id(db_session, key: str) -> UUID:
    value = await db_session.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = :key"), {"key": key}
    )
    assert value is not None
    return value


async def settings_id(db_session) -> UUID:
    value = await db_session.scalar(
        text("SELECT id FROM site_settings WHERE settings_key = 'site'")
    )
    assert value is not None
    return value


async def landing_services(api) -> list[dict[str, Any]]:
    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200
    return response.json()["services"]


# ---------------------------------------------------------------------------
# P4.3 services and categories
# ---------------------------------------------------------------------------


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


async def test_editor_cannot_publish_order_or_delete_collections(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    category = await create_category(api, headers, slug="editor-category")

    publish_response = await publish(api, CATEGORIES, category["id"], headers)
    order_response = await order(
        api, CATEGORIES, headers, [(category["id"], 1)]
    )
    delete_response = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )

    for response in (publish_response, order_response, delete_response):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"
    assert [row["action"] for row in await content_audit(db_session)] == [
        "content.create"
    ]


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


# ---------------------------------------------------------------------------
# P4.4 FAQs
# ---------------------------------------------------------------------------


async def create_faq(
    api,
    headers: dict[str, str],
    *,
    question: str,
    answer: str = "An answer.",
) -> dict[str, Any]:
    response = await create_item(
        api, FAQS, headers, {"data": faq_data(question=question, answer=answer)}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def landing_faqs(api) -> list[dict[str, Any]]:
    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200
    return response.json()["faqs"]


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


# ---------------------------------------------------------------------------
# P4.5 site settings
# ---------------------------------------------------------------------------


async def test_site_settings_are_a_fixed_versioned_singleton(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    singleton = await settings_id(db_session)

    listed = await api.client.get(SETTINGS, headers=headers)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == str(singleton)
    assert items[0]["collection"] == "site-settings"
    assert items[0]["key"] == "site"
    assert items[0]["slug"] is None
    assert items[0]["draft_version_id"] is None
    assert items[0]["published_version_id"] is None

    create = await create_item(
        api, SETTINGS, headers, {"data": settings_data()}
    )
    order_response = await order(api, SETTINGS, headers, [(singleton, 1)])
    delete = await api.client.delete(f"{SETTINGS}/{singleton}", headers=headers)

    assert create.status_code == 422
    assert create.json()["error"]["code"] == "validation_error"
    assert order_response.status_code == 409
    assert order_response.json()["error"]["code"] == "invalid_state"
    assert delete.status_code == 409
    assert delete.json()["error"]["code"] == "invalid_state"


async def test_site_settings_publish_and_public_site_reflection(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    singleton = await settings_id(db_session)

    before = await api.client.get(PUBLIC_SITE)
    assert before.status_code == 404

    draft = await save_draft(
        api,
        SETTINGS,
        singleton,
        headers,
        settings_data(legal_name="FIRST-LEGAL-NAME"),
    )
    assert draft.status_code == 200, draft.text
    first_version = draft.json()["id"]

    still_hidden = await api.client.get(PUBLIC_SITE)
    assert still_hidden.status_code == 404

    published = await publish(api, SETTINGS, singleton, headers)
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == first_version

    site = await api.client.get(PUBLIC_SITE)
    assert site.status_code == 200
    body = site.json()
    assert body["legal_name"] == "FIRST-LEGAL-NAME"
    assert body["contact_email"] == "hello@example.test"
    assert body["registration_number"] == "00000000"
    assert body["working_hours"][0] == {
        "day": "Monday",
        "closed": False,
        "opens": "09:00",
        "closes": "17:00",
    }
    assert body["footer_links"] == [{"label": "Privacy", "href": "/privacy"}]
    assert body["seo_defaults"]["meta_title"] == "Leafclutch"
    assert body["legal_pages"] == []
    assert body["privacy_notice"] is None

    second = await save_draft(
        api,
        SETTINGS,
        singleton,
        headers,
        settings_data(legal_name="SECOND-LEGAL-NAME"),
        expected_version_id=first_version,
    )
    assert second.status_code == 200
    unpublished_edit = await api.client.get(PUBLIC_SITE)
    assert unpublished_edit.json()["legal_name"] == "FIRST-LEGAL-NAME"

    stale = await save_draft(
        api,
        SETTINGS,
        singleton,
        headers,
        settings_data(legal_name="STALE-LEGAL-NAME"),
        expected_version_id=first_version,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    published_second = await publish(api, SETTINGS, singleton, headers)
    assert published_second.status_code == 200
    assert (await api.client.get(PUBLIC_SITE)).json()["legal_name"] == (
        "SECOND-LEGAL-NAME"
    )

    rolled_back = await api.client.post(
        f"{SETTINGS}/{singleton}/rollback",
        json={"version_id": first_version},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    assert (await api.client.get(PUBLIC_SITE)).json()["legal_name"] == (
        "FIRST-LEGAL-NAME"
    )

    unpublished = await api.client.post(
        f"{SETTINGS}/{singleton}/unpublish", headers=headers
    )
    assert unpublished.status_code == 200
    assert (await api.client.get(PUBLIC_SITE)).status_code == 404

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.draft",
        "content.publish",
        "content.draft",
        "content.publish",
        "content.rollback",
        "content.unpublish",
    ]
    assert all(row["actor_user_id"] == admin_id for row in audit)
    assert all("LEGAL-NAME" not in row["changes"] for row in audit)
    assert all("hello@example.test" not in row["changes"] for row in audit)
    assert all("LEGAL-NAME" not in row["summary"] for row in audit)


async def test_site_settings_reject_an_invalid_stored_shape(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    singleton = await settings_id(db_session)

    invalid_hours = await save_draft(
        api,
        SETTINGS,
        singleton,
        headers,
        settings_data(
            working_hours=[
                {"day": "Monday", "closed": False, "opens": "09:00"}
            ]
        ),
    )
    duplicate_days = await save_draft(
        api,
        SETTINGS,
        singleton,
        headers,
        settings_data(
            working_hours=[
                {"day": "Monday", "closed": True},
                {"day": "Monday", "closed": True},
            ]
        ),
    )

    for response in (invalid_hours, duplicate_days):
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"
    assert [row["action"] for row in await content_audit(db_session)] == []


# ---------------------------------------------------------------------------
# P4.6 legal pages and approval
# ---------------------------------------------------------------------------


async def approve(
    api,
    item_id: UUID | str,
    headers: dict[str, str],
    version_id: str,
):
    return await api.client.post(
        f"/api/v1/admin/legal-pages/{item_id}/approve",
        json={"version_id": version_id},
        headers=headers,
    )


async def test_legal_pages_are_four_fixed_keys_and_refuse_mutations(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, admin_headers = await staff_headers(db_session, private_key)
    page = await legal_id(db_session, "privacy")

    listed = await api.client.get(LEGAL, headers=editor_headers)
    assert listed.status_code == 200
    assert [item["key"] for item in listed.json()["items"]] == LEGAL_KEYS
    assert [item["slug"] for item in listed.json()["items"]] == LEGAL_KEYS

    create = await create_item(api, LEGAL, editor_headers, {"data": legal_data()})
    order_response = await order(api, LEGAL, admin_headers, [(page, 1)])
    delete = await api.client.delete(f"{LEGAL}/{page}", headers=admin_headers)

    assert create.status_code == 422
    assert create.json()["error"]["code"] == "validation_error"
    assert order_response.status_code == 409
    assert order_response.json()["error"]["code"] == "invalid_state"
    assert delete.status_code == 409
    assert delete.json()["error"]["code"] == "invalid_state"


async def test_legal_approval_requires_a_different_admin(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, author_headers = await staff_headers(
        db_session, private_key, name="Author Admin"
    )
    _, other_headers = await staff_headers(
        db_session, private_key, name="Approver Admin"
    )
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await staff_headers(db_session, private_key, aal="aal1")
    privacy = await legal_id(db_session, "privacy")

    draft = await save_draft(
        api,
        LEGAL,
        privacy,
        author_headers,
        legal_data(title="DRAFT-TITLE", body="DRAFT-BODY"),
    )
    assert draft.status_code == 200, draft.text
    draft_id = draft.json()["id"]

    editor = await approve(api, privacy, editor_headers, draft_id)
    aal1 = await approve(api, privacy, aal1_headers, draft_id)
    self_approval = await approve(api, privacy, author_headers, draft_id)

    assert editor.status_code == 403
    assert editor.json()["error"]["code"] == "forbidden"
    assert aal1.status_code == 403
    assert aal1.json()["error"]["code"] == "mfa_required"
    assert self_approval.status_code == 409
    assert self_approval.json()["error"]["code"] == "invalid_state"

    stored = (
        await db_session.execute(
            text(
                "SELECT author_id, approver_id, approved_at "
                "FROM legal_page_versions WHERE id = :id"
            ),
            {"id": draft_id},
        )
    ).one()
    assert stored.author_id == author_id
    assert stored.approver_id is None
    assert stored.approved_at is None
    detail = await api.client.get(f"{LEGAL}/{privacy}", headers=author_headers)
    assert detail.json()["draft_version_id"] == draft_id

    approved = await approve(api, privacy, other_headers, draft_id)
    assert approved.status_code == 200, approved.text
    approved_body = approved.json()
    assert approved_body["draft_version_id"] != draft_id
    assert approved_body["draft"]["version_number"] == 2
    assert approved_body["draft"]["data"]["title"] == "DRAFT-TITLE"
    assert approved_body["draft"]["data"]["body"] == "DRAFT-BODY"
    assert approved_body["published_version_id"] is None

    clone = (
        await db_session.execute(
            text(
                "SELECT author_id, approver_id, approved_at "
                "FROM legal_page_versions WHERE id = :id"
            ),
            {"id": approved_body["draft_version_id"]},
        )
    ).one()
    assert clone.author_id == author_id
    assert clone.approver_id is not None
    assert clone.approved_at is not None

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == ["content.draft", "legal.approve"]
    assert all("DRAFT-TITLE" not in row["changes"] for row in audit)
    assert all("DRAFT-BODY" not in row["changes"] for row in audit)
    assert all("DRAFT-TITLE" not in row["summary"] for row in audit)


async def test_legal_publish_requires_approval_and_public_reads_are_approved_only(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, author_headers = await staff_headers(db_session, private_key, name="Author")
    _, approver_headers = await staff_headers(
        db_session, private_key, name="Approver"
    )
    privacy = await legal_id(db_session, "privacy")
    terms = await legal_id(db_session, "terms")

    unapproved = await save_draft(
        api,
        LEGAL,
        privacy,
        author_headers,
        legal_data(
            title="PRIVACY-TITLE",
            body="PRIVACY-BODY",
            effective_on="2026-11-28",
        ),
    )
    assert unapproved.status_code == 200
    blocked = await publish(api, LEGAL, privacy, approver_headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"
    assert (await api.client.get(f"{PUBLIC_LEGAL}/privacy")).status_code == 404

    approved = await approve(
        api, privacy, approver_headers, unapproved.json()["id"]
    )
    assert approved.status_code == 200
    published = await publish(api, LEGAL, privacy, approver_headers)
    assert published.status_code == 200, published.text
    assert (
        published.json()["published_version_id"]
        == approved.json()["draft_version_id"]
    )

    public_page = await api.client.get(f"{PUBLIC_LEGAL}/privacy")
    assert public_page.status_code == 200
    page = public_page.json()
    assert page["key"] == "privacy"
    assert page["slug"] == "privacy"
    assert page["title"] == "PRIVACY-TITLE"
    assert page["body"] == "PRIVACY-BODY"
    assert page["version_number"] == 2
    assert page["effective_on"] == "2026-11-28"

    site = await api.client.get(PUBLIC_SITE)
    assert site.status_code == 404

    terms_draft = await save_draft(
        api, LEGAL, terms, author_headers, legal_data(title="TERMS-TITLE")
    )
    terms_approved = await approve(
        api, terms, approver_headers, terms_draft.json()["id"]
    )
    assert terms_approved.status_code == 200
    assert (await publish(api, LEGAL, terms, approver_headers)).status_code == 200

    # Publish settings so /site can expose the approved legal links.
    singleton = await settings_id(db_session)
    await save_draft(api, SETTINGS, singleton, approver_headers, settings_data())
    assert (await publish(api, SETTINGS, singleton, approver_headers)).status_code == 200
    site = await api.client.get(PUBLIC_SITE)
    assert site.status_code == 200
    assert [item["key"] for item in site.json()["legal_pages"]] == [
        "privacy",
        "terms",
    ]
    assert site.json()["privacy_notice"]["title"] == "PRIVACY-TITLE"
    assert site.json()["privacy_notice"]["version_label"] == "Version 2"

    # A fresh draft is unapproved; the public page stays on the approved version.
    fresh = await save_draft(
        api,
        LEGAL,
        privacy,
        author_headers,
        legal_data(title="UNPUBLISHED-TITLE", body="UNPUBLISHED-BODY"),
        expected_version_id=approved.json()["draft_version_id"],
    )
    assert fresh.status_code == 200
    still_blocked = await publish(api, LEGAL, privacy, approver_headers)
    assert still_blocked.status_code == 409
    assert still_blocked.json()["error"]["code"] == "approval_required"
    public_page = await api.client.get(f"{PUBLIC_LEGAL}/privacy")
    assert public_page.json()["title"] == "PRIVACY-TITLE"
    assert public_page.json()["version_number"] == 2

    fresh_approved = await approve(
        api, privacy, approver_headers, fresh.json()["id"]
    )
    assert fresh_approved.status_code == 200
    assert fresh_approved.json()["draft"]["version_number"] == 4
    assert (await publish(api, LEGAL, privacy, author_headers)).status_code == 200
    public_page = await api.client.get(f"{PUBLIC_LEGAL}/privacy")
    assert public_page.json()["title"] == "UNPUBLISHED-TITLE"
    assert public_page.json()["version_number"] == 4

    rolled_back = await api.client.post(
        f"{LEGAL}/{privacy}/rollback",
        json={"version_id": approved.json()["draft_version_id"]},
        headers=approver_headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    public_page = await api.client.get(f"{PUBLIC_LEGAL}/privacy")
    assert public_page.json()["title"] == "PRIVACY-TITLE"

    unpublished = await api.client.post(
        f"{LEGAL}/{privacy}/unpublish", headers=approver_headers
    )
    assert unpublished.status_code == 200
    assert (await api.client.get(f"{PUBLIC_LEGAL}/privacy")).status_code == 404
    site = await api.client.get(PUBLIC_SITE)
    assert [item["key"] for item in site.json()["legal_pages"]] == ["terms"]

    # The unpublish clone carries no approval, so it cannot be published again.
    republish = await publish(api, LEGAL, privacy, approver_headers)
    assert republish.status_code == 409
    assert republish.json()["error"]["code"] == "approval_required"

    audit = await content_audit(db_session)
    assert "legal.approve" in [row["action"] for row in audit]
    assert all("TITLE" not in row["changes"] for row in audit)
    assert all("BODY" not in row["changes"] for row in audit)


async def test_legal_approval_is_bound_to_its_immutable_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, author_headers = await staff_headers(db_session, private_key, name="Author")
    _, approver_headers = await staff_headers(
        db_session, private_key, name="Approver"
    )
    privacy = await legal_id(db_session, "privacy")

    draft = await save_draft(
        api, LEGAL, privacy, author_headers, legal_data(title="VERSION-ONE")
    )
    approved_one = await approve(
        api, privacy, approver_headers, draft.json()["id"]
    )
    approved_one_id = approved_one.json()["draft_version_id"]

    newer = await save_draft(
        api,
        LEGAL,
        privacy,
        author_headers,
        legal_data(title="VERSION-TWO"),
        expected_version_id=approved_one_id,
    )
    assert newer.status_code == 200
    assert newer.json()["version_number"] == 3

    # The older approved version cannot be approved again as the current draft.
    stale_approval = await approve(
        api, privacy, approver_headers, approved_one_id
    )
    assert stale_approval.status_code == 409
    assert stale_approval.json()["error"]["code"] == "invalid_state"

    # The database refuses to publish a pointer to the unapproved draft.
    with pytest.raises(DBAPIError, match="requires approval"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE legal_pages SET published_version_id = :version "
                    "WHERE id = :id"
                ),
                {"version": newer.json()["id"], "id": privacy},
            )

    with pytest.raises(DBAPIError):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE legal_page_versions SET body = 'MUTATED' WHERE id = :id"
                ),
                {"id": approved_one_id},
            )

    # An approval recorded on one version never carries to the next draft.
    approved_two = await approve(
        api, privacy, approver_headers, newer.json()["id"]
    )
    assert approved_two.status_code == 200
    assert approved_two.json()["draft"]["version_number"] == 4
    assert (await publish(api, LEGAL, privacy, approver_headers)).status_code == 200

    # Rolling back to an older version that was never approved is blocked too.
    unapproved_rollback = await api.client.post(
        f"{LEGAL}/{privacy}/rollback",
        json={"version_id": draft.json()["id"]},
        headers=approver_headers,
    )
    assert unapproved_rollback.status_code == 409
    assert unapproved_rollback.json()["error"]["code"] == "approval_required"
    page = await api.client.get(f"{PUBLIC_LEGAL}/privacy")
    assert page.json()["version_number"] == 4

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit].count("legal.approve") == 2


async def test_legal_preview_renders_an_unapproved_draft_with_noindex(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    terms = await legal_id(db_session, "terms")
    draft = await save_draft(
        api,
        LEGAL,
        terms,
        headers,
        legal_data(title="PREVIEW-TITLE", body="PREVIEW-BODY"),
    )

    response = await api.client.get(
        f"{PREVIEW}/legal-pages/{terms}", headers=headers
    )

    assert draft.status_code == 200
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    assert response.json()["published"] is None
    assert response.json()["draft"]["data"]["body"] == "PREVIEW-BODY"
