"""The four fixed Legal pages, each requiring a different Admin approver."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, case, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LegalPage, LegalPageVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    ReviewQueueSpec,
    _as_date,
    _invalid_stored,
    _needle,
)
from app.features.content.schemas import Collection, LegalPageData


class LegalPageAdapter(BaseAdapter):
    name: Collection = "legal-pages"
    entity_type = "legal_pages"
    fixed = True
    ordered = False
    identity_model = LegalPage
    version_model = LegalPageVersion
    version_identity_attr = "legal_page_id"
    subject_attr = None
    payload_model = LegalPageData
    rules = CollectionRules(publication_gate="legal_approval")
    review_queue = ReviewQueueSpec(
        title_kind="version",
        title_column="title",
        fallback_column="page_key",
    )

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
