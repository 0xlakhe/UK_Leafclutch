"""The implemented auth slice and the OpenAPI contract stay in step."""

from pathlib import Path

import yaml
from openapi_spec_validator import OpenAPIV31SpecValidator

from app.main import app

SPEC_PATH = Path(__file__).parents[1] / "docs" / "openapi.yaml"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def _spec() -> dict:
    return yaml.safe_load(SPEC_PATH.read_text())


def _implemented_auth_operations() -> set[tuple[str, str]]:
    operations: set[tuple[str, str]] = set()
    for path, path_item in app.openapi()["paths"].items():
        if not path.startswith("/api/v1/auth"):
            continue
        for method in path_item:
            if method.lower() in HTTP_METHODS:
                operations.add((path, method.lower()))
    return operations


def test_openapi_remains_valid() -> None:
    OpenAPIV31SpecValidator(_spec()).validate()


def test_the_implemented_auth_operations_match_the_contract() -> None:
    spec = _spec()
    contracted = {
        (path, method)
        for path, path_item in spec["paths"].items()
        if path.startswith("/api/v1/auth")
        for method in path_item
        if method in HTTP_METHODS
    }

    assert _implemented_auth_operations() == contracted


def test_invite_accept_lists_expired_and_admin_outage_responses() -> None:
    operation = _spec()["paths"]["/api/v1/auth/invites/accept"]["post"]

    assert operation["responses"]["410"]["$ref"] == "#/components/responses/Gone"
    assert operation["responses"]["503"]["$ref"] == (
        "#/components/responses/ServiceUnavailable"
    )
    assert operation["responses"]["409"]["$ref"] == (
        "#/components/responses/Conflict"
    )


def test_auth_response_schemas_carry_the_session_summary() -> None:
    schemas = _spec()["components"]["schemas"]

    user = schemas["User"]
    assert set(user["required"]) == {
        "id",
        "name",
        "email",
        "role",
        "mfa_enrolled_at",
        "last_sign_in_at",
        "last_seen_at",
    }
    session = schemas["SessionInfo"]
    assert set(session["required"]) == {
        "session_id",
        "aal",
        "idle_expires_at",
        "token_expires_at",
    }
    assert schemas["Invite"]["properties"]["accepted_at"]["type"] == [
        "string",
        "null",
    ]
