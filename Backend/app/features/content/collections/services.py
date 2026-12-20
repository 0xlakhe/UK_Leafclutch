"""Services: ordered content records grouped under a published category."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Service, ServiceVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CategoryDependency,
    CollectionRules,
    MediaReference,
    ReviewQueueSpec,
    _as_uuid,
    _as_uuid_or_none,
    _invalid_stored,
    _needle,
)
from app.features.content.schemas import Collection, ServiceData


class ServiceAdapter(BaseAdapter):
    name: Collection = "services"
    entity_type = "services"
    fixed = False
    ordered = True
    identity_model = Service
    version_model = ServiceVersion
    version_identity_attr = "service_id"
    subject_attr = None
    payload_model = ServiceData
    rules = CollectionRules(
        category_dependency=CategoryDependency(
            payload_field="category_id",
            version_attr="service_category_id",
            field_error="data.category_id",
            choose_error="Choose an active service category.",
            publish_error="Publish the service category before this service.",
            required=True,
        ),
        media_references=(
            MediaReference(
                name="service_icon",
                payload_path=("icon_media_id",),
                version_attr="icon_media_id",
                guard_table="service_versions",
                reference_query=lambda media_id: select(
                    ServiceVersion.id
                ).where(ServiceVersion.icon_media_id == media_id),
            ),
        ),
    )
    review_queue = ReviewQueueSpec(
        title_kind="version",
        title_column="title",
        fallback_column="slug",
    )

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Service:
        return Service(slug=slug or "", created_by_user_id=actor_id)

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
