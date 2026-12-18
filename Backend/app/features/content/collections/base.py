"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Each collection adds an
adapter without changing the router or the publish workflow.

The adapter is the only place that knows a collection's payload shape or its
identity columns. The content workflow works through this seam.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    Media,
)
from app.features.content.schemas import (
    Collection,
    ContentStatus,
)


class CollectionAdapter(Protocol):
    """The behaviour a collection supplies to the generic admin workflow."""

    name: Collection
    entity_type: str
    fixed: bool
    ordered: bool
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str
    subject_attr: str | None

    def identity_key(self, identity: Any) -> str | None: ...

    def list_order(self) -> tuple[Any, ...]: ...

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select: ...

    def apply_search(self, query: Select, q: str) -> Select: ...

    def apply_category(self, query: Select, category_id: UUID) -> Select: ...

    def apply_kind(self, query: Select, kind: str) -> Select: ...

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]: ...

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Any: ...

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Any,
        payload: dict[str, Any],
    ) -> None: ...

    def build_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> Any: ...

    def build_version_rows(
        self,
        identity: Any,
        version: Any,
        payload: dict[str, Any],
    ) -> list[Any]: ...

    def build_approved_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: Any,
    ) -> Any: ...

    async def validate_version(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> BaseModel: ...

    async def version_data(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> dict[str, Any]: ...

    async def validate_publish(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> None: ...

    async def check_unpublish(
        self, session: AsyncSession, identity: Any
    ) -> None: ...

    async def check_delete(
        self, session: AsyncSession, identity: Any
    ) -> None: ...


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _needle(value: str) -> str:
    return f"%{_escape_like(value.strip().lower())}%"


def _as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _as_uuid_or_none(value: Any) -> UUID | None:
    return None if value is None else _as_uuid(value)


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


T = TypeVar("T", bound=BaseModel)


def _require_data(data: Any, model: type[T], collection: str) -> T:
    if not isinstance(data, model) or getattr(data, "collection", None) != collection:
        raise APIError(
            422,
            "validation_error",
            fields={"data.collection": "The data collection must match the path."},
        )
    return data


def _invalid_stored(exc: ValidationError) -> APIError:
    return APIError(
        409,
        "invalid_state",
        message="The stored content version is invalid and cannot be published.",
    )


class BaseAdapter:
    """Defaults shared by the mutable collections and the fixed singletons."""

    name: Collection
    entity_type: str
    fixed = False
    ordered = False
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str
    subject_attr: str | None = None

    def identity_key(self, identity: Any) -> str | None:
        return None

    def list_order(self) -> tuple[Any, ...]:
        model = self.identity_model
        if self.ordered:
            return (model.published_sort_order, model.id)
        return (model.id,)

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select:
        model = self.identity_model
        if status == "in_review":
            return query.where(model.draft_state == "in_review")
        if status == "draft":
            return query.where(model.draft_state == "draft")
        if status == "published":
            return query.where(model.published_version_id.is_not(None))
        return query.where(model.published_version_id.is_(None))

    def apply_search(self, query: Select, q: str) -> Select:
        return query

    def apply_category(self, query: Select, category_id: UUID) -> Select:
        return query

    def apply_kind(self, query: Select, kind: str) -> Select:
        return query

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]:
        raise NotImplementedError

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Any:
        raise APIError(
            422,
            "validation_error",
            message="This collection cannot create records.",
        )

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Any,
        payload: dict[str, Any],
    ) -> None:
        return None

    def build_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> Any:
        raise NotImplementedError

    def build_version_rows(
        self,
        identity: Any,
        version: Any,
        payload: dict[str, Any],
    ) -> list[Any]:
        return []

    def build_approved_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: Any,
    ) -> Any:
        raise APIError(409, "invalid_state")

    async def validate_version(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> BaseModel:
        raise NotImplementedError

    async def version_data(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> dict[str, Any]:
        payload = await self.validate_version(session, identity, version)
        return payload.model_dump(mode="json")

    async def validate_publish(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> None:
        return None

    async def check_unpublish(
        self, session: AsyncSession, identity: Any
    ) -> None:
        return None

    async def check_delete(
        self, session: AsyncSession, identity: Any
    ) -> None:
        return None


async def _live_public_media_ids(
    session: AsyncSession, media_ids: set[UUID]
) -> set[UUID]:
    if not media_ids:
        return set()
    rows = (
        await session.execute(
            select(Media.id, Media.visibility, Media.deleted_at).where(
                Media.id.in_(media_ids)
            )
        )
    ).all()
    return {
        row.id
        for row in rows
        if row.visibility == "public" and row.deleted_at is None
    }


async def _require_live_public_media(
    session: AsyncSession,
    media: list[dict[str, Any]],
    *,
    field: str,
) -> None:
    media_ids = {_as_uuid(item["media_id"]) for item in media}
    if await _live_public_media_ids(session, media_ids) != media_ids:
        raise APIError(
            422,
            "validation_error",
            fields={field: "Choose live public media for this content."},
        )
