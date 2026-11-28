from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from openapi_spec_validator import OpenAPIV31SpecValidator
from pydantic import ValidationError

from app.schemas.admin_content import (
    COLLECTION_DATA_MODELS,
    COLLECTIONS,
    ApprovalCreate,
    ContentCreate,
    ContentDraftUpdate,
    ContentVersion,
    FaqData,
    LegalPageData,
    PageSectionData,
    ProductData,
    ProjectData,
    ProofItemData,
    ServiceCategoryData,
    ServiceData,
    SiteSettingsData,
)

SPEC_PATH = Path(__file__).parents[1] / "docs" / "openapi.yaml"
PROOF_PAYLOAD = {"kind": "figure", "value": "12", "label": "Projects delivered"}
MINIMAL_DATA = {
    "page-sections": PageSectionData(
        collection="page-sections",
        payload={"section_key": "hero", "headline": "Headline"},
    ),
    "services": ServiceData(
        collection="services",
        category_id=uuid4(),
        title="Service",
        short_description="Short description",
    ),
    "service-categories": ServiceCategoryData(
        collection="service-categories", name="Category"
    ),
    "projects": ProjectData(
        collection="projects",
        title="Project",
        client_need="Need",
        work_done="Work",
    ),
    "proof-items": ProofItemData(
        collection="proof-items", payload=PROOF_PAYLOAD
    ),
    "faqs": FaqData(collection="faqs", question="Question", answer="Answer"),
    "legal-pages": LegalPageData(
        collection="legal-pages",
        title="Privacy",
        body="# Privacy",
        effective_on=date(2026, 11, 28),
    ),
    "products": ProductData(
        collection="products", name="Product", summary="Summary"
    ),
    "site-settings": SiteSettingsData(
        collection="site-settings",
        legal_name="Leafclutch",
        country_of_incorporation="Nepal",
        geographic_address="Kathmandu",
        contact_email="hello@example.org",
    ),
}


@pytest.fixture(scope="module")
def spec() -> dict:
    return yaml.safe_load(SPEC_PATH.read_text())


def test_openapi_is_valid(spec: dict) -> None:
    OpenAPIV31SpecValidator(spec).validate()


def test_collection_data_union_matches_openapi(spec: dict) -> None:
    schema = spec["components"]["schemas"]["CollectionData"]
    mapping = schema["discriminator"]["mapping"]

    assert set(mapping) == set(COLLECTIONS) == set(COLLECTION_DATA_MODELS)
    for collection, reference in mapping.items():
        component_name = reference.rsplit("/", 1)[-1]
        component = spec["components"]["schemas"][component_name]
        assert component["properties"]["collection"]["const"] == collection
        assert component_name == COLLECTION_DATA_MODELS[collection].__name__


def test_admin_content_envelopes_use_the_union(spec: dict) -> None:
    schemas = spec["components"]["schemas"]
    union_ref = "#/components/schemas/CollectionData"

    assert schemas["ContentCreate"]["properties"]["data"]["$ref"] == union_ref
    assert schemas["ContentDraftUpdate"]["properties"]["data"]["$ref"] == union_ref
    assert schemas["ContentVersion"]["allOf"][1]["properties"]["data"]["$ref"] == union_ref
    assert schemas["PageSection"]["properties"]["payload"]["$ref"] == "#/components/schemas/SectionPayload"
    assert schemas["PageSectionData"]["properties"]["payload"]["$ref"] == "#/components/schemas/SectionPayload"
    assert schemas["ProofItemData"]["properties"]["payload"]["$ref"] == "#/components/schemas/ProofPayload"


def test_section_and_proof_discriminators_match_component_models(spec: dict) -> None:
    schemas = spec["components"]["schemas"]

    section_mapping = schemas["SectionPayload"]["discriminator"]["mapping"]
    assert set(section_mapping) == {
        "hero", "proof_figures", "services", "not_sure", "featured_work",
        "how_we_work", "about", "testimonials", "faqs", "contact",
    }
    for key, reference in section_mapping.items():
        component = schemas[reference.rsplit("/", 1)[-1]]
        assert component["properties"]["section_key"]["const"] == key

    proof_mapping = schemas["ProofPayload"]["discriminator"]["mapping"]
    assert set(proof_mapping) == {"figure", "testimonial", "logo"}
    for kind, reference in proof_mapping.items():
        component = schemas[reference.rsplit("/", 1)[-1]]
        assert component["properties"]["kind"]["const"] == kind


