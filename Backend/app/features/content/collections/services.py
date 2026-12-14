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
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    Service,
    ServiceCategory,
    ServiceVersion,
)
from app.features.content.collections.base import (
    BaseAdapter,
    _as_uuid,
    _as_uuid_or_none,
    _invalid_stored,
    _needle,
    _require_data,
)
from app.features.content.schemas import (
    Collection,
    ServiceData,
)


class ServiceAdapter(BaseAdapter):
    name: Collection = "services"
    entity_type = "services"
    ordered = True
    identity_model = Service
    version_model = ServiceVersion
    version_identity_attr = "service_id"

    def prepare_payload(self, identity: Service, data: Any) -> dict[str, Any]:
        _require_data(data, ServiceData, self.name)
        assert isinstance(data, ServiceData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Service:
        return Service(slug=slug or "", created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Service,
        payload: dict[str, Any],
    ) -> None:
        category = await session.scalar(
            select(ServiceCategory).where(
                ServiceCategory.id == _as_uuid(payload["category_id"]),
                ServiceCategory.deleted_at.is_(None),
            )
        )
        if category is None:
            raise APIError(
                422,
                "validation_error",
                fields={"data.category_id": "Choose an active service category."},
            )

    def build_version(
        self,
        identity: Service,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ServiceVersion:
        return ServiceVersion(
            service_id=identity.id,
            version_number=version_number,
            service_category_id=_as_uuid(payload["category_id"]),
            icon_media_id=_as_uuid_or_none(payload.get("icon_media_id")),
            title=payload["title"],
            short_description=payload["short_description"],
            long_description=payload.get("long_description"),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: Service, version: ServiceVersion
    ) -> ServiceData:
        try:
            return ServiceData(
                collection="services",
                category_id=version.service_category_id,
                title=version.title,
                short_description=version.short_description,
                long_description=version.long_description,
                icon_media_id=version.icon_media_id,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        return query.where(
            or_(
                func.lower(Service.slug).like(needle, escape="\\"),
                Service.draft_version_id.in_(
                    select(ServiceVersion.id).where(
                        func.lower(ServiceVersion.title).like(needle, escape="\\")
                    )
                ),
                Service.published_version_id.in_(
                    select(ServiceVersion.id).where(
                        func.lower(ServiceVersion.title).like(needle, escape="\\")
                    )
                ),
            )
        )

    def apply_category(self, query: Select, category_id: UUID) -> Select:
        return query.where(
            or_(
                Service.draft_version_id.in_(
                    select(ServiceVersion.id).where(
                        ServiceVersion.service_category_id == category_id
                    )
                ),
                Service.published_version_id.in_(
                    select(ServiceVersion.id).where(
                        ServiceVersion.service_category_id == category_id
                    )
                ),
            )
        )

    async def validate_publish(
        self, session: AsyncSession, identity: Service, version: ServiceVersion
    ) -> None:
        category = await session.scalar(
            select(ServiceCategory).where(
                ServiceCategory.id == version.service_category_id,
                ServiceCategory.deleted_at.is_(None),
            )
        )
        if category is None or category.published_version_id is None:
            raise APIError(
                409,
                "invalid_state",
                message="Publish the service category before this service.",
            )
