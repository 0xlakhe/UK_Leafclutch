from __future__ import annotations

import importlib.util
from pathlib import Path

from app.db.models import (
    FAQ,
    FAQVersion,
    LegalPage,
    PageSection,
    SiteSettings,
)
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    ListOrder,
)
from app.features.content.collections.registry import (
    all_collection_adapters,
    reviewed_collection_specs,
)
from app.features.content.schemas import FaqData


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

    projects_ref = by_name["projects"].rules.media_references[0]
    assert projects_ref.name == "project_media"
    assert projects_ref.payload_path == ("media",)
    assert projects_ref.live_public_on_draft is True
    assert projects_ref.guard_table == "project_media"

    proof_ref = by_name["proof-items"].rules.media_references[0]
    assert proof_ref.payload_path == ("media_id",)
    assert proof_ref.live_public_on_draft is True
    assert proof_ref.version_attr == "media_id"

    product_ref = by_name["products"].rules.media_references[0]
    assert product_ref.payload_path == ("cover_media_id",)
    assert product_ref.live_public_on_draft is True
    assert product_ref.version_attr == "cover_media_id"

    service_ref = by_name["services"].rules.media_references[0]
    assert service_ref.name == "service_icon"
    assert service_ref.payload_path == ("icon_media_id",)
    assert service_ref.live_public_on_draft is False
    assert service_ref.version_attr == "icon_media_id"

    section_ref = by_name["page-sections"].rules.media_references[0]
    assert section_ref.name == "page_section_payload"
    assert section_ref.payload_path == ("payload", "media_id")
    assert section_ref.stored_payload_path == ("media_id",)
    assert section_ref.live_public_on_draft is False

    settings_ref = by_name["site-settings"].rules.media_references[0]
    assert settings_ref.name == "site_social_image"
    assert settings_ref.payload_path == (
        "seo_defaults",
        "default_social_image_media_id",
    )
    assert settings_ref.stored_payload_path == ("default_social_image_media_id",)
    assert settings_ref.live_public_on_draft is False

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


def test_collection_list_orders_are_declared_on_the_adapter_seam() -> None:
    by_name = {adapter.name: adapter for adapter in all_collection_adapters()}
    for adapter in by_name.values():
        order = adapter.list_order
        assert isinstance(order, ListOrder)
        assert order.name == adapter.name
        assert len(order.order_by) == len(order.expressions) + 1
        assert order.order_by[-1] is adapter.identity_model.id

    for name in (
        "faqs",
        "products",
        "projects",
        "proof-items",
        "service-categories",
        "services",
    ):
        order = by_name[name].list_order
        model = by_name[name].identity_model
        assert len(order.expressions) == 1
        assert order.expressions[0] is model.published_sort_order
        assert order.value_types == (int,)

    sections = by_name["page-sections"].list_order
    assert sections.expressions[0] is PageSection.position
    assert sections.value_types == (int,)
    assert sections.row_values(
        PageSection(section_key="hero", position=2)
    ) == (2,)

    legal = by_name["legal-pages"].list_order
    assert legal.value_types == (int,)
    for key, rank in (
        ("privacy", 0),
        ("cookies", 1),
        ("terms", 2),
        ("accessibility", 3),
        ("other", 4),
    ):
        assert legal.row_values(LegalPage(page_key=key)) == (rank,)

    settings = by_name["site-settings"].list_order
    assert settings.expressions[0] is SiteSettings.settings_key
    assert settings.value_types == (str,)
    assert settings.row_values(
        SiteSettings(settings_key="site")
    ) == ("site",)

    class UnorderedProbe(BaseAdapter):
        name = "faqs"
        entity_type = "faqs"
        fixed = False
        ordered = False
        identity_model = FAQ
        version_model = FAQVersion
        version_identity_attr = "faq_id"
        subject_attr = None
        payload_model = FaqData
        rules = CollectionRules()
        review_queue = None

    probe = UnorderedProbe().list_order
    assert probe.expressions == ()
    assert probe.value_types == ()
    assert len(probe.order_by) == 1
    assert probe.order_by[0] is FAQ.id
    assert probe.row_values(object()) == ()


def test_declared_media_references_match_database_guard_tables() -> None:
    adapters = all_collection_adapters()
    declared = [
        reference
        for adapter in adapters
        for reference in adapter.rules.media_references
    ]
    names = [reference.name for reference in declared]
    assert len(names) == len(set(names))

    migration_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "5f1c8a2d7b64_guard_media_references.py"
    )
    spec = importlib.util.spec_from_file_location("guard_migration", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    guard_tables = set(module.TRIGGERS)

    assert {reference.guard_table for reference in declared} == guard_tables
    assert all(callable(reference.reference_query) for reference in declared)
