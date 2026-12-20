"""P4.1, P4.2, P4.7, P4.8 and P4.9: the admin content page-section slice.

The tests use the local Docker PostgreSQL through the shared transactional
fixtures. Tokens are minted locally; no Supabase project or Next.js hook is
called. Audit assertions check that published copy never reaches an audit row.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.auth_helpers import create_profile, mint_token

CONTENT = "/api/v1/admin/content/page-sections"
PREVIEW = "/api/v1/admin/preview/page-sections"
SECTION_KEYS = [
    "hero",
    "proof_figures",
    "services",
    "not_sure",
    "featured_work",
    "how_we_work",
    "about",
    "testimonials",
    "faqs",
    "contact",
]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def staff_headers(
    db_session,
    private_key,
    *,
    role: str = "Admin",
    aal: str = "aal2",
) -> tuple[UUID, dict[str, str]]:
    user_id = await create_profile(
        db_session,
        role=role,
        name=f"{role} user",
        last_seen_at=datetime.now(UTC),
    )
    return user_id, bearer(mint_token(private_key, sub=user_id, aal=aal))


async def section_id(db_session, key: str) -> UUID:
    value = await db_session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = :key"),
        {"key": key},
    )
    assert value is not None
    return value


def hero_payload(headline: str = "A clearer website for UK clients") -> dict[str, Any]:
    return {
        "data": {
            "collection": "page-sections",
            "payload": {"section_key": "hero", "headline": headline},
        }
    }


async def save_draft(
    api,
    section: UUID,
    headers: dict[str, str],
    *,
    headline: str,
    expected_version_id: str | None = None,
    if_match: str | None = None,
):
    body = hero_payload(headline)
    if expected_version_id is not None:
        body["expected_version_id"] = expected_version_id
    request_headers = dict(headers)
    if if_match is not None:
        request_headers["If-Match"] = if_match
    return await api.client.put(
        f"{CONTENT}/{section}/draft", json=body, headers=request_headers
    )


async def publish(api, section: UUID, headers: dict[str, str], version_id: str | None = None):
    body = {"version_id": version_id} if version_id is not None else None
    return await api.client.post(
        f"{CONTENT}/{section}/publish", json=body, headers=headers
    )


async def content_audit(db_session) -> list[dict[str, Any]]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_type, entity_id, actor_user_id, summary, "
                "changes::text AS changes FROM audit_log "
                "WHERE action LIKE 'content.%' ORDER BY created_at, id"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


class FakeRevalidator:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def revalidate(
        self,
        *,
        collection: str,
        entity_id: UUID,
        version_id: UUID | None,
        action: str,
    ) -> None:
        self.calls.append(
            {
                "collection": collection,
                "entity_id": entity_id,
                "version_id": version_id,
                "action": action,
            }
        )


async def test_editor_lists_the_fixed_sections_in_position_order(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    response = await api.client.get(CONTENT, headers=headers)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    body = response.json()
    assert body["next_cursor"] is None
    assert [item["key"] for item in body["items"]] == SECTION_KEYS
    assert all(item["collection"] == "page-sections" for item in body["items"])
    assert all(item["slug"] is None for item in body["items"])
    assert all(item["published_version_id"] is None for item in body["items"])
    assert all(item["created_by"] is None for item in body["items"])
    assert all(item["updated_by"] is None for item in body["items"])


async def test_read_shows_the_identity_without_a_draft_or_published_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")

    response = await api.client.get(f"{CONTENT}/{hero}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(hero)
    assert body["key"] == "hero"
    assert body["draft_state"] == "draft"
    assert body["draft"] is None
    assert body["published"] is None
    assert body["approval"] is None
    assert body["created_by"] is None
    assert body["updated_by"] is None


async def test_aal1_staff_must_verify_the_second_factor(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor", aal="aal1")

    response = await api.client.get(CONTENT, headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"


async def test_unknown_collection_is_rejected_and_products_are_registered(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    unknown = await api.client.get("/api/v1/admin/content/not-a-collection", headers=headers)
    products = await api.client.get("/api/v1/admin/content/products", headers=headers)

    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "validation_error"
    assert products.status_code == 200
    assert products.json()["items"] == []


async def test_editor_saves_immutable_draft_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    hero = await section_id(db_session, "hero")

    first = await save_draft(api, hero, headers, headline="FIRST-HEADLINE")
    assert first.status_code == 200, first.text
    second = await save_draft(
        api,
        hero,
        headers,
        headline="SECOND-HEADLINE",
        expected_version_id=first.json()["id"],
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["version_number"] == 1
    assert second.json()["version_number"] == 2
    assert first.json()["created_by"]["id"] == str(editor_id)

    versions = await api.client.get(
        f"{CONTENT}/{hero}/versions", headers=headers
    )
    assert versions.status_code == 200
    assert [item["version_number"] for item in versions.json()["items"]] == [
        2,
        1,
    ]

    old = await api.client.get(
        f"{CONTENT}/{hero}/versions/{first.json()['id']}", headers=headers
    )
    detail = await api.client.get(f"{CONTENT}/{hero}", headers=headers)

    assert old.status_code == 200
    assert old.json()["data"]["payload"]["headline"] == "FIRST-HEADLINE"
    assert detail.json()["draft"]["version_number"] == 2
    assert detail.json()["draft"]["data"]["payload"]["headline"] == (
        "SECOND-HEADLINE"
    )

    with pytest.raises(DBAPIError):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE page_section_versions SET payload = '{}'::jsonb "
                    "WHERE id = :id"
                ),
                {"id": first.json()["id"]},
            )

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.draft",
        "content.draft",
    ]
    assert all(row["actor_user_id"] == editor_id for row in audit)
    assert all("HEADLINE" not in row["changes"] for row in audit)
    assert all("HEADLINE" not in row["summary"] for row in audit)


async def test_stale_draft_save_returns_version_conflict(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")

    first = await save_draft(api, hero, headers, headline="First")
    first_id = first.json()["id"]
    second = await save_draft(
        api,
        hero,
        headers,
        headline="Second",
        expected_version_id=first_id,
    )

    stale = await save_draft(
        api,
        hero,
        headers,
        headline="Stale",
        expected_version_id=first_id,
    )
    missing = await api.client.put(
        f"{CONTENT}/{hero}/draft",
        json=hero_payload("Missing precondition"),
        headers=headers,
    )
    mismatch = await save_draft(
        api,
        hero,
        headers,
        headline="Mismatch",
        expected_version_id=second.json()["id"],
        if_match=f'"{first_id}"',
    )

    assert second.status_code == 200
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "version_conflict"
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "validation_error"


async def test_if_match_accepts_the_quoted_draft_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")

    first = await save_draft(api, hero, headers, headline="First")
    second = await save_draft(
        api,
        hero,
        headers,
        headline="Second",
        if_match=f'"{first.json()["id"]}"',
    )

    assert second.status_code == 200
    assert second.json()["version_number"] == 2


async def test_invalid_or_mismatched_payload_is_rejected_before_storage(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")

    missing_headline = await api.client.put(
        f"{CONTENT}/{hero}/draft",
        json={
            "data": {
                "collection": "page-sections",
                "payload": {"section_key": "hero"},
            }
        },
        headers=headers,
    )
    wrong_key = await api.client.put(
        f"{CONTENT}/{hero}/draft",
        json={
            "data": {
                "collection": "page-sections",
                "payload": {"section_key": "about", "body": "About body"},
            }
        },
        headers=headers,
    )
    wrong_collection = await api.client.put(
        f"{CONTENT}/{hero}/draft",
        json={
            "data": {
                "collection": "services",
                "category_id": "00000000-0000-0000-0000-000000000001",
                "title": "Service",
                "short_description": "Description",
            }
        },
        headers=headers,
    )

    assert missing_headline.status_code == 422
    assert missing_headline.json()["error"]["code"] == "validation_error"
    assert wrong_key.status_code == 422
    assert wrong_key.json()["error"]["code"] == "validation_error"
    assert wrong_collection.status_code == 422
    assert wrong_collection.json()["error"]["code"] == "validation_error"

    stored = await db_session.scalar(
        text(
            "SELECT count(*) FROM page_section_versions "
            "WHERE page_section_id = :id"
        ),
        {"id": hero},
    )
    assert stored == 0


async def test_submit_review_and_editing_again(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    hero = await section_id(db_session, "hero")

    empty = await api.client.post(f"{CONTENT}/{hero}/submit", headers=headers)
    first = await save_draft(api, hero, headers, headline="First")
    submitted = await api.client.post(
        f"{CONTENT}/{hero}/submit", headers=headers
    )
    submitted_twice = await api.client.post(
        f"{CONTENT}/{hero}/submit", headers=headers
    )
    edited = await save_draft(
        api,
        hero,
        headers,
        headline="Edited after review",
        expected_version_id=first.json()["id"],
    )
    detail = await api.client.get(f"{CONTENT}/{hero}", headers=headers)

    assert empty.status_code == 409
    assert empty.json()["error"]["code"] == "invalid_state"
    assert submitted.status_code == 200
    assert submitted.json()["draft_state"] == "in_review"
    assert submitted.json()["draft"]["id"] == first.json()["id"]
    assert submitted_twice.status_code == 409
    assert submitted_twice.json()["error"]["code"] == "invalid_state"
    assert edited.status_code == 200
    assert detail.json()["draft_state"] == "draft"
    assert detail.json()["draft"]["version_number"] == 2

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.draft",
        "content.submit",
        "content.draft",
    ]
    assert audit[1]["actor_user_id"] == editor_id
    assert audit[1]["changes"].find("Edited") == -1


async def test_editor_cannot_publish_unpublish_rollback_or_order(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")
    await save_draft(api, hero, headers, headline="Editor draft")

    publish_response = await publish(api, hero, headers)
    unpublish = await api.client.post(
        f"{CONTENT}/{hero}/unpublish", headers=headers
    )
    rollback = await api.client.post(
        f"{CONTENT}/{hero}/rollback",
        json={"version_id": "00000000-0000-0000-0000-000000000000"},
        headers=headers,
    )
    order = await api.client.post(
        f"{CONTENT}/order",
        json={"items": [{"id": str(hero), "position": 1}]},
        headers=headers,
    )
    delete = await api.client.delete(f"{CONTENT}/{hero}", headers=headers)

    for response in (publish_response, unpublish, rollback, order):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"
    assert delete.status_code == 409
    assert delete.json()["error"]["code"] == "invalid_state"
    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == ["content.draft"]
    assert audit[0]["entity_id"] == hero


async def test_aal1_admin_cannot_publish(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, aal="aal1")
    hero = await section_id(db_session, "hero")

    response = await publish(api, hero, headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"


async def test_publish_without_a_draft_is_an_invalid_state(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")

    response = await publish(api, hero, headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_state"


async def test_admin_publishes_a_draft_and_the_public_landing_reflects_it(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    draft = await save_draft(
        api, hero, headers, headline="PUBLISHED-HEADLINE"
    )
    draft_id = draft.json()["id"]

    published = await publish(api, hero, headers)

    assert published.status_code == 200
    body = published.json()
    assert body["published_version_id"] == draft_id
    assert body["published"]["id"] == draft_id
    assert body["published"]["data"]["payload"]["headline"] == (
        "PUBLISHED-HEADLINE"
    )
    assert body["draft"]["id"] == draft_id
    assert body["draft_state"] == "draft"

    landing = await api.client.get("/api/v1/public/landing")
    assert landing.status_code == 200
    hero_section = next(
        section
        for section in landing.json()["sections"]
        if section["key"] == "hero"
    )
    assert hero_section["payload"]["headline"] == "PUBLISHED-HEADLINE"

    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.draft",
        "content.publish",
    ]
    assert audit[1]["actor_user_id"] == admin_id
    assert audit[1]["entity_id"] == hero
    assert "PUBLISHED-HEADLINE" not in audit[1]["summary"]
    assert "PUBLISHED-HEADLINE" not in audit[1]["changes"]


async def test_publish_refuses_a_stored_payload_that_no_longer_validates(
    api, db_session, keypair
) -> None:
    from app.db.ids import uuid7

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    await save_draft(api, hero, headers, headline="Valid draft")

    invalid_version_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO page_section_versions "
            "(id, page_section_id, version_number, payload) "
            "VALUES (:id, :section, 2, CAST(:payload AS jsonb))"
        ),
        {
            "id": invalid_version_id,
            "section": hero,
            "payload": json.dumps({"section_key": "hero"}),
        },
    )
    await db_session.execute(
        text(
            "UPDATE page_sections SET draft_version_id = :version "
            "WHERE id = :id"
        ),
        {"version": invalid_version_id, "id": hero},
    )
    db_session.expire_all()

    response = await publish(api, hero, headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_state"
    published_version_id = await db_session.scalar(
        text(
            "SELECT published_version_id FROM page_sections WHERE id = :id"
        ),
        {"id": hero},
    )
    assert published_version_id is None
    landing = await api.client.get("/api/v1/public/landing")
    assert all(
        section["key"] != "hero" for section in landing.json()["sections"]
    )


async def test_unpublish_clones_the_live_version_and_hides_the_section(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    await save_draft(api, hero, headers, headline="LIVE-HEADLINE")
    await publish(api, hero, headers)

    response = await api.client.post(
        f"{CONTENT}/{hero}/unpublish", headers=headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["published_version_id"] is None
    assert body["published"] is None
    assert body["draft_state"] == "draft"
    assert body["draft"]["version_number"] == 2
    assert body["draft"]["data"]["payload"]["headline"] == "LIVE-HEADLINE"

    landing = await api.client.get("/api/v1/public/landing")
    assert all(
        section["key"] != "hero" for section in landing.json()["sections"]
    )
    audit = await content_audit(db_session)
    assert [row["action"] for row in audit] == [
        "content.draft",
        "content.publish",
        "content.unpublish",
    ]
    assert "LIVE-HEADLINE" not in audit[-1]["changes"]


async def test_rollback_republishes_an_older_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    first = await save_draft(api, hero, headers, headline="OLD-HEADLINE")
    await publish(api, hero, headers)
    second = await save_draft(
        api,
        hero,
        headers,
        headline="NEW-HEADLINE",
        expected_version_id=first.json()["id"],
    )
    await publish(api, hero, headers)
    landing = await api.client.get("/api/v1/public/landing")
    assert next(
        section for section in landing.json()["sections"] if section["key"] == "hero"
    )["payload"]["headline"] == "NEW-HEADLINE"

    response = await api.client.post(
        f"{CONTENT}/{hero}/rollback",
        json={"version_id": first.json()["id"]},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["published_version_id"] == first.json()["id"]
    assert response.json()["published"]["data"]["payload"]["headline"] == (
        "OLD-HEADLINE"
    )
    landing = await api.client.get("/api/v1/public/landing")
    assert next(
        section for section in landing.json()["sections"] if section["key"] == "hero"
    )["payload"]["headline"] == "OLD-HEADLINE"

    same = await api.client.post(
        f"{CONTENT}/{hero}/rollback",
        json={"version_id": first.json()["id"]},
        headers=headers,
    )
    newer = await api.client.post(
        f"{CONTENT}/{hero}/rollback",
        json={"version_id": second.json()["id"]},
        headers=headers,
    )

    assert same.status_code == 409
    assert same.json()["error"]["code"] == "invalid_state"
    assert newer.status_code == 409
    assert newer.json()["error"]["code"] == "invalid_state"
    audit = await content_audit(db_session)
    assert audit[-1]["action"] == "content.rollback"
    assert "HEADLINE" not in audit[-1]["changes"]


async def test_unpublish_and_rollback_require_a_published_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")

    unpublish = await api.client.post(
        f"{CONTENT}/{hero}/unpublish", headers=headers
    )
    rollback = await api.client.post(
        f"{CONTENT}/{hero}/rollback",
        json={"version_id": "00000000-0000-0000-0000-000000000000"},
        headers=headers,
    )

    assert unpublish.status_code == 409
    assert unpublish.json()["error"]["code"] == "invalid_state"
    assert rollback.status_code == 409
    assert rollback.json()["error"]["code"] == "invalid_state"


async def test_fixed_sections_refuse_order_and_delete(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")

    order = await api.client.post(
        f"{CONTENT}/order",
        json={"items": [{"id": str(hero), "position": 1}]},
        headers=headers,
    )
    delete = await api.client.delete(f"{CONTENT}/{hero}", headers=headers)

    assert order.status_code == 409
    assert order.json()["error"]["code"] == "invalid_state"
    assert delete.status_code == 409
    assert delete.json()["error"]["code"] == "invalid_state"
    assert await content_audit(db_session) == []


async def test_create_is_refused_for_the_fixed_collection(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(
        CONTENT,
        json={
            "data": {
                "collection": "page-sections",
                "payload": {"section_key": "hero", "headline": "New"},
            }
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_configured_revalidation_hook_runs_after_publish_unpublish_and_rollback(
    api, db_session, keypair
) -> None:
    from app.features.content.dependencies import get_revalidator
    from app.main import app

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    first = await save_draft(api, hero, headers, headline="First")
    fake = FakeRevalidator()
    app.dependency_overrides[get_revalidator] = lambda: fake

    await publish(api, hero, headers)
    unpublished = await api.client.post(
        f"{CONTENT}/{hero}/unpublish", headers=headers
    )
    second = await save_draft(
        api,
        hero,
        headers,
        headline="Second",
        expected_version_id=unpublished.json()["draft"]["id"],
    )
    await publish(api, hero, headers)
    await api.client.post(
        f"{CONTENT}/{hero}/rollback",
        json={"version_id": first.json()["id"]},
        headers=headers,
    )

    assert fake.calls[0]["action"] == "publish"
    assert fake.calls[0]["collection"] == "page-sections"
    assert fake.calls[0]["entity_id"] == hero
    assert fake.calls[0]["version_id"] == UUID(first.json()["id"])
    assert fake.calls[1]["action"] == "unpublish"
    assert fake.calls[1]["version_id"] is None
    assert fake.calls[2]["action"] == "publish"
    assert fake.calls[2]["version_id"] == UUID(second.json()["id"])
    assert fake.calls[3]["action"] == "rollback"
    assert fake.calls[3]["version_id"] == UUID(first.json()["id"])


async def test_unconfigured_revalidation_is_a_logged_noop(
    api, db_session, keypair, caplog
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    await save_draft(api, hero, headers, headline="No hook")

    with caplog.at_level(
        logging.INFO, logger="app.features.content.revalidation"
    ):
        response = await publish(api, hero, headers)

    assert response.status_code == 200
    assert "revalidation skipped reason=not_configured" in caplog.text


async def test_preview_renders_an_unpublished_draft_with_noindex_and_no_store(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")
    await save_draft(api, hero, headers, headline="PREVIEW-HEADLINE")

    response = await api.client.get(f"{PREVIEW}/{hero}", headers=headers)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    assert response.json()["published"] is None
    assert response.json()["draft"]["data"]["payload"]["headline"] == (
        "PREVIEW-HEADLINE"
    )


async def test_preview_requires_the_second_factor(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor", aal="aal1")
    hero = await section_id(db_session, "hero")

    response = await api.client.get(f"{PREVIEW}/{hero}", headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"


async def test_preview_is_not_found_for_a_missing_section(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    response = await api.client.get(
        f"{PREVIEW}/00000000-0000-0000-0000-000000000000", headers=headers
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.headers["cache-control"] == "no-store"


async def test_version_reads_are_scoped_to_the_section(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    hero = await section_id(db_session, "hero")
    about = await section_id(db_session, "about")
    version = await save_draft(api, hero, headers, headline="Hero")

    cross = await api.client.get(
        f"{CONTENT}/{about}/versions/{version.json()['id']}", headers=headers
    )
    missing = await api.client.get(
        f"{CONTENT}/{hero}/versions/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )

    assert cross.status_code == 404
    assert cross.json()["error"]["code"] == "not_found"
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


async def test_list_filters_by_status_and_section_key(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    hero = await section_id(db_session, "hero")
    await save_draft(api, hero, headers, headline="Published hero")
    await publish(api, hero, headers)

    published = await api.client.get(
        f"{CONTENT}?status=published", headers=headers
    )
    unpublished = await api.client.get(
        f"{CONTENT}?status=unpublished", headers=headers
    )
    searched = await api.client.get(f"{CONTENT}?q=hero", headers=headers)

    assert [item["key"] for item in published.json()["items"]] == ["hero"]
    assert "hero" not in [
        item["key"] for item in unpublished.json()["items"]
    ]
    assert [item["key"] for item in searched.json()["items"]] == ["hero"]


async def test_list_cursor_pages_the_fixed_sections_in_order(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    first = await api.client.get(
        CONTENT, params={"limit": 3}, headers=headers
    )
    cursor = first.json()["next_cursor"]
    second = await api.client.get(
        CONTENT, params={"limit": 3, "cursor": cursor}, headers=headers
    )
    invalid = await api.client.get(
        CONTENT, params={"cursor": "not-a-cursor"}, headers=headers
    )

    assert first.status_code == 200
    assert [item["key"] for item in first.json()["items"]] == SECTION_KEYS[:3]
    assert cursor is not None
    assert [item["key"] for item in second.json()["items"]] == SECTION_KEYS[3:6]
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"
