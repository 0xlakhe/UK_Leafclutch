"""R1/R2: staff approval state and publish readiness on admin content reads."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app.db.ids import uuid7
from app.features.content.schemas import ContentItemSummary
from tests import admin_collections_helpers as collections
from tests import admin_project_helpers as projects


def assert_ready_fields(item: dict[str, Any]) -> None:
    assert item["can_publish"] == (item["publish_blocked_reason"] is None)


async def read_detail(
    api, collection: str, item_id: str, headers: dict[str, str]
) -> dict[str, Any]:
    response = await api.client.get(
        f"/api/v1/admin/content/{collection}/{item_id}", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


async def list_items(
    api, collection: str, headers: dict[str, str]
) -> list[dict[str, Any]]:
    response = await api.client.get(
        f"/api/v1/admin/content/{collection}", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


def product_data(*, name: str = "Placeholder product") -> dict[str, Any]:
    return {
        "collection": "products",
        "name": name,
        "summary": "Internal layout placeholder.",
        "description": None,
        "cover_media_id": None,
    }


async def create_product(
    api, headers: dict[str, str], *, slug: str, name: str = "Placeholder product"
) -> dict[str, Any]:
    response = await api.client.post(
        "/api/v1/admin/content/products",
        json={"slug": slug, "data": product_data(name=name)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def approve_product(
    api, headers: dict[str, str], product_id: str, version_id: str
):
    return await api.client.post(
        f"/api/v1/admin/products/{product_id}/approve",
        json={"version_id": version_id},
        headers=headers,
    )


async def product_version_row(db_session, version_id: str):
    return (
        await db_session.execute(
            text(
                "SELECT author_id, created_by_user_id, approved_by_user_id, "
                "approved_for_uk, approved_at FROM product_versions "
                "WHERE id = :id"
            ),
            {"id": UUID(version_id)},
        )
    ).one()


async def test_non_staff_collection_exposes_default_staff_and_readiness_fields(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await collections.staff_headers(
        db_session, private_key, name="FAQ Author"
    )

    created = await collections.create_faq(
        api, headers, question="What is the review turnaround?"
    )
    expected_author = {"id": str(admin_id), "name": "FAQ Author"}

    assert created["requires_staff_approval"] is False
    assert created["staff_approval"] is None
    assert created["draft_author"] == expected_author
    assert created["can_publish"] is True
    assert created["publish_blocked_reason"] is None
    assert created["approval"] is None
    assert_ready_fields(created)

    items = await list_items(api, "faqs", headers)
    assert len(items) == 1
    listed = items[0]
    assert listed["requires_staff_approval"] is False
    assert listed["staff_approval"] is None
    assert listed["draft_author"] == expected_author
    assert listed["can_publish"] is True
    assert listed["publish_blocked_reason"] is None
    assert_ready_fields(listed)
    for field in (
        "requires_staff_approval",
        "staff_approval",
        "draft_author",
        "can_publish",
        "publish_blocked_reason",
    ):
        assert listed[field] == created[field]


def test_content_summary_rejects_inconsistent_publish_readiness() -> None:
    values = {
        "id": UUID(int=1),
        "collection": "faqs",
        "draft_state": "draft",
        "updated_at": "2026-12-15T09:41:00Z",
    }

    assert ContentItemSummary(
        **values, can_publish=True, publish_blocked_reason=None
    ).can_publish is True
    assert ContentItemSummary(
        **values, can_publish=False, publish_blocked_reason="no_draft"
    ).publish_blocked_reason == "no_draft"
    assert ContentItemSummary(
        **values,
        can_publish=False,
        publish_blocked_reason="invalid_stored_version",
    ).publish_blocked_reason == "invalid_stored_version"
    with pytest.raises(ValidationError):
        ContentItemSummary(**values, can_publish=False, publish_blocked_reason=None)
    with pytest.raises(ValidationError):
        ContentItemSummary(**values, can_publish=True, publish_blocked_reason="no_draft")


async def test_legal_approval_tracks_current_draft_and_rearms_after_edit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, author_headers = await collections.staff_headers(
        db_session, private_key, name="Legal Author"
    )
    approver_id, approver_headers = await collections.staff_headers(
        db_session, private_key, name="Legal Approver"
    )
    privacy = await collections.legal_id(db_session, "privacy")
    author = {"id": str(author_id), "name": "Legal Author"}
    approver = {"id": str(approver_id), "name": "Legal Approver"}

    draft = await collections.save_draft(
        api,
        collections.LEGAL,
        privacy,
        author_headers,
        collections.legal_data(title="Approval state draft"),
    )
    assert draft.status_code == 200, draft.text
    draft_id = draft.json()["id"]

    unapproved = await read_detail(api, "legal-pages", str(privacy), author_headers)
    assert unapproved["requires_staff_approval"] is True
    assert unapproved["staff_approval"] is None
    assert unapproved["draft_author"] == author
    assert unapproved["can_publish"] is False
    assert unapproved["publish_blocked_reason"] == "staff_approval_required"
    assert unapproved["approval"] is None
    assert_ready_fields(unapproved)

    approved_response = await collections.approve(
        api, privacy, approver_headers, draft_id
    )
    assert approved_response.status_code == 200, approved_response.text
    approved = approved_response.json()
    assert approved["requires_staff_approval"] is True
    assert approved["staff_approval"] is not None
    assert approved["staff_approval"]["approved_by"] == approver
    assert approved["staff_approval"]["approved_at"]
    assert approved["draft_author"] == author
    assert approved["draft"]["created_by"]["id"] == str(approver_id)
    assert approved["can_publish"] is True
    assert approved["publish_blocked_reason"] is None
    assert_ready_fields(approved)

    stored = (
        await db_session.execute(
            text(
                "SELECT approver_id, approved_at FROM legal_page_versions "
                "WHERE id = :id"
            ),
            {"id": UUID(approved["draft_version_id"])},
        )
    ).one()
    assert stored.approver_id == approver_id
    assert stored.approved_at is not None

    approved_detail = await read_detail(
        api, "legal-pages", str(privacy), author_headers
    )
    assert approved_detail["staff_approval"] == approved["staff_approval"]
    assert approved_detail["draft_author"] == author
    assert approved_detail["can_publish"] is True
    assert approved_detail["publish_blocked_reason"] is None

    legal_items = await list_items(api, "legal-pages", author_headers)
    listed_privacy = next(
        item for item in legal_items if item["id"] == str(privacy)
    )
    for field in (
        "requires_staff_approval",
        "staff_approval",
        "draft_author",
        "can_publish",
        "publish_blocked_reason",
    ):
        assert listed_privacy[field] == approved_detail[field]
    assert all(item["requires_staff_approval"] is True for item in legal_items)
    for item in legal_items:
        assert_ready_fields(item)

    edited = await collections.save_draft(
        api,
        collections.LEGAL,
        privacy,
        author_headers,
        collections.legal_data(title="Edited after approval"),
        expected_version_id=approved["draft_version_id"],
    )
    assert edited.status_code == 200, edited.text
    rearmed = await read_detail(
        api, "legal-pages", str(privacy), author_headers
    )
    assert rearmed["draft_version_id"] == edited.json()["id"]
    assert rearmed["requires_staff_approval"] is True
    assert rearmed["staff_approval"] is None
    assert rearmed["draft_author"] == author
    assert rearmed["can_publish"] is False
    assert rearmed["publish_blocked_reason"] == "staff_approval_required"
    assert_ready_fields(rearmed)

    rearmed_list = next(
        item
        for item in await list_items(api, "legal-pages", author_headers)
        if item["id"] == str(privacy)
    )
    assert rearmed_list["staff_approval"] is None
    assert rearmed_list["can_publish"] is False
    assert rearmed_list["publish_blocked_reason"] == "staff_approval_required"

    blocked = await collections.publish(
        api, collections.LEGAL, privacy, approver_headers
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"


async def test_product_staff_approval_and_draft_author_clone_behavior(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, author_headers = await collections.staff_headers(
        db_session, private_key, name="Product Author"
    )
    approver_id, approver_headers = await collections.staff_headers(
        db_session, private_key, name="Product Approver"
    )
    saver_id, saver_headers = await collections.staff_headers(
        db_session, private_key, name="Product Saver"
    )
    author = {"id": str(author_id), "name": "Product Author"}
    approver = {"id": str(approver_id), "name": "Product Approver"}
    saver = {"id": str(saver_id), "name": "Product Saver"}

    product = await create_product(
        api, author_headers, slug="approval-state-product"
    )
    assert product["collection"] == "products"
    assert product["requires_staff_approval"] is True
    assert product["staff_approval"] is None
    assert product["draft_author"] == author
    assert product["can_publish"] is False
    assert product["publish_blocked_reason"] == "staff_approval_required"
    assert_ready_fields(product)
    initial_row = await product_version_row(db_session, product["draft"]["id"])
    assert initial_row.author_id == author_id
    assert initial_row.created_by_user_id == author_id
    assert initial_row.approved_by_user_id is None

    listed = next(
        item
        for item in await list_items(api, "products", author_headers)
        if item["id"] == product["id"]
    )
    for field in (
        "requires_staff_approval",
        "staff_approval",
        "draft_author",
        "can_publish",
        "publish_blocked_reason",
    ):
        assert listed[field] == product[field]

    approved_response = await approve_product(
        api, approver_headers, product["id"], product["draft"]["id"]
    )
    assert approved_response.status_code == 200, approved_response.text
    approved = approved_response.json()
    assert approved["requires_staff_approval"] is True
    assert approved["staff_approval"]["approved_by"] == approver
    assert approved["staff_approval"]["approved_at"]
    assert approved["draft_author"] == author
    assert approved["draft"]["created_by"] == approver
    assert approved["can_publish"] is True
    assert approved["publish_blocked_reason"] is None
    assert_ready_fields(approved)
    approved_row = await product_version_row(
        db_session, approved["draft_version_id"]
    )
    assert approved_row.author_id == author_id
    assert approved_row.created_by_user_id == approver_id
    assert approved_row.approved_by_user_id == approver_id
    assert approved_row.approved_for_uk is True

    approved_detail = await read_detail(
        api, "products", product["id"], author_headers
    )
    assert approved_detail["staff_approval"] == approved["staff_approval"]
    assert approved_detail["draft_author"] == author
    assert approved_detail["draft"]["created_by"] == approver
    assert approved_detail["can_publish"] is True
    approved_listed = next(
        item
        for item in await list_items(api, "products", author_headers)
        if item["id"] == product["id"]
    )
    assert approved_listed["staff_approval"] == approved["staff_approval"]
    assert approved_listed["draft_author"] == author
    assert approved_listed["can_publish"] is True
    assert approved_listed["publish_blocked_reason"] is None
    assert_ready_fields(approved_listed)

    published = await collections.publish(
        api,
        "/api/v1/admin/content/products",
        product["id"],
        approver_headers,
    )
    assert published.status_code == 200, published.text
    published_detail = await read_detail(
        api, "products", product["id"], author_headers
    )
    assert published_detail["requires_staff_approval"] is True
    assert published_detail["staff_approval"]["approved_by"] == approver
    assert published_detail["draft_author"] == author
    assert published_detail["can_publish"] is False
    assert published_detail["publish_blocked_reason"] == "already_published"
    assert_ready_fields(published_detail)

    edited = await collections.save_draft(
        api,
        "/api/v1/admin/content/products",
        product["id"],
        saver_headers,
        product_data(name="Edited after approval"),
        expected_version_id=approved["draft_version_id"],
    )
    assert edited.status_code == 200, edited.text
    edited_row = await product_version_row(db_session, edited.json()["id"])
    assert edited_row.author_id == saver_id
    assert edited_row.created_by_user_id == saver_id
    assert edited_row.approved_for_uk is False
    rearmed = await read_detail(api, "products", product["id"], author_headers)
    assert rearmed["requires_staff_approval"] is True
    assert rearmed["staff_approval"] is None
    assert rearmed["draft_author"] == saver
    assert rearmed["draft"]["created_by"] == saver
    assert rearmed["can_publish"] is False
    assert rearmed["publish_blocked_reason"] == "staff_approval_required"
    assert_ready_fields(rearmed)
    rearmed_list = next(
        item
        for item in await list_items(api, "products", author_headers)
        if item["id"] == product["id"]
    )
    assert rearmed_list["staff_approval"] is None
    assert rearmed_list["draft_author"] == saver
    assert rearmed_list["can_publish"] is False
    assert rearmed_list["publish_blocked_reason"] == "staff_approval_required"
    assert_ready_fields(rearmed_list)


async def test_product_approval_clone_preserves_author_across_repeated_approval(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, author_headers = await collections.staff_headers(
        db_session, private_key, name="Repeat Product Author"
    )
    approver_one_id, approver_one_headers = await collections.staff_headers(
        db_session, private_key, name="Repeat Product Approver One"
    )
    approver_two_id, approver_two_headers = await collections.staff_headers(
        db_session, private_key, name="Repeat Product Approver Two"
    )
    author = {"id": str(author_id), "name": "Repeat Product Author"}
    approver_one = {
        "id": str(approver_one_id),
        "name": "Repeat Product Approver One",
    }
    approver_two = {
        "id": str(approver_two_id),
        "name": "Repeat Product Approver Two",
    }

    product = await create_product(
        api, author_headers, slug="repeated-approval-product"
    )
    first = await approve_product(
        api, approver_one_headers, product["id"], product["draft"]["id"]
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["draft_author"] == author
    assert first_body["staff_approval"]["approved_by"] == approver_one
    first_row = await product_version_row(
        db_session, first_body["draft_version_id"]
    )
    assert first_row.author_id == author_id
    assert first_row.created_by_user_id == approver_one_id
    assert first_row.approved_by_user_id == approver_one_id

    second = await approve_product(
        api,
        approver_two_headers,
        product["id"],
        first_body["draft_version_id"],
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["draft"]["version_number"] == 3
    assert second_body["draft_author"] == author
    assert second_body["staff_approval"]["approved_by"] == approver_two
    assert second_body["draft"]["created_by"] == approver_two
    second_row = await product_version_row(
        db_session, second_body["draft_version_id"]
    )
    assert second_row.author_id == author_id
    assert second_row.created_by_user_id == approver_two_id
    assert second_row.approved_by_user_id == approver_two_id
    assert second_row.approved_for_uk is True

    detail = await read_detail(
        api, "products", product["id"], author_headers
    )
    assert detail["draft_author"] == author
    assert detail["staff_approval"]["approved_by"] == approver_two
    listed = next(
        item
        for item in await list_items(api, "products", author_headers)
        if item["id"] == product["id"]
    )
    assert listed["draft_author"] == author
    assert listed["staff_approval"]["approved_by"] == approver_two


async def test_product_unpublish_clone_author_follows_actor(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, author_headers = await collections.staff_headers(
        db_session, private_key, name="Unpublish Product Author"
    )
    _, approver_headers = await collections.staff_headers(
        db_session, private_key, name="Unpublish Product Approver"
    )
    unpublisher_id, unpublisher_headers = await collections.staff_headers(
        db_session, private_key, name="Unpublish Product Admin"
    )
    unpublisher = {
        "id": str(unpublisher_id),
        "name": "Unpublish Product Admin",
    }

    product = await create_product(
        api, author_headers, slug="unpublished-author-product"
    )
    approved = await approve_product(
        api, approver_headers, product["id"], product["draft"]["id"]
    )
    assert approved.status_code == 200, approved.text
    assert (
        await collections.publish(
            api,
            "/api/v1/admin/content/products",
            product["id"],
            approver_headers,
        )
    ).status_code == 200

    unpublished = await api.client.post(
        f"/api/v1/admin/content/products/{product['id']}/unpublish",
        headers=unpublisher_headers,
    )
    assert unpublished.status_code == 200, unpublished.text
    body = unpublished.json()
    assert body["draft"]["version_number"] == 3
    assert body["draft_author"] == unpublisher
    assert body["draft"]["created_by"] == unpublisher
    assert body["staff_approval"] is None
    assert body["can_publish"] is False
    assert body["publish_blocked_reason"] == "staff_approval_required"
    row = await product_version_row(db_session, body["draft_version_id"])
    assert row.author_id == unpublisher_id
    assert row.created_by_user_id == unpublisher_id
    assert row.approved_for_uk is False
    assert row.approved_by_user_id is None
    assert row.approved_at is None

    detail = await read_detail(
        api, "products", product["id"], unpublisher_headers
    )
    assert detail["draft_author"] == unpublisher
    assert detail["staff_approval"] is None
    listed = next(
        item
        for item in await list_items(api, "products", unpublisher_headers)
        if item["id"] == product["id"]
    )
    assert listed["draft_author"] == unpublisher
    assert listed["staff_approval"] is None
    # The unpublish clone follows the actor and still needs fresh approval.
    blocked = await collections.publish(
        api,
        "/api/v1/admin/content/products",
        product["id"],
        unpublisher_headers,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"


async def test_legacy_approved_product_without_author_reports_null_not_approver(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, author_headers = await collections.staff_headers(
        db_session, private_key, name="Legacy Product Viewer"
    )
    approver_id, _ = await collections.staff_headers(
        db_session, private_key, name="Legacy Product Approver"
    )
    approver = {"id": str(approver_id), "name": "Legacy Product Approver"}
    product_id = uuid7()
    version_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO products (id, slug, created_by_user_id) "
            "VALUES (:id, :slug, :approver)"
        ),
        {
            "id": product_id,
            "slug": f"legacy-product-{product_id.hex}",
            "approver": approver_id,
        },
    )
    await db_session.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, name, summary, "
            "approved_for_uk, approved_by_user_id, approved_at, "
            "created_by_user_id, author_id) "
            "VALUES (:id, :product, 1, 'Legacy product', 'Legacy summary', "
            "true, :approver, now(), :approver, NULL)"
        ),
        {"id": version_id, "product": product_id, "approver": approver_id},
    )
    await db_session.execute(
        text("UPDATE products SET draft_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": product_id},
    )
    db_session.expire_all()

    detail = await read_detail(api, "products", str(product_id), author_headers)
    assert detail["draft_author"] is None
    assert detail["staff_approval"]["approved_by"] == approver
    assert detail["staff_approval"]["approved_at"]
    assert detail["draft"]["created_by"] == approver
    assert detail["can_publish"] is True
    assert detail["publish_blocked_reason"] is None
    assert_ready_fields(detail)

    listed = next(
        item
        for item in await list_items(api, "products", author_headers)
        if item["id"] == str(product_id)
    )
    assert listed["draft_author"] is None
    assert listed["staff_approval"]["approved_by"] == approver
    assert listed["can_publish"] is True
    assert_ready_fields(listed)


async def test_client_approval_publish_readiness_required_expired_active_and_future(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await collections.staff_headers(
        db_session, private_key, name="Client Approval Editor"
    )
    actor = {"id": str(actor_id), "name": "Client Approval Editor"}
    today = projects.london_date()
    evidence_id = await projects.private_evidence(api, headers)

    project = await projects.create_project(
        api, headers, slug="client-approval-required", title="Needs approval"
    )
    unapproved = await read_detail(api, "projects", project["id"], headers)
    assert unapproved["requires_staff_approval"] is False
    assert unapproved["staff_approval"] is None
    assert unapproved["draft_author"] == actor
    assert unapproved["approval"] is None
    assert unapproved["can_publish"] is False
    assert unapproved["publish_blocked_reason"] == "client_approval_required"
    assert_ready_fields(unapproved)
    blocked = await projects.publish(
        api, headers, projects.PROJECTS, project["id"]
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    expired_item = await projects.create_proof_item(
        api, headers, kind="figure", label="Expired approval"
    )
    expired_approval = await projects.record_approval(
        api,
        headers,
        proof_item_version_id=expired_item["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=3),
        expires_on=today - timedelta(days=1),
    )
    assert expired_approval.status_code == 201, expired_approval.text
    expired = await read_detail(
        api, "proof-items", expired_item["id"], headers
    )
    assert expired["approval"]["active"] is False
    assert expired["can_publish"] is False
    assert expired["publish_blocked_reason"] == "client_approval_expired"
    assert_ready_fields(expired)
    expired_publish = await projects.publish(
        api, headers, projects.PROOF_ITEMS, expired_item["id"]
    )
    assert expired_publish.status_code == 409
    assert expired_publish.json()["error"]["code"] == "approval_expired"

    active_item = await projects.create_proof_item(
        api, headers, kind="figure", label="Active through today"
    )
    active_approval = await projects.record_approval(
        api,
        headers,
        proof_item_version_id=active_item["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=1),
        expires_on=today,
    )
    assert active_approval.status_code == 201, active_approval.text
    active = await read_detail(api, "proof-items", active_item["id"], headers)
    assert active["approval"]["active"] is True
    assert active["can_publish"] is True
    assert active["publish_blocked_reason"] is None
    assert_ready_fields(active)
    active_list = next(
        item
        for item in await list_items(api, "proof-items", headers)
        if item["id"] == active_item["id"]
    )
    for field in (
        "approval",
        "requires_staff_approval",
        "staff_approval",
        "draft_author",
        "can_publish",
        "publish_blocked_reason",
    ):
        assert active_list[field] == active[field]
    assert (
        await projects.publish(
            api, headers, projects.PROOF_ITEMS, active_item["id"]
        )
    ).status_code == 200

    future_item = await projects.create_proof_item(
        api, headers, kind="figure", label="Future approval"
    )
    future_approval = await projects.record_approval(
        api,
        headers,
        proof_item_version_id=future_item["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=today + timedelta(days=1),
    )
    assert future_approval.status_code == 201, future_approval.text
    future = await read_detail(
        api, "proof-items", future_item["id"], headers
    )
    assert future["approval"]["active"] is False
    assert future["can_publish"] is False
    assert future["publish_blocked_reason"] == "client_approval_required"
    assert_ready_fields(future)
    future_publish = await projects.publish(
        api, headers, projects.PROOF_ITEMS, future_item["id"]
    )
    assert future_publish.status_code == 409
    assert future_publish.json()["error"]["code"] == "approval_required"

    revoked_item = await projects.create_proof_item(
        api, headers, kind="figure", label="Revoked approval"
    )
    to_revoke = await projects.record_approval(
        api,
        headers,
        proof_item_version_id=revoked_item["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=today,
        expires_on=today + timedelta(days=30),
    )
    assert to_revoke.status_code == 201, to_revoke.text
    revoked = await api.client.post(
        f"/api/v1/admin/approvals/{to_revoke.json()['id']}/revoke",
        headers=headers,
    )
    assert revoked.status_code == 200
    after_revoke = await read_detail(
        api, "proof-items", revoked_item["id"], headers
    )
    assert after_revoke["approval"]["active"] is False
    assert after_revoke["can_publish"] is False
    assert after_revoke["publish_blocked_reason"] == "client_approval_required"
    assert_ready_fields(after_revoke)
    revoked_publish = await projects.publish(
        api, headers, projects.PROOF_ITEMS, revoked_item["id"]
    )
    assert revoked_publish.status_code == 409
    assert revoked_publish.json()["error"]["code"] == "approval_required"


async def test_structural_and_category_publish_blockers(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await collections.staff_headers(
        db_session, private_key, name="Publish Readiness Editor"
    )
    actor = {"id": str(actor_id), "name": "Publish Readiness Editor"}

    hero_id = await db_session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'hero'")
    )
    assert hero_id is not None
    no_draft = await read_detail(
        api, "page-sections", str(hero_id), headers
    )
    assert no_draft["requires_staff_approval"] is False
    assert no_draft["staff_approval"] is None
    assert no_draft["draft_author"] is None
    assert no_draft["can_publish"] is False
    assert no_draft["publish_blocked_reason"] == "no_draft"
    assert_ready_fields(no_draft)
    no_draft_publish = await collections.publish(
        api, "/api/v1/admin/content/page-sections", hero_id, headers
    )
    assert no_draft_publish.status_code == 409
    assert no_draft_publish.json()["error"]["code"] == "invalid_state"
    sections = await list_items(api, "page-sections", headers)
    assert all(item["publish_blocked_reason"] == "no_draft" for item in sections)
    for item in sections:
        assert_ready_fields(item)

    faq = await collections.create_faq(
        api, headers, question="Can this publish once?"
    )
    assert faq["can_publish"] is True
    published = await collections.publish(
        api, collections.FAQS, faq["id"], headers
    )
    assert published.status_code == 200, published.text
    published_detail = await read_detail(
        api, "faqs", faq["id"], headers
    )
    assert published_detail["draft_author"] == actor
    assert published_detail["can_publish"] is False
    assert published_detail["publish_blocked_reason"] == "already_published"
    assert_ready_fields(published_detail)
    listed_faq = next(
        item
        for item in await list_items(api, "faqs", headers)
        if item["id"] == faq["id"]
    )
    for field in (
        "requires_staff_approval",
        "staff_approval",
        "draft_author",
        "can_publish",
        "publish_blocked_reason",
    ):
        assert listed_faq[field] == published_detail[field]
    republish = await collections.publish(
        api, collections.FAQS, faq["id"], headers
    )
    assert republish.status_code == 409
    assert republish.json()["error"]["code"] == "invalid_state"

    category = await projects.create_category(
        api, headers, slug="unpublished-service-category"
    )
    service = await collections.create_service(
        api,
        headers,
        slug="blocked-service",
        category_id=category["id"],
        title="Blocked service",
    )
    assert service["requires_staff_approval"] is False
    assert service["staff_approval"] is None
    assert service["draft_author"] == actor
    assert service["can_publish"] is False
    assert service["publish_blocked_reason"] == "category_not_published"
    assert_ready_fields(service)
    service_blocked = await collections.publish(
        api, collections.SERVICES, service["id"], headers
    )
    assert service_blocked.status_code == 409
    assert service_blocked.json()["error"]["code"] == "invalid_state"
    listed_service = next(
        item
        for item in await list_items(api, "services", headers)
        if item["id"] == service["id"]
    )
    assert listed_service["can_publish"] is False
    assert listed_service["publish_blocked_reason"] == "category_not_published"
    assert_ready_fields(listed_service)

    published_category = await collections.publish(
        api, collections.CATEGORIES, category["id"], headers
    )
    assert published_category.status_code == 200, published_category.text
    service_ready = await read_detail(
        api, "services", service["id"], headers
    )
    assert service_ready["can_publish"] is True
    assert service_ready["publish_blocked_reason"] is None
    assert_ready_fields(service_ready)
    assert (
        await collections.publish(
            api, collections.SERVICES, service["id"], headers
        )
    ).status_code == 200
    service_published = await read_detail(
        api, "services", service["id"], headers
    )
    assert service_published["publish_blocked_reason"] == "already_published"
    assert_ready_fields(service_published)

    project_category = await projects.create_category(
        api, headers, slug="unpublished-project-category"
    )
    evidence_id = await projects.private_evidence(api, headers)
    project = await projects.create_project(
        api,
        headers,
        slug="categorised-project",
        title="Categorised project",
        category_id=project_category["id"],
    )
    today = projects.london_date()
    approval = await projects.record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=today,
        expires_on=today + timedelta(days=30),
    )
    assert approval.status_code == 201, approval.text
    project_blocked = await read_detail(
        api, "projects", project["id"], headers
    )
    assert project_blocked["can_publish"] is False
    assert project_blocked["publish_blocked_reason"] == "category_not_published"
    assert_ready_fields(project_blocked)
    project_publish = await projects.publish(
        api, headers, projects.PROJECTS, project["id"]
    )
    assert project_publish.status_code == 409
    assert project_publish.json()["error"]["code"] == "invalid_state"
    listed_project = next(
        item
        for item in await list_items(api, "projects", headers)
        if item["id"] == project["id"]
    )
    assert listed_project["publish_blocked_reason"] == "category_not_published"
    assert_ready_fields(listed_project)

    published_project_category = await collections.publish(
        api, collections.CATEGORIES, project_category["id"], headers
    )
    assert published_project_category.status_code == 200
    project_ready = await read_detail(
        api, "projects", project["id"], headers
    )
    assert project_ready["can_publish"] is True
    assert project_ready["publish_blocked_reason"] is None
    assert_ready_fields(project_ready)
    assert (
        await projects.publish(
            api, headers, projects.PROJECTS, project["id"]
        )
    ).status_code == 200

    uncategorised = await projects.create_project(
        api,
        headers,
        slug="uncategorised-project",
        title="Uncategorised project",
    )
    uncategorised_approval = await projects.record_approval(
        api,
        headers,
        project_version_id=uncategorised["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=today,
    )
    assert uncategorised_approval.status_code == 201
    uncategorised_detail = await read_detail(
        api, "projects", uncategorised["id"], headers
    )
    assert uncategorised_detail["can_publish"] is True
    assert uncategorised_detail["publish_blocked_reason"] is None
    assert_ready_fields(uncategorised_detail)
    assert (
        await projects.publish(
            api, headers, projects.PROJECTS, uncategorised["id"]
        )
    ).status_code == 200


async def test_corrupt_stored_draft_is_reported_and_refused_on_publish(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await collections.staff_headers(
        db_session, private_key, name="Corrupt Draft Editor"
    )
    faq = await collections.create_faq(
        api, headers, question="Is this draft valid?"
    )
    corrupt_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO faq_versions "
            "(id, faq_id, version_number, question, answer) "
            "VALUES (:id, :faq, 2, :question, :answer)"
        ),
        {
            "id": corrupt_id,
            "faq": UUID(faq["id"]),
            "question": "Still a question",
            "answer": "   ",
        },
    )
    await db_session.execute(
        text("UPDATE faqs SET draft_version_id = :version WHERE id = :id"),
        {"version": corrupt_id, "id": UUID(faq["id"])},
    )
    db_session.expire_all()

    listed = next(
        item
        for item in await list_items(api, "faqs", headers)
        if item["id"] == faq["id"]
    )
    assert listed["draft_version_id"] == str(corrupt_id)
    assert listed["can_publish"] is False
    assert listed["publish_blocked_reason"] == "invalid_stored_version"
    assert_ready_fields(listed)

    detail = await api.client.get(
        f"/api/v1/admin/content/faqs/{faq['id']}", headers=headers
    )
    assert detail.status_code == 409
    assert detail.json()["error"]["code"] == "invalid_state"

    blocked = await collections.publish(api, collections.FAQS, faq["id"], headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"
    published_version_id = await db_session.scalar(
        text("SELECT published_version_id FROM faqs WHERE id = :id"),
        {"id": UUID(faq["id"])},
    )
    assert published_version_id is None


async def test_corrupt_stored_legal_draft_precedes_staff_approval_blocker(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, headers = await collections.staff_headers(
        db_session, private_key, name="Corrupt Legal Author"
    )
    privacy = await collections.legal_id(db_session, "privacy")
    next_number = (
        await db_session.scalar(
            text(
                "SELECT COALESCE(MAX(version_number), 0) + 1 "
                "FROM legal_page_versions WHERE legal_page_id = :page"
            ),
            {"page": privacy},
        )
        or 1
    )
    corrupt_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO legal_page_versions "
            "(id, legal_page_id, version_number, title, body, "
            "effective_on, author_id) "
            "VALUES (:id, :page, :number, :title, :body, CURRENT_DATE, :author)"
        ),
        {
            "id": corrupt_id,
            "page": privacy,
            "number": next_number,
            "title": "   ",
            "body": "A body that is otherwise valid.",
            "author": author_id,
        },
    )
    await db_session.execute(
        text("UPDATE legal_pages SET draft_version_id = :version WHERE id = :id"),
        {"version": corrupt_id, "id": privacy},
    )
    db_session.expire_all()

    listed = next(
        item
        for item in await list_items(api, "legal-pages", headers)
        if item["id"] == str(privacy)
    )
    assert listed["requires_staff_approval"] is True
    assert listed["staff_approval"] is None
    assert listed["draft_author"] == {
        "id": str(author_id),
        "name": "Corrupt Legal Author",
    }
    assert listed["can_publish"] is False
    assert listed["publish_blocked_reason"] == "invalid_stored_version"
    assert_ready_fields(listed)

    blocked = await collections.publish(api, collections.LEGAL, privacy, headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"


async def test_corrupt_stored_service_draft_precedes_category_blocker(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await collections.staff_headers(
        db_session, private_key, name="Corrupt Service Editor"
    )
    category = await projects.create_category(
        api, headers, slug="unpublished-corrupt-service-category"
    )
    service = await collections.create_service(
        api,
        headers,
        slug="corrupt-service",
        category_id=category["id"],
        title="Corrupt service",
    )
    corrupt_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO service_versions "
            "(id, service_id, service_category_id, version_number, "
            "title, short_description) "
            "VALUES (:id, :service, :category, 2, :title, :short)"
        ),
        {
            "id": corrupt_id,
            "service": UUID(service["id"]),
            "category": UUID(category["id"]),
            "title": "   ",
            "short": "A short description.",
        },
    )
    await db_session.execute(
        text("UPDATE services SET draft_version_id = :version WHERE id = :id"),
        {"version": corrupt_id, "id": UUID(service["id"])},
    )
    db_session.expire_all()

    listed = next(
        item
        for item in await list_items(api, "services", headers)
        if item["id"] == service["id"]
    )
    assert listed["can_publish"] is False
    assert listed["publish_blocked_reason"] == "invalid_stored_version"
    assert_ready_fields(listed)

    blocked = await collections.publish(
        api, collections.SERVICES, service["id"], headers
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"


async def test_corrupt_stored_project_draft_precedes_client_approval_and_batches_queries(
    api, db_session, keypair
) -> None:
    from sqlalchemy import event

    private_key, _ = keypair
    _, headers = await collections.staff_headers(
        db_session, private_key, name="Corrupt Project Editor"
    )

    async def list_and_capture() -> tuple[int, list[str], list[dict[str, Any]]]:
        statements: list[str] = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            statements.append(" ".join(statement.split()).lower())

        connection = db_session.bind.sync_connection
        event.listen(connection, "before_cursor_execute", capture)
        try:
            response = await api.client.get(
                "/api/v1/admin/content/projects", headers=headers
            )
        finally:
            event.remove(connection, "before_cursor_execute", capture)
        assert response.status_code == 200, response.text
        return len(statements), statements, response.json()["items"]

    first = await projects.create_project(
        api, headers, slug="batch-project-1", title="Batch project one"
    )
    first_count, first_statements, first_items = await list_and_capture()
    assert sum("from project_media" in stmt for stmt in first_statements) == 1
    assert first_items[0]["publish_blocked_reason"] == "client_approval_required"

    others = []
    for index in range(2, 5):
        others.append(
            await projects.create_project(
                api,
                headers,
                slug=f"batch-project-{index}",
                title=f"Batch project {index}",
            )
        )
    victim = others[-1]
    corrupt_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO project_versions "
            "(id, project_id, version_number, title, client_need, work_done) "
            "VALUES (:id, :project, 2, :title, 'Need', 'Work')"
        ),
        {
            "id": corrupt_id,
            "project": UUID(victim["id"]),
            "title": "   ",
        },
    )
    await db_session.execute(
        text("UPDATE projects SET draft_version_id = :version WHERE id = :id"),
        {"version": corrupt_id, "id": UUID(victim["id"])},
    )
    db_session.expire_all()

    second_count, second_statements, second_items = await list_and_capture()
    assert second_count == first_count
    assert sum("from project_media" in stmt for stmt in second_statements) == 1
    by_id = {item["id"]: item for item in second_items}
    for project in [first, *others[:-1]]:
        assert by_id[project["id"]]["can_publish"] is False
        assert (
            by_id[project["id"]]["publish_blocked_reason"]
            == "client_approval_required"
        )
    corrupt_item = by_id[victim["id"]]
    assert corrupt_item["can_publish"] is False
    assert corrupt_item["publish_blocked_reason"] == "invalid_stored_version"
    assert_ready_fields(corrupt_item)

    blocked = await projects.publish(
        api, headers, projects.PROJECTS, victim["id"]
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"


async def test_payload_identity_mismatch_is_reported_as_invalid_stored_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await collections.staff_headers(
        db_session, private_key, name="Mismatched Section Editor"
    )
    hero_id = await db_session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'hero'")
    )
    assert hero_id is not None
    version_id = uuid7()
    await db_session.execute(text("SET LOCAL session_replication_role = replica"))
    try:
        await db_session.execute(
            text(
                "INSERT INTO page_section_versions "
                "(id, page_section_id, version_number, payload) "
                "VALUES (:id, :section, 1, CAST(:payload AS jsonb))"
            ),
            {
                "id": version_id,
                "section": hero_id,
                "payload": json.dumps(
                    {
                        "section_key": "about",
                        "body": "Valid About payload stored under Hero.",
                    }
                ),
            },
        )
        await db_session.execute(
            text(
                "UPDATE page_sections SET draft_version_id = :version "
                "WHERE id = :id"
            ),
            {"version": version_id, "id": hero_id},
        )
    finally:
        await db_session.execute(
            text("SET LOCAL session_replication_role = origin")
        )
    db_session.expire_all()

    listed = next(
        item
        for item in await list_items(api, "page-sections", headers)
        if item["id"] == str(hero_id)
    )
    assert listed["draft_version_id"] == str(version_id)
    assert listed["can_publish"] is False
    assert listed["publish_blocked_reason"] == "invalid_stored_version"
    assert_ready_fields(listed)

    blocked = await collections.publish(
        api, "/api/v1/admin/content/page-sections", hero_id, headers
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"
    assert blocked.json()["error"]["message"] == (
        "The stored section payload does not match its section."
    )


async def test_legal_list_batches_drafts_and_users_with_bounded_queries(
    api, db_session, keypair
) -> None:
    from sqlalchemy import event

    private_key, _ = keypair
    author_id, author_headers = await collections.staff_headers(
        db_session, private_key, name="Batch Author"
    )
    approver_id, approver_headers = await collections.staff_headers(
        db_session, private_key, name="Batch Approver"
    )

    async def draft_and_approve(
        key: str, *, author: dict[str, str], approver: dict[str, str]
    ) -> None:
        page = await collections.legal_id(db_session, key)
        draft = await collections.save_draft(
            api,
            collections.LEGAL,
            page,
            author,
            collections.legal_data(title=f"Batch {key}"),
        )
        assert draft.status_code == 200, draft.text
        approved = await collections.approve(
            api, page, approver, draft.json()["id"]
        )
        assert approved.status_code == 200, approved.text

    async def draft_statement_count() -> tuple[int, list[str]]:
        statements: list[str] = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            statements.append(" ".join(statement.split()).lower())

        connection = db_session.bind.sync_connection
        event.listen(connection, "before_cursor_execute", capture)
        try:
            response = await api.client.get(
                collections.LEGAL, headers=author_headers
            )
        finally:
            event.remove(connection, "before_cursor_execute", capture)
        assert response.status_code == 200, response.text
        return len(statements), statements

    await draft_and_approve(
        "privacy", author=author_headers, approver=approver_headers
    )
    first_count, first_statements = await draft_statement_count()

    await draft_and_approve(
        "cookies", author=approver_headers, approver=author_headers
    )
    await draft_and_approve(
        "terms", author=author_headers, approver=approver_headers
    )
    await draft_and_approve(
        "accessibility", author=approver_headers, approver=author_headers
    )
    second_count, second_statements = await draft_statement_count()

    assert second_count == first_count
    assert any("from legal_page_versions" in stmt for stmt in second_statements)
    items = await list_items(api, "legal-pages", author_headers)
    by_key = {item["key"]: item for item in items}
    for key in ("privacy", "cookies", "terms", "accessibility"):
        item = by_key[key]
        assert item["requires_staff_approval"] is True
        assert item["staff_approval"] is not None
        assert item["can_publish"] is True
        assert item["publish_blocked_reason"] is None
        assert_ready_fields(item)
    assert by_key["privacy"]["staff_approval"]["approved_by"]["id"] == str(
        approver_id
    )
    assert by_key["privacy"]["draft_author"]["id"] == str(author_id)
    assert by_key["cookies"]["staff_approval"]["approved_by"]["id"] == str(
        author_id
    )
    assert by_key["cookies"]["draft_author"]["id"] == str(approver_id)


async def test_approval_and_publish_role_safeguards_remain(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    author_id, author_headers = await collections.staff_headers(
        db_session, private_key, name="RBAC Legal Author"
    )
    _, approver_headers = await collections.staff_headers(
        db_session, private_key, name="RBAC Legal Approver"
    )
    _, editor_headers = await collections.staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await collections.staff_headers(
        db_session, private_key, aal="aal1"
    )
    privacy = await collections.legal_id(db_session, "privacy")
    draft = await collections.save_draft(
        api,
        collections.LEGAL,
        privacy,
        author_headers,
        collections.legal_data(title="RBAC legal draft"),
    )
    assert draft.status_code == 200, draft.text
    draft_id = draft.json()["id"]

    for headers, status, code in (
        (editor_headers, 403, "forbidden"),
        (aal1_headers, 403, "mfa_required"),
        (author_headers, 409, "invalid_state"),
    ):
        denied = await collections.approve(
            api, privacy, headers, draft_id
        )
        assert denied.status_code == status
        assert denied.json()["error"]["code"] == code

    editor_publish = await collections.publish(
        api, collections.LEGAL, privacy, editor_headers
    )
    assert editor_publish.status_code == 403
    assert editor_publish.json()["error"]["code"] == "forbidden"
    aal1_publish = await collections.publish(
        api, collections.LEGAL, privacy, aal1_headers
    )
    assert aal1_publish.status_code == 403
    assert aal1_publish.json()["error"]["code"] == "mfa_required"

    legal_detail = await read_detail(
        api, "legal-pages", str(privacy), author_headers
    )
    assert legal_detail["draft_version_id"] == draft_id
    assert legal_detail["staff_approval"] is None
    assert legal_detail["can_publish"] is False
    assert legal_detail["publish_blocked_reason"] == "staff_approval_required"

    product = await create_product(
        api, author_headers, slug="rbac-product"
    )
    for headers, status, code in (
        (editor_headers, 403, "forbidden"),
        (aal1_headers, 403, "mfa_required"),
    ):
        denied = await approve_product(
            api, headers, product["id"], product["draft"]["id"]
        )
        assert denied.status_code == status
        assert denied.json()["error"]["code"] == code
    product_publish = await collections.publish(
        api,
        "/api/v1/admin/content/products",
        product["id"],
        editor_headers,
    )
    assert product_publish.status_code == 403
    assert product_publish.json()["error"]["code"] == "forbidden"
    product_detail = await read_detail(
        api, "products", product["id"], author_headers
    )
    assert product_detail["draft_version_id"] == product["draft"]["id"]
    assert product_detail["staff_approval"] is None
    assert product_detail["can_publish"] is False
    assert product_detail["publish_blocked_reason"] == "staff_approval_required"

    legal_approved = await collections.approve(
        api, privacy, approver_headers, draft_id
    )
    assert legal_approved.status_code == 200
    assert (
        await collections.publish(
            api, collections.LEGAL, privacy, approver_headers
        )
    ).status_code == 200
