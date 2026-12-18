"""Generic content workflow invariants over collection declarations.

Payload discriminator checks, category dependencies, live public Media
references, publication gates and category reference blockers live here once.
Collection adapters only declare facts and map rows.
"""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    Media,
    Project,
    ProjectVersion,
    Service,
    ServiceCategory,
    ServiceVersion,
)
from app.features.approvals.service import require_active_approval
from app.features.content.collections.base import (
    CategoryDependency,
    CollectionAdapter,
    MediaReference,
    _as_uuid,
)
from app.features.content.schemas import AdminContentModel, CollectionData


def _require_data(
    data: Any, model: type[AdminContentModel], collection: str
) -> AdminContentModel:
    if not isinstance(data, model) or getattr(data, "collection", None) != collection:
        raise APIError(
            422,
            "validation_error",
            fields={"data.collection": "The data collection must match the path."},
        )
    return data


def _path_value(value: Any, path: tuple[str, ...]) -> Any:
    current = value
    for part in path:
        if isinstance(current, dict):
            current = current.get(part)
        else:
            current = getattr(current, part)
    return current


def prepare_payload(
    adapter: CollectionAdapter, identity: Any, data: Any
) -> dict[str, Any]:
    payload = _require_data(data, adapter.payload_model, adapter.name)
    if identity is not None:
        for rule in adapter.rules.payload_identity:
            expected = getattr(identity, rule.identity_attr)
            actual = _path_value(payload, rule.payload_path)
            if actual != expected:
                raise APIError(
                    422,
                    "validation_error",
                    fields={
                        rule.field: rule.draft_message.format(identity=expected)
                    },
                )
    return payload.model_dump(mode="json")


async def _validate_category_draft(
    session: AsyncSession,
    dependency: CategoryDependency | None,
    payload: dict[str, Any],
) -> None:
    if dependency is None:
        return
    value = payload.get(dependency.payload_field)
    if value is None:
        if dependency.required:
            raise APIError(
                422,
                "validation_error",
                fields={dependency.field_error: dependency.choose_error},
            )
        return
    category = await session.scalar(
        select(ServiceCategory).where(
            ServiceCategory.id == _as_uuid(value),
            ServiceCategory.deleted_at.is_(None),
        )
    )
    if category is None:
        raise APIError(
            422,
            "validation_error",
            fields={dependency.field_error: dependency.choose_error},
        )


def _media_ids_for_rule(
    payload: dict[str, Any], rule: MediaReference
) -> list[UUID]:
    value = payload.get(rule.field)
    if rule.many:
        return [_as_uuid(item[rule.item_field]) for item in (value or [])]
    if value is None:
        return []
    return [_as_uuid(value)]


async def require_live_public_media(
    session: AsyncSession, media_ids: set[UUID], *, field: str
) -> None:
    if not media_ids:
        return
    rows = (
        await session.execute(
            select(Media.id, Media.visibility, Media.deleted_at).where(
                Media.id.in_(media_ids)
            )
        )
    ).all()
    live_public = {
        row.id
        for row in rows
        if row.visibility == "public" and row.deleted_at is None
    }
    if live_public != media_ids:
        raise APIError(
            422,
            "validation_error",
            fields={field: "Choose live public media for this content."},
        )


async def validate_draft(
    session: AsyncSession, adapter: CollectionAdapter, payload: dict[str, Any]
) -> None:
    await _validate_category_draft(session, adapter.rules.category_dependency, payload)
    for rule in adapter.rules.media_references:
        await require_live_public_media(
            session,
            set(_media_ids_for_rule(payload, rule)),
            field=f"data.{rule.field}",
        )


async def version_payload(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any, version: Any
) -> BaseModel:
    payload = await adapter.validate_version(session, identity, version)
    for rule in adapter.rules.payload_identity:
        expected = getattr(identity, rule.identity_attr)
        actual = _path_value(payload, rule.payload_path)
        if actual != expected:
            raise APIError(
                409,
                "invalid_state",
                message=rule.stored_message,
            )
    return payload


async def version_data(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any, version: Any
) -> dict[str, Any]:
    payload = await version_payload(session, adapter, identity, version)
    return cast(CollectionData, payload).model_dump(mode="json")


async def validate_publish(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any, version: Any
) -> None:
    gate = adapter.rules.publication_gate
    if gate == "client_approval":
        subject_attr = adapter.subject_attr
        if subject_attr is None:
            raise RuntimeError(f"{adapter.name} needs a subject_attr for approval")
        await require_active_approval(session, subject_attr, version.id)
    elif gate == "legal_approval":
        if (
            version.approver_id is None
            or version.approved_at is None
            or version.approver_id == version.author_id
        ):
            raise APIError(
                409,
                "approval_required",
                message=(
                    "An Admin other than the author must approve this legal "
                    "version before publication."
                ),
            )
    elif gate == "product_approval":
        if (
            not version.approved_for_uk
            or version.approved_by_user_id is None
            or version.approved_at is None
        ):
            raise APIError(
                409,
                "approval_required",
                message=(
                    "A product needs UK approval before it can be published."
                ),
            )

    dependency = adapter.rules.category_dependency
    if dependency is not None:
        category_id = getattr(version, dependency.version_attr)
        if category_id is None:
            if dependency.required:
                raise APIError(
                    409, "invalid_state", message=dependency.publish_error
                )
            return
        category = await session.scalar(
            select(ServiceCategory).where(
                ServiceCategory.id == category_id,
                ServiceCategory.deleted_at.is_(None),
            )
        )
        if category is None or category.published_version_id is None:
            raise APIError(409, "invalid_state", message=dependency.publish_error)


async def _category_is_referenced(
    session: AsyncSession, category_id: UUID, *, published_only: bool
) -> bool:
    if published_only:
        service_query = (
            select(Service.id)
            .join(ServiceVersion, ServiceVersion.id == Service.published_version_id)
            .where(
                Service.published_version_id.is_not(None),
                ServiceVersion.service_category_id == category_id,
            )
        )
        project_query = (
            select(Project.id)
            .join(
                ProjectVersion,
                ProjectVersion.id == Project.published_version_id,
            )
            .where(
                Project.published_version_id.is_not(None),
                ProjectVersion.service_category_id == category_id,
            )
        )
    else:
        service_query = select(ServiceVersion.id).where(
            ServiceVersion.service_category_id == category_id
        )
        project_query = select(ProjectVersion.id).where(
            ProjectVersion.service_category_id == category_id
        )
    if await session.scalar(service_query.limit(1)) is not None:
        return True
    return await session.scalar(project_query.limit(1)) is not None


async def validate_unpublish(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any
) -> None:
    if adapter.rules.blocks_on_category_references and await _category_is_referenced(
        session, identity.id, published_only=True
    ):
        raise APIError(409, "category_in_use")


async def validate_delete(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any
) -> None:
    if adapter.rules.blocks_on_category_references and await _category_is_referenced(
        session, identity.id, published_only=False
    ):
        raise APIError(409, "category_in_use")
