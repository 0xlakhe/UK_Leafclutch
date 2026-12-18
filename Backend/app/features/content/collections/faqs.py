"""FAQs: ordered question and answer records."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FAQ, FAQVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    ReviewQueueSpec,
    _invalid_stored,
    _needle,
)
from app.features.content.schemas import Collection, FaqData


class FaqAdapter(BaseAdapter):
    name: Collection = "faqs"
    entity_type = "faqs"
    fixed = False
    ordered = True
    identity_model = FAQ
    version_model = FAQVersion
    version_identity_attr = "faq_id"
    subject_attr = None
    payload_model = FaqData
    rules = CollectionRules()
    review_queue = ReviewQueueSpec(
        title_kind="version",
        title_column="question",
    )

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> FAQ:
        return FAQ(created_by_user_id=actor_id)

    def build_version(
        self,
        identity: FAQ,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> FAQVersion:
        return FAQVersion(
            faq_id=identity.id,
            version_number=version_number,
            question=payload["question"],
            answer=payload["answer"],
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: FAQ, version: FAQVersion
    ) -> FaqData:
        try:
            return FaqData(
                collection="faqs",
                question=version.question,
                answer=version.answer,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(FAQVersion.id).where(
            or_(
                func.lower(FAQVersion.question).like(needle, escape="\\"),
                func.lower(FAQVersion.answer).like(needle, escape="\\"),
            )
        )
        return query.where(
            or_(
                FAQ.draft_version_id.in_(matching),
                FAQ.published_version_id.in_(matching),
            )
        )
