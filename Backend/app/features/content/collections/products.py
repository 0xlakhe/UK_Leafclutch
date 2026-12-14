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
    Product,
    ProductVersion,
)
from app.features.content.collections.base import (
    BaseAdapter,
    _as_uuid_or_none,
    _invalid_stored,
    _needle,
    _require_data,
    _require_live_public_media,
)
from app.features.content.schemas import (
    Collection,
    ProductData,
)


class ProductAdapter(BaseAdapter):
    """Placeholder-only products behind the PRD SV-2 UK approval gate."""

    name: Collection = "products"
    entity_type = "products"
    ordered = True
    identity_model = Product
    version_model = ProductVersion
    version_identity_attr = "product_id"

    def identity_key(self, identity: Product) -> str | None:
        return identity.slug

    def prepare_payload(self, identity: Product | None, data: Any) -> dict[str, Any]:
        _require_data(data, ProductData, self.name)
        assert isinstance(data, ProductData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Product:
        return Product(slug=slug or "", created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Product | None,
        payload: dict[str, Any],
    ) -> None:
        cover_media_id = payload.get("cover_media_id")
        if cover_media_id is not None:
            await _require_live_public_media(
                session,
                [{"media_id": cover_media_id}],
                field="data.cover_media_id",
            )

    def build_version(
        self,
        identity: Product,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ProductVersion:
        return ProductVersion(
            product_id=identity.id,
            version_number=version_number,
            cover_media_id=_as_uuid_or_none(payload.get("cover_media_id")),
            name=payload["name"],
            summary=payload["summary"],
            description=payload.get("description"),
            approved_for_uk=False,
            created_by_user_id=actor_id,
        )

    def build_approved_version(
        self,
        identity: Product,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: ProductVersion,
    ) -> ProductVersion:
        from datetime import UTC, datetime

        return ProductVersion(
            product_id=identity.id,
            version_number=version_number,
            cover_media_id=_as_uuid_or_none(payload.get("cover_media_id")),
            name=payload["name"],
            summary=payload["summary"],
            description=payload.get("description"),
            approved_for_uk=True,
            approved_by_user_id=actor_id,
            approved_at=datetime.now(UTC),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: Product, version: ProductVersion
    ) -> ProductData:
        try:
            return ProductData(
                collection="products",
                name=version.name,
                summary=version.summary,
                description=version.description,
                cover_media_id=version.cover_media_id,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(ProductVersion.id).where(
            or_(
                func.lower(ProductVersion.name).like(needle, escape="\\"),
                func.lower(ProductVersion.summary).like(needle, escape="\\"),
                func.lower(
                    func.coalesce(ProductVersion.description, "")
                ).like(needle, escape="\\"),
            )
        )
        return query.where(
            or_(
                func.lower(Product.slug).like(needle, escape="\\"),
                Product.draft_version_id.in_(matching),
                Product.published_version_id.in_(matching),
            )
        )

    async def validate_publish(
        self, session: AsyncSession, identity: Product, version: ProductVersion
    ) -> None:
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
