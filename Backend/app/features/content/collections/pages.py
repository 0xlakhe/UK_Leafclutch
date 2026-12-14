"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Each collection adds an
adapter without changing the router or the publish workflow.

The adapter is the only place that knows a collection's payload shape or its
identity columns. The content workflow works through this seam.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    PageSection,
    PageSectionVersion,
)
from app.features.content.collections.base import (
    BaseAdapter,
    _needle,
)
from app.features.content.payloads import (
    section_payload_adapter,
)
from app.features.content.schemas import (
    Collection,
    PageSectionData,
)


class PageSectionAdapter(BaseAdapter):
    """The ten fixed landing sections, stored as validated JSONB payloads."""

    name: Collection = "page-sections"
    entity_type = "page_sections"
    fixed = True
    ordered = False
    identity_model = PageSection
    version_model = PageSectionVersion
    version_identity_attr = "page_section_id"

    def identity_key(self, identity: PageSection) -> str:
        return identity.section_key

    def list_order(self) -> tuple[Any, ...]:
        return (PageSection.position, PageSection.id)

    def apply_search(self, query: Select, q: str) -> Select:
        return query.where(
            func.lower(PageSection.section_key).like(_needle(q), escape="\\")
        )

    def prepare_payload(self, identity: PageSection, data: Any) -> dict[str, Any]:
        if not isinstance(data, PageSectionData):
            raise APIError(
                422,
                "validation_error",
                fields={"data.collection": "The data collection must match the path."},
            )
        if data.payload.section_key != identity.section_key:
            raise APIError(
                422,
                "validation_error",
                fields={
                    "data.payload.section_key": (
                        f"This section accepts only the "
                        f"{identity.section_key} payload."
                    )
                },
            )
        return data.model_dump(mode="json")

    def build_version(
        self,
        identity: PageSection,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> PageSectionVersion:
        return PageSectionVersion(
            page_section_id=identity.id,
            version_number=version_number,
            payload=payload["payload"],
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: PageSection, version: PageSectionVersion
    ) -> PageSectionData:
        try:
            payload = section_payload_adapter.validate_python(version.payload)
        except ValidationError as exc:
            raise APIError(
                409,
                "invalid_state",
                message="The stored section payload is invalid and cannot be published.",
            ) from exc
        if payload.section_key != identity.section_key:
            raise APIError(
                409,
                "invalid_state",
                message="The stored section payload does not match its section.",
            )
        return PageSectionData(collection="page-sections", payload=payload)
