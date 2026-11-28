"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Only page sections are
registered in the P4.1 slice; later collections add an adapter without changing
the router or the publish workflow.

The adapter is the only place that knows a collection's JSONB payload shape or
its identity columns. The service in ``admin_content`` works through this seam.
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import ValidationError
from sqlalchemy import Select, func

from app.core.errors import APIError
from app.models import PageSection, PageSectionVersion
from app.schemas.admin_content import Collection, ContentStatus, PageSectionData
from app.schemas.content import SectionPayload, section_payload_adapter


class CollectionAdapter(Protocol):
    """The behaviour a collection supplies to the generic admin workflow."""

    name: Collection
    entity_type: str
    fixed: bool
    ordered: bool
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str

    def identity_key(self, identity: Any) -> str: ...

    def list_order(self) -> tuple[Any, ...]: ...

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select: ...

    def apply_search(self, query: Select, q: str) -> Select: ...

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]: ...

    def build_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> Any: ...

    def validate_version(self, identity: Any, version: Any) -> SectionPayload: ...

    def version_data(self, identity: Any, version: Any) -> dict[str, Any]: ...


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PageSectionAdapter:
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

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select:
        if status == "in_review":
            return query.where(PageSection.draft_state == "in_review")
        if status == "draft":
            return query.where(PageSection.draft_state == "draft")
        if status == "published":
            return query.where(PageSection.published_version_id.is_not(None))
        return query.where(PageSection.published_version_id.is_(None))

    def apply_search(self, query: Select, q: str) -> Select:
        needle = f"%{_escape_like(q.strip().lower())}%"
        return query.where(
            func.lower(PageSection.section_key).like(needle, escape="\\")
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
        return data.payload.model_dump(mode="json")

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
            payload=payload,
            created_by_user_id=actor_id,
        )

    def validate_version(
        self, identity: PageSection, version: PageSectionVersion
    ) -> SectionPayload:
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
        return payload

    def version_data(
        self, identity: PageSection, version: PageSectionVersion
    ) -> dict[str, Any]:
        payload = self.validate_version(identity, version)
        return {
            "collection": self.name,
            "payload": payload.model_dump(mode="json"),
        }


_ADAPTERS: dict[str, CollectionAdapter] = {}


def _register(adapter: CollectionAdapter) -> None:
    _ADAPTERS[adapter.name] = adapter


_register(PageSectionAdapter())


def get_collection_adapter(collection: str) -> CollectionAdapter:
    adapter = _ADAPTERS.get(collection)
    if adapter is None:
        raise APIError(404, "not_found")
    return adapter
