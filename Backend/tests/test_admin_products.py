"""P5.5 products: placeholder-only collection with the UK approval gate.

Products are versioned like the other editorial collections, but a version can
only be published after the explicit ``/approve`` action records
``approved_for_uk``, ``approved_by_user_id`` and ``approved_at`` on an immutable
clone. No public product route or payload exists, so an unapproved placeholder
cannot reach the site.

The suite runs against the local Docker PostgreSQL through the shared
transactional fixtures. Tokens are minted locally and the Next.js revalidation
hook stays unconfigured. Audit assertions check that product copy and the
approver's name never reach an audit row.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.auth_helpers import create_profile, mint_token

PRODUCTS = "/api/v1/admin/content/products"
APPROVE = "/api/v1/admin/products"
PUBLIC_LANDING = "/api/v1/public/landing"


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


def product_data(
    *,
    name: str = "Placeholder product",
    summary: str = "Internal layout placeholder.",
    description: str | None = "Not approved for publication.",
    cover_media_id: str | None = None,
) -> dict[str, Any]:
    return {
        "collection": "products",
        "name": name,
        "summary": summary,
        "description": description,
        "cover_media_id": cover_media_id,
    }


async def create_product(
    api,
    headers: dict[str, str],
    *,
    slug: str = "placeholder-product",
    **overrides: Any,
) -> dict[str, Any]:
    response = await api.client.post(
        PRODUCTS,
        json={"slug": slug, "data": product_data(**overrides)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def approve(
    api,
    headers: dict[str, str],
    product_id: str,
    version_id: str,
):
    return await api.client.post(
        f"{APPROVE}/{product_id}/approve",
        json={"version_id": version_id},
        headers=headers,
    )


async def publish(api, headers: dict[str, str], product_id: str, *, version_id: str | None = None):
    if version_id is None:
        return await api.client.post(
            f"{PRODUCTS}/{product_id}/publish", headers=headers
        )
    return await api.client.post(
        f"{PRODUCTS}/{product_id}/publish",
        json={"version_id": version_id},
        headers=headers,
    )


async def read_detail(api, headers: dict[str, str], product_id: str) -> dict[str, Any]:
    response = await api.client.get(f"{PRODUCTS}/{product_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_product_starts_as_an_unapproved_unpublished_draft(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(db_session, private_key)

    product = await create_product(
        api,
        headers,
        name="PLACEHOLDER-NAME",
        summary="PLACEHOLDER-SUMMARY",
    )

    assert product["collection"] == "products"
    assert product["slug"] == "placeholder-product"
    assert product["draft_state"] == "draft"
    assert product["published_version_id"] is None
    assert product["draft"]["version_number"] == 1
    assert product["draft"]["data"]["collection"] == "products"
    assert product["draft"]["data"]["name"] == "PLACEHOLDER-NAME"
    assert "approved_for_uk" not in product["draft"]["data"]

    row = (
        await db_session.execute(
            text(
                "SELECT p.published_version_id, p.deleted_at, v.approved_for_uk, "
                "v.approved_by_user_id, v.approved_at "
                "FROM products p JOIN product_versions v ON v.id = :version "
                "WHERE p.id = :id"
            ),
            {
                "version": UUID(product["draft"]["id"]),
                "id": UUID(product["id"]),
            },
        )
    ).one()
    assert row.published_version_id is None
    assert row.deleted_at is None
    assert row.approved_for_uk is False
    assert row.approved_by_user_id is None
    assert row.approved_at is None
    assert actor_id is not None

    assert (
        await api.client.get("/api/v1/public/products")
    ).status_code == 404
    assert (
        await api.client.get(f"/api/v1/public/products/{product['id']}")
    ).status_code == 404
    landing = await api.client.get(PUBLIC_LANDING)
    assert landing.status_code == 200
    assert "products" not in landing.text
    assert "PLACEHOLDER-NAME" not in landing.text


async def test_publish_without_uk_approval_returns_approval_required(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    product = await create_product(api, headers)

    blocked = await publish(api, headers, product["id"])

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"
    detail = await read_detail(api, headers, product["id"])
    assert detail["published_version_id"] is None

    with pytest.raises(DBAPIError, match="UK approval"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE products SET published_version_id = :version "
                    "WHERE id = :id"
                ),
                {
                    "version": UUID(product["draft"]["id"]),
                    "id": UUID(product["id"]),
                },
            )


async def test_admin_approves_the_current_draft_then_publishes(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    approver_id, headers = await staff_headers(
        db_session, private_key, name="APPROVER-FULL-NAME"
    )
    product = await create_product(api, headers)

    approved = await approve(
        api, headers, product["id"], product["draft"]["id"]
    )

    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["published_version_id"] is None
    assert body["draft"]["version_number"] == 2
    assert body["draft"]["data"]["name"] == "Placeholder product"

    version_row = (
        await db_session.execute(
            text(
                "SELECT approved_for_uk, approved_by_user_id, approved_at "
                "FROM product_versions WHERE id = :id"
            ),
            {"id": UUID(body["draft"]["id"])},
        )
    ).one()
    assert version_row.approved_for_uk is True
    assert version_row.approved_by_user_id == approver_id
    assert version_row.approved_at is not None

    published = await publish(api, headers, product["id"])
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == body["draft"]["id"]

    row = (
        await db_session.execute(
            text(
                "SELECT published_version_id FROM products WHERE id = :id"
            ),
            {"id": UUID(product["id"])},
        )
    ).one()
    assert row.published_version_id == UUID(body["draft"]["id"])


async def test_uk_approval_is_bound_to_the_approved_version(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    product = await create_product(api, headers)
    approved = await approve(
        api, headers, product["id"], product["draft"]["id"]
    )
    assert approved.status_code == 200
    approved_version_id = approved.json()["draft"]["id"]
    assert (await publish(api, headers, product["id"])).status_code == 200

    draft = await api.client.put(
        f"{PRODUCTS}/{product['id']}/draft",
        json={
            "data": product_data(name="A later draft"),
            "expected_version_id": approved_version_id,
        },
        headers=headers,
    )
    assert draft.status_code == 200, draft.text
    later_version_id = draft.json()["id"]

    stale_approval = await approve(
        api, headers, product["id"], approved_version_id
    )
    assert stale_approval.status_code == 409
    assert stale_approval.json()["error"]["code"] == "invalid_state"

    blocked = await publish(api, headers, product["id"])
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    detail = await read_detail(api, headers, product["id"])
    assert detail["published_version_id"] == approved_version_id
    assert detail["draft"]["id"] == later_version_id

    unknown = await approve(
        api,
        headers,
        product["id"],
        "00000000-0000-0000-0000-000000000000",
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"


async def test_product_approval_and_publish_rbac(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )

    created = await api.client.post(
        PRODUCTS,
        json={"slug": "editor-product", "data": product_data()},
        headers=editor_headers,
    )
    assert created.status_code == 201, created.text
    product = created.json()

    editor_approve = await approve(
        api, editor_headers, product["id"], product["draft"]["id"]
    )
    assert editor_approve.status_code == 403
    assert editor_approve.json()["error"]["code"] == "forbidden"

    aal1_approve = await approve(
        api, aal1_headers, product["id"], product["draft"]["id"]
    )
    assert aal1_approve.status_code == 403
    assert aal1_approve.json()["error"]["code"] == "mfa_required"

    editor_publish = await publish(api, editor_headers, product["id"])
    assert editor_publish.status_code == 403
    assert editor_publish.json()["error"]["code"] == "forbidden"

    anonymous = await api.client.post(
        f"{APPROVE}/{product['id']}/approve",
        json={"version_id": product["draft"]["id"]},
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"

    approved = await approve(
        api, admin_headers, product["id"], product["draft"]["id"]
    )
    assert approved.status_code == 200


async def test_product_audit_carries_ids_only_not_copy_or_approver_name(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session, private_key, name="APPROVER-FULL-NAME"
    )
    product = await create_product(
        api,
        headers,
        name="SECRET-PRODUCT-NAME",
        summary="SECRET-PRODUCT-SUMMARY",
        description="SECRET-PRODUCT-DESCRIPTION",
    )
    approved = await approve(
        api, headers, product["id"], product["draft"]["id"]
    )
    assert approved.status_code == 200
    assert (await publish(api, headers, product["id"])).status_code == 200

    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_id, summary, changes::text AS changes "
                "FROM audit_log WHERE entity_type = 'products' "
                "ORDER BY created_at"
            )
        )
    ).all()
    assert [row.action for row in rows] == [
        "content.create",
        "product.approve",
        "content.publish",
    ]
    assert all(row.entity_id == UUID(product["id"]) for row in rows)
    assert json.loads(rows[1].changes) == {
        "source_version_id": product["draft"]["id"],
        "source_version_number": 1,
        "version_id": approved.json()["draft"]["id"],
        "version_number": 2,
        "item_key": "placeholder-product",
    }
    serialised = " ".join(f"{row.summary} {row.changes}" for row in rows)
    for private_value in (
        "SECRET-PRODUCT-NAME",
        "SECRET-PRODUCT-SUMMARY",
        "SECRET-PRODUCT-DESCRIPTION",
        "APPROVER-FULL-NAME",
    ):
        assert private_value not in serialised
