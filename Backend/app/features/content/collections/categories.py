"""Service categories: ordered records referenced by Services and Projects."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ServiceCategory, ServiceCategoryVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    ReviewQueueSpec,
    _invalid_stored,
    _needle,
)
from app.features.content.schemas import Collection, ServiceCategoryData


class ServiceCategoryAdapter(BaseAdapter):
    name: Collection = "service-categories"
    entity_type = "service_categories"
    fixed = False
    ordered = True
    identity_model = ServiceCategory
    version_model = ServiceCategoryVersion
    version_identity_attr = "service_category_id"
    subject_attr = None
    payload_model = ServiceCategoryData
    rules = CollectionRules(blocks_on_category_references=True)
    review_queue = ReviewQueueSpec(
        title_kind="version",
        title_column="name",
        fallback_column="slug",
    )

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> ServiceCategory:
        return ServiceCategory(slug=slug or "", created_by_user_id=actor_id)

    def build_version(
        self,
        identity: ServiceCategory,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ServiceCategoryVersion:
        return ServiceCategoryVersion(
            service_category_id=identity.id,
            version_number=version_number,
            name=payload["name"],
            description=payload.get("description"),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: ServiceCategory, version: ServiceCategoryVersion
    ) -> ServiceCategoryData:
        try:
            return ServiceCategoryData(
                collection="service-categories",
                name=version.name,
                description=version.description,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        return query.where(
            or_(
                func.lower(ServiceCategory.slug).like(needle, escape="\\"),
                ServiceCategory.draft_version_id.in_(
                    select(ServiceCategoryVersion.id).where(
                        func.lower(ServiceCategoryVersion.name).like(
                            needle, escape="\\"
                        )
                    )
                ),
                ServiceCategory.published_version_id.in_(
                    select(ServiceCategoryVersion.id).where(
                        func.lower(ServiceCategoryVersion.name).like(
                            needle, escape="\\"
                        )
                    )
                ),
            )
        )
