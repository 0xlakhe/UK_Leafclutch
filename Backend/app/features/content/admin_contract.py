"""Backend-owned Admin collection descriptor for the Frontend harness.

The descriptor combines live collection adapter facts (fixed/ordered, publication
gate, category field, review metadata) with the Admin labels, refusal copy,
neutral starter payloads and create-form templates. It is generated to
``docs/content-collections.json``; the Frontend generates its collection model
from that artifact, so capability and starter-shape drift is caught by checks.
"""

from __future__ import annotations

import json
from typing import Any

from app.features.content.collections.registry import all_collection_adapters

FIXED_REASON = (
    "Fixed records are seeded. Create is refused with 422 validation_error; "
    "delete and reorder with 409 invalid_state."
)


def _meta(
    label: str,
    description: str,
    identity_label: str,
    *,
    identity_kind: bool = False,
    fixed_reason: str | None = None,
    create_refusal: str | None = None,
    delete_refusal: str | None = None,
    order_refusal: str | None = None,
) -> dict[str, Any]:
    return {
        "label": label,
        "description": description,
        "identityKind": identity_kind,
        "identityLabel": identity_label,
        "fixedReason": fixed_reason,
        "createRefusal": create_refusal,
        "deleteRefusal": delete_refusal,
        "orderRefusal": order_refusal,
    }


ADMIN_COLLECTION_META: dict[str, dict[str, Any]] = {
    "page-sections": _meta(
        "Page sections",
        "The ten landing-page sections, edited by fixed key and published in a fixed order.",
        "Section key",
        fixed_reason=FIXED_REASON,
        create_refusal="Page sections cannot be created; the ten section keys are seeded.",
        delete_refusal="Page sections cannot be deleted; the API returns 409 invalid_state.",
        order_refusal="Page sections use a fixed position. Reorder is refused with 409 invalid_state.",
    ),
    "services": _meta(
        "Services",
        "Service entries grouped by category. A service can only publish while its category is published.",
        "Slug",
    ),
    "service-categories": _meta(
        "Service categories",
        "Categories that group services. A category in use cannot be unpublished or deleted.",
        "Slug",
    ),
    "projects": _meta(
        "Projects",
        "Featured work. Publishing or rolling back needs an active client approval for the chosen version.",
        "Slug",
    ),
    "proof-items": _meta(
        "Proof items",
        "Figures, testimonials and logos. Publishing needs an active client approval for the chosen version.",
        "Kind",
        identity_kind=True,
    ),
    "faqs": _meta(
        "FAQs",
        "Frequently asked questions, published in the order set below.",
        "Question",
    ),
    "legal-pages": _meta(
        "Legal pages",
        "Privacy, cookies, terms and accessibility. Each version needs approval by a different Admin.",
        "Legal key",
        fixed_reason=FIXED_REASON,
        create_refusal="Legal pages cannot be created; the four legal keys are seeded.",
        delete_refusal="Legal pages cannot be deleted; the API returns 409 invalid_state.",
        order_refusal="Legal pages are not an ordered collection. Reorder is refused with 409 invalid_state.",
    ),
    "products": _meta(
        "Products",
        "Placeholder-only under the closed D-3 decision. Publishing needs UK approval on the chosen version; there is no public product route yet.",
        "Slug",
    ),
    "site-settings": _meta(
        "Site settings",
        "The single site-settings record: company details, working hours, footer links and SEO defaults.",
        "Settings key",
        fixed_reason=FIXED_REASON,
        create_refusal="Site settings is a singleton; it cannot be created again.",
        delete_refusal="Site settings cannot be deleted; the API returns 409 invalid_state.",
        order_refusal="Site settings is a singleton and is not ordered. Reorder is refused with 409 invalid_state.",
    ),
}

PROOF_KINDS = ["figure", "testimonial", "logo"]

