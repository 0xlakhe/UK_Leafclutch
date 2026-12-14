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
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    Project,
    ProjectVersion,
    Service,
    ServiceCategory,
    ServiceCategoryVersion,
    ServiceVersion,
)
from app.features.content.collections.base import (
    BaseAdapter,
    _invalid_stored,
    _needle,
    _require_data,
)
from app.features.content.schemas import (
    Collection,
    ServiceCategoryData,
)


class ServiceCategoryAdapter(BaseAdapter):
    name: Collection = "service-categories"
    entity_type = "service_categories"
    ordered = True
    identity_model = ServiceCategory
    version_model = ServiceCategoryVersion
    version_identity_attr = "service_category_id"

    def prepare_payload(
        self, identity: ServiceCategory, data: Any
    ) -> dict[str, Any]:
        _require_data(data, ServiceCategoryData, self.name)
        assert isinstance(data, ServiceCategoryData)
        return data.model_dump(mode="json")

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

    async def check_unpublish(
        self, session: AsyncSession, identity: ServiceCategory
    ) -> None:
        published_service = await session.scalar(
            select(Service.id)
            .join(ServiceVersion, ServiceVersion.id == Service.published_version_id)
            .where(
                Service.published_version_id.is_not(None),
                ServiceVersion.service_category_id == identity.id,
            )
            .limit(1)
        )
        published_project = await session.scalar(
            select(Project.id)
            .join(ProjectVersion, ProjectVersion.id == Project.published_version_id)
            .where(
                Project.published_version_id.is_not(None),
                ProjectVersion.service_category_id == identity.id,
            )
            .limit(1)
        )
        if published_service is not None or published_project is not None:
            raise APIError(409, "category_in_use")

    async def check_delete(
        self, session: AsyncSession, identity: ServiceCategory
    ) -> None:
        service_version = await session.scalar(
            select(ServiceVersion.id)
            .where(ServiceVersion.service_category_id == identity.id)
            .limit(1)
        )
        project_version = await session.scalar(
            select(ProjectVersion.id)
            .where(ProjectVersion.service_category_id == identity.id)
            .limit(1)
        )
        if service_version is not None or project_version is not None:
            raise APIError(409, "category_in_use")
