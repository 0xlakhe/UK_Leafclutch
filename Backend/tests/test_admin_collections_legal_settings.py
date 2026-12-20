from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.admin_collections_helpers import (
    LEGAL,
    LEGAL_KEYS,
    PREVIEW,
    PUBLIC_LEGAL,
    PUBLIC_SITE,
    SETTINGS,
    approve,
    content_audit,
    create_item,
    legal_data,
    legal_id,
    order,
    publish,
    save_draft,
    settings_data,
    settings_id,
    staff_headers,
)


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
