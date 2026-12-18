"""Content summary for the Admin dashboard.

Owns the reviewed-collection list, pipeline buckets, by-collection counts and
the newest non-published review queue. The Admin dashboard composes this model
without knowing content status rules or collection title columns.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, cast
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, case, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.db.models import (
    FAQ,
    FAQVersion,
    LegalPage,
    LegalPageVersion,
    PageSection,
    Project,
    ProjectVersion,
    ProofItem,
    Service,
    ServiceCategory,
    ServiceCategoryVersion,
    ServiceVersion,
    User,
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

REVIEW_QUEUE_LIMIT = 50


class _SummaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardPipeline(_SummaryModel):
    draft: int = Field(ge=0)
    in_review: int = Field(ge=0)
    unpublished_changes: int = Field(ge=0)
    published: int = Field(ge=0)
    total: int = Field(ge=0)


class DashboardCollectionCount(_SummaryModel):
    collection: ReviewedCollection
    total: int = Field(ge=0)
    to_review: int = Field(ge=0)


class DashboardReviewQueueItem(_SummaryModel):
    id: UUID
    title: str
    collection: ReviewedCollection
    status: Literal["draft", "in_review"]
    owner: str | None
    updated_at: datetime


class DashboardReviewQueue(_SummaryModel):
    total: int = Field(ge=0)
    items: list[DashboardReviewQueueItem]


class DashboardContent(_SummaryModel):
    pipeline: DashboardPipeline
    by_collection: list[DashboardCollectionCount]
    review_queue: DashboardReviewQueue


@dataclass(frozen=True)
class _CollectionSpec:
    key: ReviewedCollection
    identity_model: type[Any]
    title_kind: Literal["page_section", "proof_kind", "version"]
    version_model: type[Any] | None = None
    title_column: str | None = None
    fallback_column: str | None = None


COLLECTION_SPECS: tuple[_CollectionSpec, ...] = (
    _CollectionSpec(
        key="page-sections",
        identity_model=PageSection,
        title_kind="page_section",
    ),
    _CollectionSpec(
        key="services",
        identity_model=Service,
        title_kind="version",
        version_model=ServiceVersion,
        title_column="title",
        fallback_column="slug",
    ),
    _CollectionSpec(
        key="service-categories",
        identity_model=ServiceCategory,
        title_kind="version",
        version_model=ServiceCategoryVersion,
        title_column="name",
        fallback_column="slug",
    ),
    _CollectionSpec(
        key="projects",
        identity_model=Project,
        title_kind="version",
        version_model=ProjectVersion,
        title_column="title",
        fallback_column="slug",
    ),
    _CollectionSpec(
        key="proof-items",
        identity_model=ProofItem,
        title_kind="proof_kind",
    ),
    _CollectionSpec(
        key="faqs",
        identity_model=FAQ,
        title_kind="version",
        version_model=FAQVersion,
        title_column="question",
    ),
    _CollectionSpec(
        key="legal-pages",
        identity_model=LegalPage,
        title_kind="version",
        version_model=LegalPageVersion,
        title_column="title",
        fallback_column="page_key",
    ),
)


@dataclass(frozen=True)
class _Counts:
    total: int
    draft: int
    in_review: int
    unpublished_changes: int
    published: int

    @property
    def non_published(self) -> int:
        return self.draft + self.in_review + self.unpublished_changes


def _sum_condition(condition: Any) -> Any:
    return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)


def _non_published_condition(model: Any) -> Any:
    return or_(
        model.published_version_id.is_(None),
        model.draft_version_id.is_distinct_from(model.published_version_id),
    )


async def _content_counts(
    session: AsyncSession,
) -> dict[ReviewedCollection, _Counts]:
    selects = []
    for spec in COLLECTION_SPECS:
        model = spec.identity_model
        draft = and_(
            model.published_version_id.is_(None),
            model.draft_state == "draft",
        )
        in_review = and_(
            model.published_version_id.is_(None),
            model.draft_state == "in_review",
        )
        unpublished_changes = and_(
            model.published_version_id.is_not(None),
            model.draft_version_id.is_distinct_from(model.published_version_id),
        )
        published = and_(
            model.published_version_id.is_not(None),
            model.draft_version_id.is_not_distinct_from(model.published_version_id),
        )
        selects.append(
            select(
                literal(spec.key).label("collection"),
                func.count(model.id).label("total"),
                _sum_condition(draft).label("draft"),
                _sum_condition(in_review).label("in_review"),
                _sum_condition(unpublished_changes).label("unpublished_changes"),
                _sum_condition(published).label("published"),
            ).where(model.deleted_at.is_(None))
        )
    union = union_all(*selects).subquery()
    rows = (await session.execute(select(union))).all()
    by_collection: dict[ReviewedCollection, _Counts] = {
        spec.key: _Counts(0, 0, 0, 0, 0) for spec in COLLECTION_SPECS
    }
    for row in rows:
        key = cast(ReviewedCollection, row.collection)
        by_collection[key] = _Counts(
            total=int(row.total),
            draft=int(row.draft),
            in_review=int(row.in_review),
            unpublished_changes=int(row.unpublished_changes),
            published=int(row.published),
        )
    return by_collection


async def _review_queue_items(
    session: AsyncSession,
) -> list[DashboardReviewQueueItem]:
    candidates: list[DashboardReviewQueueItem] = []
    for spec in COLLECTION_SPECS:
        model = spec.identity_model
        if spec.title_kind in {"page_section", "proof_kind"}:
            raw_title = (
                model.section_key
                if spec.title_kind == "page_section"
                else model.kind
            )
            query = select(
                model.id,
                raw_title.label("raw_title"),
                model.draft_state,
                User.name.label("owner"),
                model.updated_at,
            )
        else:
            version_model = cast(type[Any], spec.version_model)
            title_column = cast(str, spec.title_column)
            draft_version = aliased(version_model)
            published_version = aliased(version_model)
            draft_title = getattr(draft_version, title_column)
            published_title = getattr(published_version, title_column)
            # Versionless identities still appear in the non-published queue.
            # Use the identity key where one exists (services, categories and
            # projects: slug; legal-pages: page_key); a versionless FAQ has no
            # non-version identifier and falls back to an empty title.
            if spec.fallback_column is not None:
                raw_title = func.coalesce(
                    draft_title,
                    published_title,
                    getattr(model, spec.fallback_column),
                )
            else:
                raw_title = func.coalesce(draft_title, published_title)
            query = (
                select(
                    model.id,
                    raw_title.label("raw_title"),
                    model.draft_state,
                    User.name.label("owner"),
                    model.updated_at,
                )
                .outerjoin(draft_version, model.draft_version_id == draft_version.id)
                .outerjoin(
                    published_version,
                    model.published_version_id == published_version.id,
                )
            )
        query = (
            query.outerjoin(User, User.id == model.updated_by_user_id)
            .where(
                model.deleted_at.is_(None),
                _non_published_condition(model),
            )
            .order_by(model.updated_at.desc(), model.id.desc())
            .limit(REVIEW_QUEUE_LIMIT)
        )
        rows = (await session.execute(query)).all()
        for row in rows:
            title = row.raw_title if row.raw_title is not None else ""
            candidates.append(
                DashboardReviewQueueItem(
                    id=row.id,
                    title=title,
                    collection=spec.key,
                    status=cast(Literal["draft", "in_review"], row.draft_state),
                    owner=row.owner,
                    updated_at=row.updated_at,
                )
            )
    candidates.sort(
        key=lambda item: (item.updated_at, str(item.id)),
        reverse=True,
    )
    return candidates[:REVIEW_QUEUE_LIMIT]


async def get_content_summary(session: AsyncSession) -> DashboardContent:
    counts = await _content_counts(session)
    pipeline = DashboardPipeline(
        draft=sum(count.draft for count in counts.values()),
        in_review=sum(count.in_review for count in counts.values()),
        unpublished_changes=sum(
            count.unpublished_changes for count in counts.values()
        ),
        published=sum(count.published for count in counts.values()),
        total=sum(count.total for count in counts.values()),
    )
    by_collection = [
        DashboardCollectionCount(
            collection=spec.key,
            total=counts[spec.key].total,
            to_review=counts[spec.key].non_published,
        )
        for spec in COLLECTION_SPECS
    ]
    items = await _review_queue_items(session)
    non_published_total = (
        pipeline.draft + pipeline.in_review + pipeline.unpublished_changes
    )
    return DashboardContent(
        pipeline=pipeline,
        by_collection=by_collection,
        review_queue=DashboardReviewQueue(
            total=non_published_total,
            items=items,
        ),
    )
