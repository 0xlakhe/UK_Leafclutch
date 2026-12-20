"""The ten fixed landing Page sections, stored as validated JSONB payloads."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import PageSection, PageSectionVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    ListOrder,
    MediaReference,
    PayloadIdentityRule,
    ReviewQueueSpec,
    _needle,
)
from app.features.content.payloads import section_payload_adapter
from app.features.content.schemas import Collection, PageSectionData


class PageSectionAdapter(BaseAdapter):
    name: Collection = "page-sections"
    entity_type = "page_sections"
    fixed = True
    ordered = False
    identity_model = PageSection
    version_model = PageSectionVersion
    version_identity_attr = "page_section_id"
    subject_attr = None
    payload_model = PageSectionData
    rules = CollectionRules(
        payload_identity=(
            PayloadIdentityRule(
                identity_attr="section_key",
                payload_path=("payload", "section_key"),
                stored_payload_path=("section_key",),
                field="data.payload.section_key",
                draft_message="This section accepts only the {identity} payload.",
                stored_message="The stored section payload does not match its section.",
            ),
        ),
        media_references=(
            MediaReference(
                name="page_section_payload",
                payload_path=("payload", "media_id"),
                stored_payload_path=("media_id",),
                guard_table="page_section_versions",
                reference_query=lambda media_id: select(
                    PageSectionVersion.id
                ).where(
                    PageSectionVersion.payload["media_id"].astext
                    == str(media_id)
                ),
            ),
        ),
    )
    review_queue = ReviewQueueSpec(title_kind="page_section")

    def identity_key(self, identity: PageSection) -> str:
        return identity.section_key

    @property
    def list_order(self) -> ListOrder:
        return ListOrder(
            name=self.name,
            expressions=(PageSection.position,),
            value_types=(int,),
            id_column=PageSection.id,
            key_from_row=lambda row: (row.position,),
        )

    def apply_search(self, query: Select, q: str) -> Select:
        return query.where(
            func.lower(PageSection.section_key).like(_needle(q), escape="\\")
        )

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
        return PageSectionData(collection="page-sections", payload=payload)
