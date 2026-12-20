"""P5: keyset pagination for admin content lists."""

from __future__ import annotations

import base64
import json
from typing import Any
from uuid import UUID

from sqlalchemy import text

from tests.admin_collections_helpers import (
    FAQS,
    LEGAL,
    LEGAL_KEYS,
    SERVICES,
    SETTINGS,
    create_category,
    create_faq,
    create_service,
    order,
    publish,
    staff_headers,
)
from tests.admin_project_helpers import PROOF_ITEMS, create_proof_item

PAGE_SECTIONS = "/api/v1/admin/content/page-sections"
PRODUCTS = "/api/v1/admin/content/products"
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
ZERO_UUID = "00000000-0000-0000-0000-000000000000"


def _cursor(payload: Any) -> str:
    encoded = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(encoded).decode().rstrip("=")


async def _page_through(
    api,
    headers: dict[str, str],
    path: str,
    *,
    limit: int,
    params: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    cursors: list[str] = []
    seen: set[str] = set()
    cursor: str | None = None
    for _ in range(100):
        query = {"limit": limit, **(params or {})}
        if cursor is not None:
            query["cursor"] = cursor
        response = await api.client.get(path, params=query, headers=headers)
        assert response.status_code == 200, response.text
        body = response.json()
        assert len(body["items"]) <= limit
        items.extend(body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return items, cursors
        assert cursor not in seen
        seen.add(cursor)
        cursors.append(cursor)
    raise AssertionError("pagination did not terminate")


async def test_ordered_collection_keyset_pages_match_order_content(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    faqs = [
        await create_faq(api, headers, question=f"FAQ {index}")
        for index in range(1, 6)
    ]
    published = await publish(api, FAQS, faqs[2]["id"], headers)
    assert published.status_code == 200, published.text

    requested = [
        (faqs[3]["id"], 1),
        (faqs[0]["id"], 2),
        (faqs[4]["id"], 3),
        (faqs[1]["id"], 4),
        (faqs[2]["id"], 5),
    ]
    reordered = await order(api, FAQS, headers, requested)
    assert reordered.status_code == 200, reordered.text
    order_items = reordered.json()["items"]
    assert [item["id"] for item in order_items] == [
        item_id for item_id, _ in requested
    ]
    assert any(item["published_version_id"] is None for item in order_items)
    assert any(item["published_version_id"] is not None for item in order_items)

    paged, cursors = await _page_through(api, headers, FAQS, limit=2)

    assert [item["id"] for item in paged] == [
        item["id"] for item in order_items
    ]
    assert len(paged) == len({item["id"] for item in paged}) == 5
    assert len(cursors) == 2


async def test_order_ties_resolve_by_id_across_pages(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    faqs = [
        await create_faq(api, headers, question=f"TIED-{index}")
        for index in range(3)
    ]
    for faq in faqs:
        await api.session.execute(
            text("UPDATE faqs SET published_sort_order = 7 WHERE id = :id"),
            {"id": UUID(faq["id"])},
        )

    paged, _ = await _page_through(api, headers, FAQS, limit=1)

    assert [item["id"] for item in paged] == sorted(
        faq["id"] for faq in faqs
    )


async def test_keyset_cursor_does_not_skip_after_an_earlier_row_is_deleted(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    faqs = [
        await create_faq(api, headers, question=f"STABLE-{index}")
        for index in range(4)
    ]
    first = await api.client.get(
        FAQS, params={"limit": 2}, headers=headers
    )
    assert first.status_code == 200
    first_body = first.json()
    assert [item["id"] for item in first_body["items"]] == [
        faqs[0]["id"],
        faqs[1]["id"],
    ]
    cursor = first_body["next_cursor"]
    assert cursor is not None

    deleted = await api.client.delete(
        f"{FAQS}/{faqs[0]['id']}", headers=headers
    )
    assert deleted.status_code == 204, deleted.text

    second = await api.client.get(
        FAQS,
        params={"limit": 2, "cursor": cursor},
        headers=headers,
    )
    assert second.status_code == 200, second.text
    assert [item["id"] for item in second.json()["items"]] == [
        faqs[2]["id"],
        faqs[3]["id"],
    ]
    assert second.json()["next_cursor"] is None


async def test_fixed_collection_orders_are_preserved_with_keyset_cursors(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    sections, section_cursors = await _page_through(
        api, headers, PAGE_SECTIONS, limit=4
    )
    assert [item["key"] for item in sections] == SECTION_KEYS
    assert len(section_cursors) == 2

    legal_pages, legal_cursors = await _page_through(
        api, headers, LEGAL, limit=2
    )
    assert [item["key"] for item in legal_pages] == LEGAL_KEYS
    assert len(legal_cursors) == 1

    settings, setting_cursors = await _page_through(
        api, headers, SETTINGS, limit=1
    )
    assert [item["key"] for item in settings] == ["site"]
    assert setting_cursors == []


async def test_faq_status_and_search_filters_combine_with_keyset(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    alpha_draft_one = await create_faq(api, headers, question="Alpha one")
    alpha_published = await create_faq(api, headers, question="Alpha published")
    alpha_draft_two = await create_faq(api, headers, question="Alpha two")
    await create_faq(api, headers, question="Beta")
    assert (
        await publish(api, FAQS, alpha_published["id"], headers)
    ).status_code == 200

    drafts, _ = await _page_through(
        api,
        headers,
        FAQS,
        limit=1,
        params={"status": "unpublished", "q": "alpha"},
    )
    assert [item["id"] for item in drafts] == [
        alpha_draft_one["id"],
        alpha_draft_two["id"],
    ]
    assert all(item["published_version_id"] is None for item in drafts)

    published, _ = await _page_through(
        api,
        headers,
        FAQS,
        limit=1,
        params={"status": "published", "q": "alpha"},
    )
    assert [item["id"] for item in published] == [alpha_published["id"]]


async def test_service_category_and_search_filters_combine_with_keyset(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    brand = await create_category(api, headers, slug="brand")
    other = await create_category(api, headers, slug="other")
    first = await create_service(
        api,
        headers,
        slug="brand-logo-one",
        category_id=brand["id"],
        title="Brand logo one",
    )
    second = await create_service(
        api,
        headers,
        slug="brand-logo-two",
        category_id=brand["id"],
        title="Brand logo two",
    )
    await create_service(
        api,
        headers,
        slug="brand-web",
        category_id=brand["id"],
        title="Brand web",
    )
    await create_service(
        api,
        headers,
        slug="other-logo",
        category_id=other["id"],
        title="Other logo",
    )

    filtered, _ = await _page_through(
        api,
        headers,
        SERVICES,
        limit=1,
        params={"category_id": brand["id"], "q": "logo"},
    )

    assert [item["id"] for item in filtered] == [first["id"], second["id"]]


async def test_proof_kind_and_search_filters_combine_with_keyset(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    figure_one = await create_proof_item(
        api, headers, kind="figure", label="SHARED one"
    )
    figure_two = await create_proof_item(
        api, headers, kind="figure", label="SHARED two"
    )
    await create_proof_item(
        api, headers, kind="figure", label="OTHER"
    )
    await create_proof_item(
        api, headers, kind="testimonial", quote="SHARED quote"
    )

    filtered, _ = await _page_through(
        api,
        headers,
        PROOF_ITEMS,
        limit=1,
        params={"kind": "figure", "q": "shared"},
    )

    assert [item["id"] for item in filtered] == [
        figure_one["id"],
        figure_two["id"],
    ]


async def test_invalid_cursor_shapes_are_validation_errors(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    bad_cursors = [
        "not-a-cursor",
        "%%%%",
        base64.urlsafe_b64encode(b"{not-json").decode().rstrip("="),
        _cursor({"offset": 0}),
        _cursor({"order": "faqs", "values": [1]}),
        _cursor({"order": "faqs", "values": [1], "id": "not-a-uuid"}),
        _cursor({"order": "faqs", "values": ["1"], "id": ZERO_UUID}),
        _cursor({"order": "faqs", "values": [True], "id": ZERO_UUID}),
        _cursor({"order": "faqs", "values": [1, 2], "id": ZERO_UUID}),
        _cursor({"order": "faqs", "values": [], "id": ZERO_UUID}),
        _cursor({"order": "services", "values": [1], "id": ZERO_UUID}),
        _cursor(
            {
                "order": "faqs",
                "values": [1],
                "id": ZERO_UUID,
                "offset": 0,
            }
        ),
    ]

    for cursor in bad_cursors:
        response = await api.client.get(
            FAQS, params={"cursor": cursor}, headers=headers
        )
        assert response.status_code == 422, cursor
        body = response.json()
        assert body["error"]["code"] == "validation_error", cursor
        assert "cursor" in body["error"]["fields"], cursor


async def test_cursor_from_a_different_declared_order_is_rejected(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    await create_faq(api, headers, question="ORDER-BOUND-1")
    await create_faq(api, headers, question="ORDER-BOUND-2")

    faq_first = await api.client.get(
        FAQS, params={"limit": 1}, headers=headers
    )
    faq_cursor = faq_first.json()["next_cursor"]
    assert faq_cursor is not None
    wrong_for_sections = await api.client.get(
        PAGE_SECTIONS,
        params={"limit": 1, "cursor": faq_cursor},
        headers=headers,
    )
    assert wrong_for_sections.status_code == 422
    assert wrong_for_sections.json()["error"]["code"] == "validation_error"
    assert "cursor" in wrong_for_sections.json()["error"]["fields"]

    section_first = await api.client.get(
        PAGE_SECTIONS, params={"limit": 1}, headers=headers
    )
    section_cursor = section_first.json()["next_cursor"]
    assert section_cursor is not None
    wrong_for_faqs = await api.client.get(
        FAQS,
        params={"limit": 1, "cursor": section_cursor},
        headers=headers,
    )
    assert wrong_for_faqs.status_code == 422
    assert wrong_for_faqs.json()["error"]["code"] == "validation_error"
    assert "cursor" in wrong_for_faqs.json()["error"]["fields"]


async def test_empty_collection_and_limit_bounds_are_unchanged(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    empty = await api.client.get(PRODUCTS, headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "next_cursor": None}

    max_limit = await api.client.get(
        FAQS, params={"limit": 100}, headers=headers
    )
    assert max_limit.status_code == 200
    for limit in (0, 101):
        invalid = await api.client.get(
            FAQS, params={"limit": limit}, headers=headers
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "validation_error"
        assert "limit" in invalid.json()["error"]["fields"]
