from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from openapi_spec_validator import OpenAPIV31SpecValidator
from pydantic import ValidationError

from app.features.approvals.schemas import ApprovalCreate
from app.features.content.schemas import (
    COLLECTION_DATA_MODELS,
    COLLECTIONS,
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


def test_bearer_and_bff_security_are_declared(spec: dict) -> None:
    schemes = spec["components"]["securitySchemes"]
    assert set(schemes) == {"bearerAuth", "bffSecret"}
    assert schemes["bearerAuth"]["type"] == "http"
    assert schemes["bearerAuth"]["scheme"] == "bearer"
    assert schemes["bffSecret"]["type"] == "apiKey"
    assert schemes["bffSecret"]["in"] == "header"
    assert schemes["bffSecret"]["name"] == "X-BFF-Secret"
    assert spec["security"] == [{"bearerAuth": []}]


def test_auth_paths_use_the_expected_scheme(spec: dict) -> None:
    assert spec["paths"]["/api/v1/auth/session"]["post"]["security"] == [
        {"bearerAuth": []}
    ]
    assert spec["paths"]["/api/v1/auth/me"]["get"]["security"] == [
        {"bearerAuth": []}
    ]
    assert spec["paths"]["/api/v1/auth/audit"]["post"]["security"] == [
        {"bffSecret": []}
    ]
    for path in ("/api/v1/auth/invites/{token}", "/api/v1/auth/invites/accept"):
        for method, operation in spec["paths"][path].items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert operation["security"] == []

    invite_lookup = spec["paths"]["/api/v1/auth/invites/{token}"]["get"]
    assert set(invite_lookup["responses"]) >= {"404", "410"}
    assert invite_lookup["responses"]["404"]["$ref"] == "#/components/responses/NotFound"
    assert invite_lookup["responses"]["410"]["$ref"] == "#/components/responses/Gone"
    assert "Gone" in spec["components"]["responses"]


def test_custom_auth_paths_are_absent(spec: dict) -> None:
    removed = {
        "/api/v1/auth/csrf",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/mfa/verify",
        "/api/v1/auth/mfa/recovery",
        "/api/v1/auth/password/forgot",
        "/api/v1/auth/password/reset",
        "/api/v1/auth/password/change",
    }
    assert removed.isdisjoint(spec["paths"])
    for path, path_item in spec["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            security = operation.get("security")
            if isinstance(security, list):
                for requirement in security:
                    assert {"sessionCookie", "csrfHeader"}.isdisjoint(requirement), path


def test_every_admin_operation_requires_bearer_and_mfa(spec: dict) -> None:
    for path, path_item in spec["paths"].items():
        if not path.startswith("/api/v1/admin/"):
            continue
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert operation["security"] == [{"bearerAuth": []}], path
            assert operation.get("x-requires-mfa") is True, path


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
            assert operation.get("x-requires-mfa") is True, (
                f"{method.upper()} {path} has no MFA annotation"
            )

    admin_only = [
        ("/api/v1/admin/content/{collection}/{id}/publish", "post"),
        ("/api/v1/admin/content/{collection}/{id}/unpublish", "post"),
        ("/api/v1/admin/content/{collection}/{id}/rollback", "post"),
        ("/api/v1/admin/content/{collection}/order", "post"),
        ("/api/v1/admin/legal-pages/{id}/approve", "post"),
        ("/api/v1/admin/products/{id}/approve", "post"),
        ("/api/v1/admin/approvals", "post"),
        ("/api/v1/admin/approvals/{id}/revoke", "post"),
        ("/api/v1/admin/enquiries/{id}", "delete"),
        ("/api/v1/admin/enquiries/{id}", "patch"),
        ("/api/v1/admin/users", "get"),
        ("/api/v1/admin/users/{id}", "get"),
        ("/api/v1/admin/users/{id}", "patch"),
        ("/api/v1/admin/users/invites", "get"),
        ("/api/v1/admin/users/invites", "post"),
        ("/api/v1/admin/users/invites/{id}/resend", "post"),
        ("/api/v1/admin/users/invites/{id}", "delete"),
        ("/api/v1/admin/users/{id}/password-reset", "post"),
        ("/api/v1/admin/users/{id}/mfa/reset", "post"),
        ("/api/v1/admin/audit", "get"),
    ]
    for path, method in admin_only:
        assert spec["paths"][path][method]["x-required-role"] == "Admin", path

    editor_allowed = [
        ("/api/v1/admin/content/{collection}", "get"),
        ("/api/v1/admin/content/{collection}", "post"),
        ("/api/v1/admin/content/{collection}/{id}", "delete"),
        ("/api/v1/admin/content/{collection}/{id}/draft", "put"),
        ("/api/v1/admin/content/{collection}/{id}/submit", "post"),
        ("/api/v1/admin/media/{id}", "delete"),
        ("/api/v1/admin/media/uploads", "post"),
        ("/api/v1/admin/preview/{collection}/{id}", "get"),
    ]
    for path, method in editor_allowed:
        assert spec["paths"][path][method]["x-required-role"] == "Editor/Admin", path


def test_content_delete_contract(spec: dict) -> None:
    operation = spec["paths"]["/api/v1/admin/content/{collection}/{id}"]["delete"]
    assert operation["x-required-role"] == "Editor/Admin"
    assert operation["x-requires-mfa"] is True
    assert set(operation["responses"]) >= {"204", "401", "403", "404", "409"}
    description = operation["description"]
    for phrase in (
        "created_by",
        "draft_state",
        "in_review",
        "fixed",
        "category_in_use",
    ):
        assert phrase in description, phrase

    summary = spec["components"]["schemas"]["ContentItemSummary"]
    created_by = summary["properties"]["created_by"]
    assert created_by["oneOf"] == [
        {"$ref": "#/components/schemas/UserSummary"},
        {"type": "null"},
    ]
    assert "created_by" not in summary["required"]


def test_cursor_parameter_describes_keyset_pagination(spec: dict) -> None:
    cursor = spec["components"]["parameters"]["Cursor"]
    assert cursor["name"] == "cursor"
    assert cursor["in"] == "query"
    assert cursor["schema"] == {"type": "string"}
    description = cursor["description"]
    for phrase in ("Opaque", "keyset cursor", "next_cursor", "not an offset"):
        assert phrase in description, phrase


def test_forbidden_response_describes_ownership_refusals(spec: dict) -> None:
    description = spec["components"]["responses"]["Forbidden"]["description"]
    for phrase in (
        "Wrong role",
        "disabled user",
        "missing aal2",
        "content draft creator",
        "media uploader",
    ):
        assert phrase in description, phrase


def test_media_delete_contract(spec: dict) -> None:
    operation = spec["paths"]["/api/v1/admin/media/{id}"]["delete"]
    assert operation["x-required-role"] == "Editor/Admin"
    assert operation["x-requires-mfa"] is True
    assert set(operation["responses"]) >= {"204", "401", "403", "404", "409"}
    description = operation["description"]
    for phrase in (
        "Editor",
        "Admin",
        "uploader_user_id",
        "403 forbidden",
        "media_in_use",
        "FOR SHARE",
    ):
        assert phrase in description, phrase


def test_public_and_auth_operations_are_explicitly_anonymous(spec: dict) -> None:
    allowed = {
        ("/health", "get"),
        ("/health/ready", "get"),
        ("/api/v1/auth/invites/{token}", "get"),
        ("/api/v1/auth/invites/accept", "post"),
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


def test_admin_user_and_invite_schemas_are_supabase_shaped(spec: dict) -> None:
    schemas = spec["components"]["schemas"]
    user = schemas["User"]["properties"]
    assert {"mfa_enrolled_at", "last_sign_in_at", "last_seen_at"} <= set(user)
    assert {"totp_enabled_at", "password_hash", "totp_secret"}.isdisjoint(user)
    assert schemas["User"]["properties"]["role"]["$ref"].endswith("/UserRole")

    admin_props = schemas["AdminUser"]["allOf"][1]["properties"]
    assert {"disabled_at", "created_at", "updated_at"} <= set(admin_props)

    invite = schemas["Invite"]
    assert {"name", "expires_at"} <= set(invite["required"])
    assert set(schemas["InviteCreate"]["required"]) == {"email", "name", "role"}
    accept = schemas["InviteAcceptRequest"]
    assert set(accept["required"]) == {"token", "password"}
    assert "name" not in accept["properties"]
    assert accept["properties"]["password"]["minLength"] == 12

    audit = schemas["AuthAuditRequest"]
    assert set(audit["required"]) == {"event", "email_hash"}
    assert set(audit["properties"]["event"]["enum"]) == {
        "sign_in_failed", "sign_out", "password_reset"
    }
    assert schemas["SessionInfo"]["properties"]["aal"]["enum"] == ["aal1", "aal2"]
    session_info = schemas["SessionInfo"]
    assert set(session_info["required"]) == {
        "session_id", "aal", "idle_expires_at", "token_expires_at"
    }
    assert "absolute_expires_at" not in session_info["properties"]


def test_admin_invite_list_contract(spec: dict) -> None:
    path = "/api/v1/admin/users/invites"
    operation = spec["paths"][path]["get"]

    assert operation["security"] == [{"bearerAuth": []}]
    assert operation["x-required-role"] == "Admin"
    assert operation["x-requires-mfa"] is True

    parameter_refs = {
        parameter["$ref"] for parameter in operation["parameters"] if "$ref" in parameter
    }
    assert parameter_refs == {
        "#/components/parameters/Cursor",
        "#/components/parameters/Limit",
    }
    inline = {
        parameter["name"]: parameter
        for parameter in operation["parameters"]
        if "name" in parameter
    }
    assert set(inline) == {"status", "q"}
    assert inline["status"]["in"] == "query"
    assert inline["status"]["schema"]["enum"] == [
        "pending", "accepted", "expired", "revoked"
    ]
    assert inline["status"]["schema"]["default"] == "pending"
    assert inline["q"]["in"] == "query"
    assert inline["q"]["schema"]["maxLength"] == 200

    response_ref = (
        operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    )
    assert response_ref == "#/components/schemas/InviteList"

    schemas = spec["components"]["schemas"]
    invite_list = schemas["InviteList"]
    assert set(invite_list["required"]) == {"items", "next_cursor"}
    assert invite_list["properties"]["items"]["items"]["$ref"] == (
        "#/components/schemas/AdminInvite"
    )

    admin_invite = schemas["AdminInvite"]
    assert set(admin_invite["properties"]) == {
        "id", "email", "name", "role", "expires_at", "created_at", "invited_by"
    }
    assert set(admin_invite["required"]) == {
        "id", "email", "name", "role", "expires_at", "created_at", "invited_by"
    }
    assert "token_hash" not in admin_invite["properties"]
    assert admin_invite["properties"]["invited_by"]["oneOf"] == [
        {"$ref": "#/components/schemas/UserSummary"},
        {"type": "null"},
    ]


def test_session_email_sync_conflict_contract(spec: dict) -> None:
    operation = spec["paths"]["/api/v1/auth/session"]["post"]
    assert "409" in operation["responses"]
    assert operation["responses"]["409"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }
    codes = set(spec["components"]["schemas"]["Error"]["properties"]["code"]["enum"])
    assert "email_conflict" in codes
    description = operation["description"].lower()
    assert "jwt email" in description
    assert "user_metadata" in description
    assert "last_seen_at" in description


def test_auth_and_admin_user_endpoint_catalogue(spec: dict) -> None:
    assert {"post"} == set(spec["paths"]["/api/v1/auth/session"])
    assert {"get"} == set(spec["paths"]["/api/v1/auth/me"])
    assert {"post"} == set(spec["paths"]["/api/v1/auth/audit"])
    assert {
        "/api/v1/admin/users",
        "/api/v1/admin/users/{id}",
        "/api/v1/admin/users/invites",
        "/api/v1/admin/users/invites/{id}",
        "/api/v1/admin/users/invites/{id}/resend",
        "/api/v1/admin/users/{id}/password-reset",
        "/api/v1/admin/users/{id}/mfa/reset",
    } <= set(spec["paths"])


def test_error_codes_cover_contract_cases(spec: dict) -> None:
    codes = set(spec["components"]["schemas"]["Error"]["properties"]["code"]["enum"])
    assert {
        "approval_required",
        "approval_expired",
        "privacy_unavailable",
        "privacy_notice_changed",
        "mfa_required",
        "session_idle",
        "invalid_token",
        "email_conflict",
    } <= codes
    assert "csrf_failed" not in codes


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


def test_admin_user_lifecycle_contract(spec: dict) -> None:
    operations = {
        ("/api/v1/admin/users", "get"): "200",
        ("/api/v1/admin/users/{id}", "get"): "200",
        ("/api/v1/admin/users/{id}", "patch"): "200",
        ("/api/v1/admin/users/invites", "get"): "200",
        ("/api/v1/admin/users/invites", "post"): "201",
        ("/api/v1/admin/users/invites/{id}/resend", "post"): "202",
        ("/api/v1/admin/users/invites/{id}", "delete"): "204",
        ("/api/v1/admin/users/{id}/password-reset", "post"): "202",
        ("/api/v1/admin/users/{id}/mfa/reset", "post"): "202",
    }
    for (path, method), success in operations.items():
        operation = spec["paths"][path][method]
        assert operation["tags"] == ["Admin users"], path
        assert operation["security"] == [{"bearerAuth": []}], path
        assert operation["x-required-role"] == "Admin", path
        assert operation["x-requires-mfa"] is True, path
        assert success in operation["responses"], path

    users_list = spec["paths"]["/api/v1/admin/users"]["get"]
    assert users_list["responses"]["200"]["content"]["application/json"][
        "schema"
    ]["$ref"] == "#/components/schemas/AdminUserList"
    assert "422" in users_list["responses"]

    patch = spec["components"]["schemas"]["UserPatch"]
    assert patch["minProperties"] == 1
    assert set(patch["properties"]) == {"name", "role", "disabled"}
    name_property = patch["properties"]["name"]
    assert name_property["type"] == "string"
    assert name_property["minLength"] == 1
    assert name_property["maxLength"] == 200
    assert "control characters" in name_property["description"].lower()
    patch_operation = spec["paths"]["/api/v1/admin/users/{id}"]["patch"]
    assert "name" in patch_operation["summary"].lower()
    assert "user.name_change" in patch_operation["description"]
    assert "metadata" in patch_operation["description"].lower()
    assert patch_operation["requestBody"]["content"]["application/json"]["schema"][
        "$ref"
    ] == "#/components/schemas/UserPatch"

    invite_create = spec["paths"]["/api/v1/admin/users/invites"]["post"]
    assert invite_create["responses"]["201"]["content"]["application/json"][
        "schema"
    ]["$ref"] == "#/components/schemas/Invite"
    assert "503" in spec["paths"]["/api/v1/admin/users/{id}/password-reset"][
        "post"
    ]["responses"]
    assert "503" in spec["paths"]["/api/v1/admin/users/{id}/mfa/reset"]["post"][
        "responses"
    ]

    removed = {
        "/api/v1/admin/users/sign-out-all",
        "/api/v1/admin/users/{id}/sessions",
        "/api/v1/admin/users/{id}/logout",
    }
    assert removed.isdisjoint(spec["paths"])


def test_enquiry_contract_covers_public_and_admin_operations(spec: dict) -> None:
    public = spec["paths"]["/api/v1/public/enquiries"]["post"]
    assert public["security"] == []
    assert public["tags"] == ["Enquiries"]
    assert set(public["responses"]) >= {
        "201", "400", "401", "409", "422", "429", "503"
    }
    headers = {
        parameter["name"]: parameter
        for parameter in public["parameters"]
        if "name" in parameter
    }
    assert set(headers) == {"X-BFF-Secret", "X-Client-IP"}
    assert headers["X-BFF-Secret"]["in"] == "header"
    assert headers["X-BFF-Secret"]["required"] is True
    assert headers["X-Client-IP"]["in"] == "header"
    assert headers["X-Client-IP"]["required"] is True
    assert headers["X-Client-IP"]["schema"]["maxLength"] == 64
    assert "cf-connecting-ip" not in {name.lower() for name in headers}

    codes = set(spec["components"]["schemas"]["Error"]["properties"]["code"]["enum"])
    assert "invalid_client_ip" in codes
    assert "Unauthorized" in spec["components"]["responses"]
    assert public["responses"]["401"]["$ref"] == "#/components/responses/Unauthorized"

    rate_limited = spec["components"]["responses"]["RateLimited"]
    assert set(rate_limited["headers"]) == {
        "Retry-After",
        "RateLimit-Limit",
        "RateLimit-Remaining",
        "RateLimit-Reset",
    }

    # FastAPI returns 429 only from the public enquiry limiter. Cloudflare edge
    # rules may return their own 429 before the request reaches FastAPI; that is
    # an infrastructure control, not part of this origin contract.
    for path, path_item in spec["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            if (path, method) == ("/api/v1/public/enquiries", "post"):
                continue
            assert "429" not in operation["responses"], (
                f"{method.upper()} {path} advertises a FastAPI rate limit "
                "that is not enforced"
            )

    create = spec["components"]["schemas"]["EnquiryCreate"]
    assert set(create["required"]) == {
        "name",
        "email",
        "message",
        "consent",
        "consent_notice_version_id",
        "turnstile_token",
        "source_page",
    }
    assert create["properties"]["consent"]["const"] is True
    assert "marketing_opt_in" not in create["properties"]
    assert spec["components"]["schemas"]["EnquiryCreated"]["properties"][
        "status"
    ]["const"] == "received"

    export = spec["paths"]["/api/v1/admin/enquiries/export"]["get"]
    assert export["x-required-role"] == "Admin"
    assert export["x-requires-mfa"] is True
    assert set(export["responses"]["200"]["headers"]) >= {
        "Content-Disposition",
        "Cache-Control",
    }

    patch = spec["components"]["schemas"]["EnquiryPatch"]
    assert patch["minProperties"] == 1
    assert set(patch["properties"]) == {"status", "first_replied_at"}


def test_public_content_read_contract(spec: dict) -> None:
    operations = {
        "/api/v1/public/site": "NotFound",
        "/api/v1/public/landing": None,
        "/api/v1/public/legal/{key}": "NotFound",
    }
    for path, not_found in operations.items():
        operation = spec["paths"][path]["get"]
        assert operation["security"] == [], path
        assert operation["tags"] == ["Public"], path
        assert "304" in operation["responses"], path
        assert set(operation["responses"]["200"]["headers"]) == {
            "ETag",
            "Cache-Control",
        }, path
        parameter_refs = {
            item["$ref"]
            for item in operation["parameters"]
            if "$ref" in item
        }
        assert "#/components/parameters/IfNoneMatch" in parameter_refs, path
        if not_found is not None:
            assert operation["responses"]["404"]["$ref"] == (
                f"#/components/responses/{not_found}"
            ), path

    legal = spec["paths"]["/api/v1/public/legal/{key}"]["get"]
    legal_parameter = next(
        item for item in legal["parameters"] if "$ref" in item
        and item["$ref"].endswith("/LegalPageKey")
    )
    assert legal_parameter["$ref"] == "#/components/parameters/LegalPageKey"
    assert spec["components"]["parameters"]["LegalPageKey"]["schema"]["enum"] == [
        "privacy",
        "cookies",
        "terms",
        "accessibility",
    ]

    schemas = spec["components"]["schemas"]
    site = schemas["SiteSettingsPublic"]
    assert {
        "legal_name",
        "country_of_incorporation",
        "geographic_address",
        "contact_email",
        "phone",
        "home_registry",
        "registration_number",
        "head_office_location",
        "legal_form",
        "limited_liability_status",
        "insolvency_information",
        "vat_number",
        "working_hours",
        "footer_links",
        "legal_pages",
        "privacy_notice",
        "seo_defaults",
    } <= set(site["properties"])
    assert site["properties"]["privacy_notice"]["oneOf"][1] == {"type": "null"}
    assert "privacy_notice" in site["required"]

    landing = schemas["Landing"]
    assert set(landing["required"]) == {
        "seo",
        "sections",
        "services",
        "featured_projects",
        "proof_figures",
        "testimonials",
        "client_logos",
        "faqs",
    }
    assert landing["properties"]["featured_projects"]["maxItems"] == 6
    assert schemas["ServiceGroup"]["description"].startswith(
        "A published category with at least one published service"
    )

    legal_page = schemas["LegalPage"]
    assert set(legal_page["required"]) == {
        "key",
        "slug",
        "title",
        "body",
        "version_number",
        "effective_on",
    }


def test_public_seo_contract_adds_the_absolute_social_image_url(spec: dict) -> None:
    schemas = spec["components"]["schemas"]
    admin = schemas["SEODefaults"]
    assert set(admin["properties"]) == {
        "meta_title",
        "meta_description",
        "default_social_image_media_id",
    }
    assert "default_social_image_url" not in admin["properties"]

    public = schemas["PublicSEODefaults"]
    assert public["allOf"][0]["$ref"] == "#/components/schemas/SEODefaults"
    url = public["allOf"][1]["properties"]["default_social_image_url"]
    assert url["type"] == ["string", "null"]
    assert url["format"] == "uri"
    assert "default_social_image_url" not in public["allOf"][1].get("required", [])

    assert schemas["SiteSettingsPublic"]["properties"]["seo_defaults"]["$ref"] == (
        "#/components/schemas/PublicSEODefaults"
    )
    assert schemas["Landing"]["properties"]["seo"]["$ref"] == (
        "#/components/schemas/PublicSEODefaults"
    )
    assert schemas["LegalPage"]["properties"]["seo"]["$ref"] == (
        "#/components/schemas/PublicSEODefaults"
    )

    admin_settings = schemas["SiteSettingsData"]["properties"]["seo_defaults"]
    assert admin_settings["$ref"] == "#/components/schemas/SEODefaults"


def test_media_contract_covers_upload_visibility_and_signed_urls(spec: dict) -> None:
    uploads = spec["paths"]["/api/v1/admin/media/uploads"]["post"]
    complete = spec["paths"]["/api/v1/admin/media"]["post"]
    patch = spec["paths"]["/api/v1/admin/media/{id}"]["patch"]
    signed = spec["paths"]["/api/v1/admin/media/{id}/signed-url"]["get"]

    for operation in (uploads, complete, patch, signed):
        assert operation["x-required-role"] == "Editor/Admin"
        assert operation["x-requires-mfa"] is True

    assert "503" in uploads["responses"]
    assert "503" in patch["responses"]
    assert "503" in signed["responses"]

    schemas = spec["components"]["schemas"]
    upload_request = schemas["MediaUploadRequest"]
    assert "alt_text" in upload_request["properties"]
    assert upload_request["allOf"][0]["then"]["required"] == ["alt_text"]
    assert upload_request["allOf"][0]["if"]["properties"]["visibility"]["const"] == "public"

    complete_request = schemas["MediaCompleteRequest"]
    assert complete_request["allOf"][0]["then"]["required"] == ["alt_text"]
    assert "pattern" in complete_request["properties"]["object_key"]

    assert set(schemas["MediaPatch"]["properties"]) == {
        "alt_text",
        "visibility",
        "original_filename",
        "width",
        "height",
    }

    assert set(schemas["SignedUrl"]["required"]) == {"url", "expires_at"}
    assert schemas["SignedUrl"]["properties"]["expires_at"]["type"] == [
        "string",
        "null",
    ]

    expiry = next(
        item
        for item in signed["parameters"]
        if item.get("name") == "expires_in"
    )
    assert expiry["schema"] == {
        "type": "integer",
        "minimum": 30,
        "maximum": 300,
        "default": 300,
    }

    listed = spec["paths"]["/api/v1/admin/media"]["get"]
    detail = spec["paths"]["/api/v1/admin/media/{id}"]["get"]
    delete = spec["paths"]["/api/v1/admin/media/{id}"]["delete"]
    assert listed["x-required-role"] == "Editor/Admin"
    assert detail["x-required-role"] == "Editor/Admin"
    assert delete["x-required-role"] == "Editor/Admin"
    assert delete["x-requires-mfa"] is True
    assert "409" in delete["responses"]
    query_names = {
        item.get("name")
        for item in listed["parameters"]
        if "name" in item
    }
    assert query_names == {"q", "visibility"}


def test_products_stay_off_the_public_surface(spec: dict) -> None:
    assert not [
        path
        for path in spec["paths"]
        if path.startswith("/api/v1/public/product")
    ]

    approve = spec["paths"]["/api/v1/admin/products/{id}/approve"]["post"]
    assert approve["x-required-role"] == "Admin"
    assert approve["x-requires-mfa"] is True
    assert "409" in approve["responses"]

    collection = spec["components"]["schemas"]["Collection"]["enum"]
    assert "products" in collection

    product = spec["components"]["schemas"]["ProductData"]
    assert set(product["properties"]) == {
        "collection",
        "name",
        "summary",
        "description",
        "cover_media_id",
    }
    assert "approved_for_uk" not in product["properties"]

    approve_description = approve["description"].lower()
    assert "preserves the draft author" in approve_description
    assert "original draft author" in approve_description
    assert "has no preserved author_id" not in approve_description
    assert "naming the approver from the clone" not in approve_description

    order = spec["paths"]["/api/v1/admin/content/{collection}/order"]["post"]
    assert "products" in order["description"]
    publish = spec["paths"][
        "/api/v1/admin/content/{collection}/{id}/publish"
    ]["post"]
    assert "product" in publish["description"].lower()


def test_content_summary_staff_approval_and_publish_readiness_contract(
    spec: dict,
) -> None:
    schemas = spec["components"]["schemas"]
    summary = schemas["ContentItemSummary"]
    properties = summary["properties"]

    staff = schemas["StaffApproval"]
    assert set(staff["required"]) == {"approved_by", "approved_at"}
    assert (
        staff["properties"]["approved_by"]["$ref"]
        == "#/components/schemas/UserSummary"
    )
    assert staff["properties"]["approved_at"]["type"] == "string"
    assert staff["properties"]["approved_at"]["format"] == "date-time"

    assert properties["requires_staff_approval"]["type"] == "boolean"
    assert properties["requires_staff_approval"]["default"] is False
    assert properties["staff_approval"]["oneOf"] == [
        {"$ref": "#/components/schemas/StaffApproval"},
        {"type": "null"},
    ]
    assert properties["draft_author"]["oneOf"] == [
        {"$ref": "#/components/schemas/UserSummary"},
        {"type": "null"},
    ]
    assert properties["can_publish"]["type"] == "boolean"
    assert properties["can_publish"]["default"] is True
    assert properties["publish_blocked_reason"]["oneOf"] == [
        {"$ref": "#/components/schemas/PublishBlockedReason"},
        {"type": "null"},
    ]

    reason = schemas["PublishBlockedReason"]
    assert reason["type"] == "string"
    assert set(reason["enum"]) == {
        "staff_approval_required",
        "client_approval_required",
        "client_approval_expired",
        "no_draft",
        "already_published",
        "invalid_stored_version",
        "category_not_published",
    }
    reason_description = reason["description"].lower()
    assert (
        reason_description.index("no_draft")
        < reason_description.index("already_published")
        < reason_description.index("invalid_stored_version")
        < reason_description.index("staff_approval_required")
        < reason_description.index("client_approval_required")
        < reason_description.index("client_approval_expired")
        < reason_description.index("category_not_published")
    )
    assert "europe/london" in reason_description

    detail = schemas["ContentItemDetail"]
    assert {
        "$ref": "#/components/schemas/ContentItemSummary"
    } in detail["allOf"]

    staff_description = properties["staff_approval"]["description"].lower()
    assert "current draft" in staff_description
    assert "legal" in staff_description and "product" in staff_description
    draft_author_description = properties["draft_author"]["description"].lower()
    assert "author" in draft_author_description
    assert "legal-pages" in draft_author_description
    assert "product" in draft_author_description
    assert "null" in draft_author_description
    assert "approver" in draft_author_description
    assert "preserved `author_id`" in draft_author_description
    assert "approval clone preserves" in draft_author_description
    assert "legacy approved product" in draft_author_description
    assert "report null rather than the approver" in draft_author_description
    assert "has no preserved author_id" not in draft_author_description
    assert "reports the clone's `created_by_user_id`" not in draft_author_description
    assert "legal-pages" in properties["requires_staff_approval"]["description"]
    assert "products" in properties["requires_staff_approval"]["description"]

    readiness_description = (
        properties["can_publish"]["description"]
        + " "
        + properties["publish_blocked_reason"]["description"]
    ).lower()
    assert "snapshot" in readiness_description
    assert "current draft" in readiness_description
    assert "server" in readiness_description
    assert "stored" in readiness_description
    assert "invalid_stored_version" in readiness_description
    assert "not performed by list reads" not in readiness_description

    publish = spec["paths"][
        "/api/v1/admin/content/{collection}/{id}/publish"
    ]["post"]
    publish_description = publish["description"].lower()
    assert "snapshot" in publish_description
    assert "current draft" in publish_description
    assert "stored" in publish_description
    assert "invalid_stored_version" in publish_description
    assert "exceptional stored-version validation" not in publish_description