def test_every_openapi_operation_has_tag_and_responses(spec: dict) -> None:
    for path, path_item in spec["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert operation.get("tags"), f"{method.upper()} {path} has no tag"
            assert operation.get("responses"), f"{method.upper()} {path} has no responses"


def test_auth_and_admin_mutations_require_csrf(spec: dict) -> None:
    auth_mutations = [
        "/api/v1/auth/login",
        "/api/v1/auth/invites/accept",
        "/api/v1/auth/mfa/verify",
        "/api/v1/auth/mfa/recovery",
        "/api/v1/auth/password/forgot",
        "/api/v1/auth/password/reset",
    ]
    for path in auth_mutations:
        assert spec["paths"][path]["post"]["security"] == [{"csrfHeader": []}], path

    for path, path_item in spec["paths"].items():
        for method, operation in path_item.items():
            if method not in {"post", "put", "patch", "delete"}:
                continue
            if not path.startswith("/api/v1/admin/"):
                continue
            requirement = operation["security"][0]
            assert "sessionCookie" in requirement, f"{method.upper()} {path} has no session"
            assert "csrfHeader" in requirement, f"{method.upper()} {path} has no CSRF"


def test_admin_operations_declare_required_roles(spec: dict) -> None:
    for path, path_item in spec["paths"].items():
        if not path.startswith("/api/v1/admin/"):
            continue
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert operation.get("x-required-role") in {"Admin", "Editor/Admin"}, (
                f"{method.upper()} {path} has no role annotation"
            )

    admin_only = [
        ("/api/v1/admin/content/{collection}/{id}/publish", "post"),
        ("/api/v1/admin/content/{collection}/{id}/unpublish", "post"),
        ("/api/v1/admin/content/{collection}/{id}/rollback", "post"),
        ("/api/v1/admin/content/{collection}/order", "post"),
        ("/api/v1/admin/content/{collection}/{id}", "delete"),
        ("/api/v1/admin/legal-pages/{id}/approve", "post"),
        ("/api/v1/admin/products/{id}/approve", "post"),
        ("/api/v1/admin/approvals", "post"),
        ("/api/v1/admin/approvals/{id}/revoke", "post"),
        ("/api/v1/admin/media/{id}", "delete"),
        ("/api/v1/admin/enquiries/{id}", "delete"),
        ("/api/v1/admin/enquiries/{id}", "patch"),
        ("/api/v1/admin/users/{id}", "patch"),
        ("/api/v1/admin/audit", "get"),
    ]
    for path, method in admin_only:
        assert spec["paths"][path][method]["x-required-role"] == "Admin", path

    editor_allowed = [
        ("/api/v1/admin/content/{collection}", "get"),
        ("/api/v1/admin/content/{collection}", "post"),
        ("/api/v1/admin/content/{collection}/{id}/draft", "put"),
        ("/api/v1/admin/content/{collection}/{id}/submit", "post"),
        ("/api/v1/admin/media/uploads", "post"),
        ("/api/v1/admin/preview/{collection}/{id}", "get"),
    ]
    for path, method in editor_allowed:
        assert spec["paths"][path][method]["x-required-role"] == "Editor/Admin", path


def test_public_and_auth_operations_are_explicitly_anonymous(spec: dict) -> None:
    allowed = {
        ("/health", "get"),
        ("/health/ready", "get"),
        ("/api/v1/auth/csrf", "get"),
        ("/api/v1/auth/invites/{token}", "get"),
        ("/api/v1/public/site", "get"),
        ("/api/v1/public/landing", "get"),
        ("/api/v1/public/legal/{key}", "get"),
        ("/api/v1/public/enquiries", "post"),
    }
    observed = set()
    for path, path_item in spec["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            if operation.get("security") == []:
                observed.add((path, method))
    assert observed == allowed


def test_error_codes_cover_contract_cases(spec: dict) -> None:
    codes = set(spec["components"]["schemas"]["Error"]["properties"]["code"]["enum"])
    assert {
        "approval_required",
        "approval_expired",
        "privacy_unavailable",
        "privacy_notice_changed",
        "csrf_failed",
    } <= codes


def test_collection_data_models_validate_and_json_round_trip() -> None:
    for collection, model in COLLECTION_DATA_MODELS.items():
        data = model.model_validate_json(MINIMAL_DATA[collection].model_dump_json())
        assert data.collection == collection


def test_section_payload_accepts_json_uuid_strings() -> None:
    data = PageSectionData.model_validate(
        {
            "collection": "page-sections",
            "payload": {
                "section_key": "hero",
                "headline": "Headline",
                "media_id": str(uuid4()),
            },
        }
    )
    assert data.payload.media_id is not None


def test_content_create_identity_rules() -> None:
    assert ContentCreate(
        slug="service", data=MINIMAL_DATA["services"]
    ).data.collection == "services"
    assert ContentCreate(
        kind="figure", data=MINIMAL_DATA["proof-items"]
    ).kind == "figure"
    assert ContentCreate(data=MINIMAL_DATA["faqs"]).data.collection == "faqs"

    with pytest.raises(ValidationError):
        ContentCreate(slug="fixed", data=MINIMAL_DATA["legal-pages"])
    with pytest.raises(ValidationError):
        ContentCreate(data=MINIMAL_DATA["services"])
    with pytest.raises(ValidationError):
        ContentCreate(data=MINIMAL_DATA["proof-items"])
    with pytest.raises(ValidationError):
        ContentCreate(
            kind="logo",
            data=ProofItemData(collection="proof-items", payload=PROOF_PAYLOAD),
        )
    with pytest.raises(ValidationError):
        ContentCreate(slug="faq", data=MINIMAL_DATA["faqs"])
    with pytest.raises(ValidationError):
        ContentCreate(key="hero", data=MINIMAL_DATA["services"])


def test_content_create_accepts_json_shaped_payload() -> None:
    created = ContentCreate.model_validate(
        {
            "slug": "service",
            "data": MINIMAL_DATA["services"].model_dump(mode="json"),
        }
    )
    assert created.data.collection == "services"


def test_content_draft_update_accepts_every_collection() -> None:
    for data in MINIMAL_DATA.values():
        update = ContentDraftUpdate(data=data, expected_version_id=uuid4())
        assert update.data.collection == data.collection


def test_content_version_accepts_json_shaped_payload() -> None:
    version = ContentVersion.model_validate(
        {
            "id": str(uuid4()),
            "version_number": 1,
            "created_at": datetime(2026, 11, 28, 12, 0, tzinfo=UTC).isoformat(),
            "data": MINIMAL_DATA["services"].model_dump(mode="json"),
        }
    )
    assert version.data.collection == "services"


def test_approval_create_requires_exactly_one_subject_and_valid_expiry() -> None:
    base = {
        "approved_by": "Client contact",
        "approved_on": "2026-11-28",
        "evidence_media_id": str(uuid4()),
    }
    ApprovalCreate.model_validate(
        {**base, "project_version_id": str(uuid4()), "proof_item_version_id": None}
    )
    ApprovalCreate.model_validate(
        {**base, "project_version_id": None, "proof_item_version_id": str(uuid4())}
    )
    with pytest.raises(ValidationError):
        ApprovalCreate.model_validate(base)
    with pytest.raises(ValidationError):
        ApprovalCreate.model_validate(
            {
                **base,
                "project_version_id": str(uuid4()),
                "proof_item_version_id": str(uuid4()),
            }
        )
    with pytest.raises(ValidationError):
        ApprovalCreate.model_validate(
            {
                **base,
                "approved_on": "2026-11-28",
                "expires_on": "2026-11-27",
                "project_version_id": str(uuid4()),
            }
        )
