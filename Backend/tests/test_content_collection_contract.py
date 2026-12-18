from __future__ import annotations

from app.features.content.collections.base import CollectionRules
from app.features.content.collections.registry import (
    all_collection_adapters,
    reviewed_collection_specs,
)


def test_every_content_collection_declares_facts_and_rules() -> None:
    adapters = all_collection_adapters()

    assert [adapter.name for adapter in adapters] == [
        "page-sections",
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "products",
        "faqs",
        "legal-pages",
        "site-settings",
    ]
    for adapter in adapters:
        assert isinstance(adapter.rules, CollectionRules)
        assert adapter.payload_model is not None
        assert isinstance(adapter.fixed, bool)
        assert isinstance(adapter.ordered, bool)

    by_name = {adapter.name: adapter for adapter in adapters}
    assert by_name["services"].rules.category_dependency is not None
    assert by_name["services"].rules.category_dependency.required is True
    assert by_name["projects"].rules.category_dependency is not None
    assert by_name["projects"].rules.category_dependency.required is False
    assert [
        rule.field for rule in by_name["projects"].rules.media_references
    ] == ["media"]
    assert [
        rule.field for rule in by_name["proof-items"].rules.media_references
    ] == ["media_id"]
    assert [
        rule.field for rule in by_name["products"].rules.media_references
    ] == ["cover_media_id"]

    reviewed = reviewed_collection_specs()
    assert [spec.key for spec in reviewed] == [
        "page-sections",
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "faqs",
        "legal-pages",
    ]
    specs = {spec.key: spec for spec in reviewed}
    assert specs["services"].title_column == "title"
    assert specs["services"].fallback_column == "slug"
    assert specs["proof-items"].title_kind == "proof_kind"
