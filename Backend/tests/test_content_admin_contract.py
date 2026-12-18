from __future__ import annotations

import json
from pathlib import Path

from app.features.content.admin_contract import (
    build_collection_descriptor,
    collection_contract_text,
)

ROOT = Path(__file__).resolve().parents[1]
DESCRIPTOR = ROOT / "docs" / "content-collections.json"


def test_content_collection_descriptor_matches_backend_declarations() -> None:
    assert DESCRIPTOR.read_text() == collection_contract_text()


def test_content_collection_descriptor_covers_registry_and_frontend_facts() -> None:
    descriptor = json.loads(DESCRIPTOR.read_text())
    registry = build_collection_descriptor()

    assert descriptor["collection_order"] == [
        "page-sections",
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "faqs",
        "legal-pages",
        "products",
        "site-settings",
    ]
    assert [item["collection"] for item in descriptor["collections"]] == descriptor[
        "collection_order"
    ]
    assert descriptor == registry
    assert descriptor["proof_kinds"] == ["figure", "testimonial", "logo"]
    assert descriptor["legal_keys"] == [
        "privacy",
        "cookies",
        "terms",
        "accessibility",
    ]
    assert len(descriptor["page_section_keys"]) == 10
    assert len(descriptor["dashboard_groups"]) == 6
    assert set(descriptor["starters"]) == {
        "page-sections",
        "legal-pages",
        "site-settings",
    }
    assert set(descriptor["templates"]) == {
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "faqs",
        "products",
    }
    assert descriptor["review_metadata"]["products"] is None
    assert descriptor["review_metadata"]["projects"]["title_kind"] == "version"
