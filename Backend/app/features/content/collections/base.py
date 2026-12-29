"""Collection declarations and adapter seam for admin content.

Each collection declares its identity/version models, payload model, review
summary fields and explicit rules. One generic content workflow in
``app.features.content.invariants`` owns the shared category, Media,
publication and delete invariants, so a new collection cannot inherit a silent
no-op validation rule.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.contracts import UserSummary
from app.core.errors import APIError
from app.features.content.publication import (
    gate_requires_staff_approval,
    staff_version_approval,
)
from app.features.content.schemas import (
    AdminContentModel,
    Collection,
    ContentStatus,
    StaffApproval,
)

ReviewedCollection = Literal[
    "page-sections",
    "services",
    "service-categories",
    "projects",
    "proof-items",
    "faqs",
    "legal-pages",
]

ReviewTitleKind = Literal["page_section", "proof_kind", "version"]
PublicationGate = Literal[
    "client_approval", "legal_approval", "product_approval"
]


@dataclass(frozen=True)
class CategoryDependency:
    """A collection payload/version points at a Service category."""

    payload_field: str
    version_attr: str
    field_error: str
    choose_error: str
    publish_error: str
    required: bool = True


@dataclass(frozen=True)
class MediaReference:
    """One collection-owned Media-reference declaration.

    The same declaration feeds admin draft validation (when
    ``live_public_on_draft`` is true), the Media deletion/repair reference map,
    public hydration and the guard-table parity test.
    """

    name: str
    payload_path: tuple[str, ...]
    guard_table: str
    reference_query: Callable[[UUID], Select]
    many: bool = False
    item_field: str = "media_id"
    live_public_on_draft: bool = False
    version_attr: str | None = None
    stored_payload_path: tuple[str, ...] | None = None


@dataclass(frozen=True)
class PayloadIdentityRule:
    """A nested payload discriminator that must match its content identity."""

    identity_attr: str
    payload_path: tuple[str, ...]
    field: str
    draft_message: str
    stored_message: str
    stored_payload_path: tuple[str, ...] | None = None


@dataclass(frozen=True)
class CollectionRules:
    """Explicit collection behaviour consumed by the generic content workflow."""

    category_dependency: CategoryDependency | None = None
    media_references: tuple[MediaReference, ...] = ()
    payload_identity: tuple[PayloadIdentityRule, ...] = ()
    publication_gate: PublicationGate | None = None
    blocks_on_category_references: bool = False


@dataclass(frozen=True)
class ReviewQueueSpec:
    """How a reviewed collection contributes a title to the Admin summary."""

    title_kind: ReviewTitleKind
    title_column: str | None = None
    fallback_column: str | None = None


@dataclass(frozen=True)
class ListOrder:
    """Declared admin list order and its keyset cursor key.

    ``expressions`` are the non-id ORDER BY expressions, ``value_types`` the
    matching cursor scalar types and ``id_column`` the final tie-breaker.
    ``key_from_row`` reads those non-id values from an identity row.
    """

    name: str
    expressions: tuple[Any, ...]
    value_types: tuple[type[Any], ...]
    id_column: Any
    key_from_row: Callable[[Any], tuple[Any, ...]]

    def __post_init__(self) -> None:
        if len(self.expressions) != len(self.value_types):
            raise ValueError(
                "List order expressions and cursor value types must align."
            )

    @property
    def order_by(self) -> tuple[Any, ...]:
        return (*self.expressions, self.id_column)

    def row_values(self, row: Any) -> tuple[Any, ...]:
        values = self.key_from_row(row)
        if len(values) != len(self.expressions):
            raise ValueError("List order key reader returned the wrong arity.")
        return values

    def after(self, values: tuple[Any, ...], item_id: UUID) -> Any:
        if len(values) != len(self.expressions):
            raise ValueError("List order cursor key has the wrong arity.")
        if self.expressions:
            return tuple_(*self.order_by) > (*values, item_id)
        return self.id_column > item_id


class CollectionAdapter(Protocol):
    """The collection-specific facts and mapping hooks behind content workflow."""

    name: Collection
    entity_type: str
    fixed: bool
    ordered: bool
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str
    rules: CollectionRules

    @property
    def subject_attr(self) -> str | None: ...

    @property
    def requires_staff_approval(self) -> bool: ...

    def draft_author_id(self, version: Any) -> UUID | None: ...

    def staff_approval_fields(
        self, version: Any
    ) -> tuple[UUID, datetime] | None: ...

    def staff_approval(
        self, version: Any, users: dict[UUID, UserSummary]
    ) -> StaffApproval | None: ...

    @property
    def payload_model(self) -> type[AdminContentModel]: ...

    @property
    def review_queue(self) -> ReviewQueueSpec | None: ...

    def identity_key(self, identity: Any) -> str | None: ...

    @property
    def list_order(self) -> ListOrder: ...

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select: ...

    def apply_search(self, query: Select, q: str) -> Select: ...

    def apply_category(self, query: Select, category_id: UUID) -> Select: ...

    def apply_kind(self, query: Select, kind: str) -> Select: ...

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Any: ...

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

    async def validate_versions(
        self,
        session: AsyncSession,
        entries: list[tuple[Any, Any]],
    ) -> dict[UUID, BaseModel | APIError]: ...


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


def _invalid_stored(exc: Exception) -> APIError:
    return APIError(
        409,
        "invalid_state",
        message="The stored content version is invalid and cannot be published.",
    )


class BaseAdapter:
    """Shared query helpers; every concrete collection declares its own facts."""

    name: Collection
    entity_type: str
    fixed: bool
    ordered: bool
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str
    subject_attr: str | None
    payload_model: type[AdminContentModel]
    rules: CollectionRules
    review_queue: ReviewQueueSpec | None
    draft_author_attr = "created_by_user_id"

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        required = (
            "name",
            "entity_type",
            "fixed",
            "ordered",
            "identity_model",
            "version_model",
            "version_identity_attr",
            "subject_attr",
            "payload_model",
            "rules",
            "review_queue",
        )
        missing = [attr for attr in required if attr not in cls.__dict__]
        if missing:
            raise TypeError(
                f"{cls.__name__} must declare: {', '.join(missing)}"
            )

    def identity_key(self, identity: Any) -> str | None:
        return None

    @property
    def requires_staff_approval(self) -> bool:
        return gate_requires_staff_approval(self.rules.publication_gate)

    def draft_author_id(self, version: Any) -> UUID | None:
        value = getattr(version, self.draft_author_attr, None)
        return value if isinstance(value, UUID) else None

    def staff_approval_fields(
        self, version: Any
    ) -> tuple[UUID, datetime] | None:
        return staff_version_approval(self.rules.publication_gate, version)

    def staff_approval(
        self, version: Any, users: dict[UUID, UserSummary]
    ) -> StaffApproval | None:
        fields = self.staff_approval_fields(version)
        if fields is None:
            return None
        approver_id, approved_at = fields
        approver = users.get(approver_id)
        if approver is None:
            return None
        return StaffApproval(approved_by=approver, approved_at=approved_at)

    @property
    def list_order(self) -> ListOrder:
        model = self.identity_model
        if self.ordered:
            return ListOrder(
                name=self.name,
                expressions=(model.published_sort_order,),
                value_types=(int,),
                id_column=model.id,
                key_from_row=lambda row: (row.published_sort_order,),
            )
        return ListOrder(
            name=self.name,
            expressions=(),
            value_types=(),
            id_column=model.id,
            key_from_row=lambda row: (),
        )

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

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Any:
        raise APIError(
            422,
            "validation_error",
            fields={
                "collection": (
                    f"{self.name} records are fixed and cannot be created."
                )
            },
        )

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

    async def validate_versions(
        self,
        session: AsyncSession,
        entries: list[tuple[Any, Any]],
    ) -> dict[UUID, BaseModel | APIError]:
        results: dict[UUID, BaseModel | APIError] = {}
        for identity, version in entries:
            try:
                results[version.id] = await self.validate_version(
                    session, identity, version
                )
            except APIError as exc:
                if exc.status_code != 409 or exc.code != "invalid_state":
                    raise
                results[version.id] = exc
        return results
