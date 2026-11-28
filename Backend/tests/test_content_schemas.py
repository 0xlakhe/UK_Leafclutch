from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.db.types import uuid7
from app.schemas.content import (
    section_payload_adapter,
    seo_defaults_adapter,
    working_hours_adapter,
)


def test_uuid7_is_rfc_9562_version_and_variant() -> None:
    value = uuid7()
    assert value.version == 7
    assert value.variant == "specified in RFC 4122"


def test_section_payload_discriminator_and_extra_fields() -> None:
    payload = section_payload_adapter.validate_python(
        {"section_key": "hero", "headline": "Headline"}
    )
    assert payload.section_key == "hero"
    with pytest.raises(ValidationError):
        section_payload_adapter.validate_python(
            {"section_key": "hero", "headline": "Headline", "unknown": "rejected"}
        )
    with pytest.raises(ValidationError):
        section_payload_adapter.validate_python({"section_key": "hero", "body": "Wrong shape"})


def test_settings_json_models_reject_inconsistent_hours() -> None:
    working_hours_adapter.validate_python(
        [{"day": "Monday", "closed": False, "opens": "09:00", "closes": "17:00"}]
    )
    with pytest.raises(ValidationError):
        working_hours_adapter.validate_python([{"day": "Monday", "closed": False}])
    with pytest.raises(ValidationError):
        working_hours_adapter.validate_python(
            [{"day": "Monday", "closed": True}, {"day": "Monday", "closed": True}]
        )
    assert seo_defaults_adapter.validate_python({}).meta_title is None