COLLECTION_ORDER = [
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

LEGAL_KEYS = ["privacy", "cookies", "terms", "accessibility"]

PAGE_SECTION_KEYS = [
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

PAGE_SECTION_LABELS = {
    "hero": "Hero",
    "proof_figures": "Proof figures",
    "services": "Services",
    "not_sure": "Not sure",
    "featured_work": "Featured work",
    "how_we_work": "How we work",
    "about": "About",
    "testimonials": "Testimonials",
    "faqs": "FAQs",
    "contact": "Contact",
}

PROOF_KIND_LABELS = {
    "figure": "Figure",
    "testimonial": "Testimonial",
    "logo": "Logo",
}

REVIEW_LABELS = {
    "page-sections": "Page section",
    "services": "Service",
    "service-categories": "Service",
    "projects": "Project",
    "proof-items": "Proof item",
    "faqs": "FAQ",
    "legal-pages": "Legal page",
}

APPROVAL_RECORD_COLLECTIONS = {
    "Project approval": "projects",
    "Proof approval": "proof-items",
}

DASHBOARD_GROUPS = [
    {
        "id": "sections",
        "label": "Page sections",
        "primaryCollection": "page-sections",
        "collections": ["page-sections"],
    },
    {
        "id": "services",
        "label": "Services",
        "primaryCollection": "services",
        "collections": ["services", "service-categories"],
    },
    {
        "id": "projects",
        "label": "Projects",
        "primaryCollection": "projects",
        "collections": ["projects"],
    },
    {
        "id": "proof-items",
        "label": "Proof items",
        "primaryCollection": "proof-items",
        "collections": ["proof-items"],
    },
    {
        "id": "faqs",
        "label": "FAQs",
        "primaryCollection": "faqs",
        "collections": ["faqs"],
    },
    {
        "id": "legal-pages",
        "label": "Legal pages",
        "primaryCollection": "legal-pages",
        "collections": ["legal-pages"],
    },
]

PAGE_SECTION_STARTERS: dict[str, dict[str, Any]] = {
    "hero": {
        "section_key": "hero",
        "headline": "",
        "introduction": None,
        "primary_action": {"label": "Enquire", "href": "/#contact"},
        "secondary_action": {"label": "See work", "href": "/#work"},
        "media_id": None,
    },
    "proof_figures": {"section_key": "proof_figures", "heading": None},
    "services": {
        "section_key": "services",
        "heading": None,
        "introduction": None,
    },
    "not_sure": {
        "section_key": "not_sure",
        "heading": "",
        "body": "",
        "action": None,
    },
    "featured_work": {
        "section_key": "featured_work",
        "heading": None,
        "introduction": None,
    },
    "how_we_work": {
        "section_key": "how_we_work",
        "heading": None,
        "introduction": None,
        "stages": [],
        "code_ownership_note": None,
        "security_note": None,
        "uk_hours_note": None,
    },
    "about": {
        "section_key": "about",
        "heading": None,
        "body": "",
        "media_id": None,
    },
    "testimonials": {
        "section_key": "testimonials",
        "heading": None,
        "introduction": None,
    },
    "faqs": {
        "section_key": "faqs",
        "heading": None,
        "introduction": None,
    },
    "contact": {
        "section_key": "contact",
        "heading": None,
        "introduction": None,
        "response_time_text": None,
        "what_happens_next": None,
        "calendar_link": None,
    },
}

SITE_SETTINGS_STARTER: dict[str, Any] = {
    "collection": "site-settings",
    "legal_name": "",
    "country_of_incorporation": "",
    "geographic_address": "",
    "contact_email": "",
    "phone": None,
    "home_registry": None,
    "registration_number": None,
    "head_office_location": None,
    "legal_form": None,
    "limited_liability_status": None,
    "insolvency_information": None,
    "vat_number": None,
    "working_hours": [],
    "footer_links": [],
    "seo_defaults": {
        "meta_title": None,
        "meta_description": None,
        "default_social_image_media_id": None,
    },
}

PROOF_ITEM_TEMPLATES: dict[str, dict[str, Any]] = {
    "figure": {
        "collection": "proof-items",
        "media_id": None,
        "payload": {"kind": "figure", "value": "", "label": ""},
    },
    "testimonial": {
        "collection": "proof-items",
        "media_id": None,
        "payload": {
            "kind": "testimonial",
            "quote": "",
            "attribution_name": "",
        },
    },
    "logo": {
        "collection": "proof-items",
        "media_id": None,
        "payload": {"kind": "logo", "organisation_name": ""},
    },
}

CREATE_TEMPLATES: dict[str, Any] = {
    "services": {
        "collection": "services",
        "category_id": "",
        "title": "",
        "short_description": "",
    },
    "service-categories": {"collection": "service-categories", "name": ""},
    "projects": {
        "collection": "projects",
        "title": "",
        "client_need": "",
        "work_done": "",
        "technologies": [],
        "service_category_id": None,
        "media": [],
    },
    "proof-items": PROOF_ITEM_TEMPLATES,
    "faqs": {"collection": "faqs", "question": "", "answer": ""},
    "products": {"collection": "products", "name": "", "summary": ""},
}

APPROVAL_KIND_BY_GATE = {
    "client_approval": "client",
    "legal_approval": "legal",
    "product_approval": "product",
}


def build_collection_descriptor() -> dict[str, Any]:
    adapters_by_name: dict[str, Any] = {
        adapter.name: adapter for adapter in all_collection_adapters()
    }
    if set(adapters_by_name) != set(COLLECTION_ORDER):
        raise ValueError(
            "Collection registry and Admin collection order differ: "
            f"{sorted(adapters_by_name)} vs {sorted(COLLECTION_ORDER)}"
        )
    collections: list[dict[str, Any]] = []
    review_metadata: dict[str, Any] = {}
    for name in COLLECTION_ORDER:
        adapter = adapters_by_name[name]
        if adapter.name not in ADMIN_COLLECTION_META:
            raise ValueError(
                f"Admin metadata missing for collection {adapter.name!r}"
            )
        meta = ADMIN_COLLECTION_META[adapter.name]
        gate = adapter.rules.publication_gate
        category = adapter.rules.category_dependency
        review = adapter.review_queue
        collections.append(
            {
                "collection": adapter.name,
                "label": meta["label"],
                "description": meta["description"],
                "fixed": adapter.fixed,
                "ordered": adapter.ordered,
                "approval": APPROVAL_KIND_BY_GATE.get(gate) if gate else None,
                "categoryField": (
                    category.payload_field if category is not None else None
                ),
                "identityKind": meta["identityKind"],
                "identityLabel": meta["identityLabel"],
                "fixedReason": meta["fixedReason"],
                "createRefusal": meta["createRefusal"],
                "deleteRefusal": meta["deleteRefusal"],
                "orderRefusal": meta["orderRefusal"],
            }
        )
        review_metadata[adapter.name] = (
            {
                "title_kind": review.title_kind,
                "title_column": review.title_column,
                "fallback_column": review.fallback_column,
            }
            if review is not None
            else None
        )
    return {
        "collection_order": COLLECTION_ORDER,
        "collections": collections,
        "proof_kinds": PROOF_KINDS,
        "legal_keys": LEGAL_KEYS,
        "page_section_keys": PAGE_SECTION_KEYS,
        "page_section_labels": PAGE_SECTION_LABELS,
        "proof_kind_labels": PROOF_KIND_LABELS,
        "review_labels": REVIEW_LABELS,
        "approval_record_collections": APPROVAL_RECORD_COLLECTIONS,
        "dashboard_groups": DASHBOARD_GROUPS,
        "review_metadata": review_metadata,
        "templates": CREATE_TEMPLATES,
        "starters": {
            "page-sections": PAGE_SECTION_STARTERS,
            "legal-pages": {
                "collection": "legal-pages",
                "title": "",
                "body": "",
            },
            "site-settings": SITE_SETTINGS_STARTER,
        },
    }


def collection_contract_text() -> str:
    return (
        json.dumps(build_collection_descriptor(), indent=2, ensure_ascii=False)
        + "\n"
    )
