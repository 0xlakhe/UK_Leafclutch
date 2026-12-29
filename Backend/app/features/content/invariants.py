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
from app.db.media_rules import require_live_public_media
from app.db.models import (
    Project,
    ProjectVersion,
    Service,
    ServiceCategory,
    ServiceVersion,
)
from app.features.approvals.service import (
    client_approval_error,
    load_client_approval_publish_state,
)
from app.features.content.collections.base import (
    CategoryDependency,
    CollectionAdapter,
    MediaReference,
    _as_uuid,
)
from app.features.content.publication import (
    category_dependency_block_reason,
    publication_gate_block_reason,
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
            if part not in current:
                return None
            current = current.get(part)
        else:
            if not hasattr(current, part):
                return None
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
    value = _path_value(payload, rule.payload_path)
    if rule.many:
        return [
            _as_uuid(item[rule.item_field])
            for item in (value or [])
            if isinstance(item, dict) and rule.item_field in item
        ]
    if value is None:
        return []
    return [_as_uuid(value)]


async def validate_draft(
    session: AsyncSession, adapter: CollectionAdapter, payload: dict[str, Any]
) -> None:
    await _validate_category_draft(session, adapter.rules.category_dependency, payload)
    for rule in adapter.rules.media_references:
        if not rule.live_public_on_draft:
            continue
        await require_live_public_media(
            session,
            set(_media_ids_for_rule(payload, rule)),
            field="data." + ".".join(rule.payload_path),
        )


async def stored_version_payloads(
    session: AsyncSession,
    adapter: CollectionAdapter,
    entries: list[tuple[Any, Any]],
) -> dict[UUID, BaseModel | APIError]:
    """Validate stored versions in one adapter batch and apply identity rules."""
    if not entries:
        return {}
    results = await adapter.validate_versions(session, entries)
    for identity, version in entries:
        result = results.get(version.id)
        if result is None:
            raise RuntimeError(
                f"{adapter.name} returned no validation result for a stored version"
            )
        if isinstance(result, APIError):
            continue
        for rule in adapter.rules.payload_identity:
            expected = getattr(identity, rule.identity_attr)
            actual = _path_value(result, rule.payload_path)
            if actual != expected:
                results[version.id] = APIError(
                    409,
                    "invalid_state",
                    message=rule.stored_message,
                )
                break
    return results


async def version_payload(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any, version: Any
) -> BaseModel:
    results = await stored_version_payloads(
        session, adapter, [(identity, version)]
    )
    result = results.get(version.id)
    if result is None:
        raise RuntimeError(
            f"{adapter.name} returned no validation result for a stored version"
        )
    if isinstance(result, APIError):
        raise result
    return result


async def version_data(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any, version: Any
) -> dict[str, Any]:
    payload = await version_payload(session, adapter, identity, version)
    return cast(CollectionData, payload).model_dump(mode="json")


async def published_category_ids(
    session: AsyncSession, category_ids: set[UUID]
) -> set[UUID]:
    if not category_ids:
        return set()
    rows = await session.scalars(
        select(ServiceCategory.id).where(
            ServiceCategory.id.in_(sorted(category_ids)),
            ServiceCategory.deleted_at.is_(None),
            ServiceCategory.published_version_id.is_not(None),
        )
    )
    return set(rows)


async def validate_publish(
    session: AsyncSession, adapter: CollectionAdapter, identity: Any, version: Any
) -> None:
    rules = adapter.rules
    gate = rules.publication_gate
    client_state = None
    if gate == "client_approval":
        subject_attr = adapter.subject_attr
        if subject_attr is None:
            raise RuntimeError(f"{adapter.name} needs a subject_attr for approval")
        client_state = await load_client_approval_publish_state(
            session, subject_attr, version.id
        )
    gate_reason = publication_gate_block_reason(
        gate, version, client_approval_state=client_state
    )
    if gate_reason == "staff_approval_required":
        if gate == "legal_approval":
            raise APIError(
                409,
                "approval_required",
                message=(
                    "An Admin other than the author must approve this legal "
                    "version before publication."
                ),
            )
        if gate == "product_approval":
            raise APIError(
                409,
                "approval_required",
                message=(
                    "A product needs UK approval before it can be published."
                ),
            )
        raise RuntimeError(f"{adapter.name} has an unknown staff approval gate")
    if gate_reason in ("client_approval_required", "client_approval_expired"):
        assert client_state is not None
        error = client_approval_error(client_state)
        assert error is not None
        raise error

    dependency = rules.category_dependency
    if dependency is None:
        return
    category_id = getattr(version, dependency.version_attr)
    if category_id is not None:
        published = await published_category_ids(session, {category_id})
        category_published = category_id in published
    else:
        category_published = False
    if (
        category_dependency_block_reason(
            dependency, version, category_published=category_published
        )
        is not None
    ):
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
