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
from sqlalchemy import Select, case, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    LegalPage,
    LegalPageVersion,
)
from app.features.content.collections.base import (
    BaseAdapter,
    _as_date,
    _invalid_stored,
    _needle,
    _require_data,
)
from app.features.content.schemas import (
    Collection,
    LegalPageData,
)


class LegalPageAdapter(BaseAdapter):
    name: Collection = "legal-pages"
    entity_type = "legal_pages"
    fixed = True
    ordered = False
    identity_model = LegalPage
    version_model = LegalPageVersion
    version_identity_attr = "legal_page_id"

    def identity_key(self, identity: LegalPage) -> str:
        return identity.page_key

    def list_order(self) -> tuple[Any, ...]:
        order = case(
            (LegalPage.page_key == "privacy", 0),
            (LegalPage.page_key == "cookies", 1),
            (LegalPage.page_key == "terms", 2),
            (LegalPage.page_key == "accessibility", 3),
            else_=4,
        )
        return (order, LegalPage.id)

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        return query.where(
            or_(
                func.lower(LegalPage.page_key).like(needle, escape="\\"),
                func.lower(LegalPage.slug).like(needle, escape="\\"),
            )
        )

    def prepare_payload(self, identity: LegalPage, data: Any) -> dict[str, Any]:
        _require_data(data, LegalPageData, self.name)
        assert isinstance(data, LegalPageData)
        return data.model_dump(mode="json")

    def build_version(
        self,
        identity: LegalPage,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> LegalPageVersion:
        return LegalPageVersion(
            legal_page_id=identity.id,
            version_number=version_number,
            title=payload["title"],
            body=payload["body"],
            effective_on=_as_date(payload["effective_on"]),
            author_id=actor_id,
            created_by_user_id=actor_id,
        )

    def build_approved_version(
        self,
        identity: LegalPage,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: LegalPageVersion,
    ) -> LegalPageVersion:
        from datetime import UTC, datetime

        return LegalPageVersion(
            legal_page_id=identity.id,
            version_number=version_number,
            title=payload["title"],
            body=payload["body"],
            effective_on=_as_date(payload["effective_on"]),
            author_id=source.author_id,
            approver_id=actor_id,
            approved_at=datetime.now(UTC),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: LegalPage, version: LegalPageVersion
    ) -> LegalPageData:
        try:
            return LegalPageData(
                collection="legal-pages",
                title=version.title,
                body=version.body,
                effective_on=version.effective_on,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    async def validate_publish(
        self, session: AsyncSession, identity: LegalPage, version: LegalPageVersion
    ) -> None:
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
