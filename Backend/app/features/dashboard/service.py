"""Admin dashboard summary queries.

The content counts use one ``UNION ALL`` aggregate over the seven reviewed
collections. The review queue runs one joined query per collection with a
``LIMIT 50`` and merges the results to the newest 50 across all collections.
Approvals, media, enquiries, staff counts, pending invites, activity and
recent activity each use one query. Admin-only queries are executed only for
an Admin; an Editor receives null Admin blocks without those queries running.

Nothing here returns enquiry contents or contacts, media storage keys or
URLs, or audit changes, IP addresses or user agents. Query results are never
logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal, cast

from sqlalchemy import and_, case, distinct, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.time import utc_now
from app.db.models import (
    FAQ,
    Approval,
    AuditLog,
    Enquiry,
    FAQVersion,
    Invite,
    LegalPage,
    LegalPageVersion,
    Media,
    PageSection,
    Project,
    ProjectVersion,
    ProofItem,
    ProofItemVersion,
    Service,
    ServiceCategory,
    ServiceCategoryVersion,
    ServiceVersion,
    User,
)
from app.features.approvals.policy import london_today
from app.features.audit.service import audit_cutoff
from app.features.dashboard.schemas import (
    DashboardActivity,
    DashboardApprovals,
    DashboardContent,
    DashboardEnquiries,
    DashboardExpiringApproval,
    DashboardMedia,
    DashboardPendingInvite,
    DashboardPipeline,
    DashboardRecentActivity,
    DashboardReviewQueue,
    DashboardReviewQueueItem,
    DashboardSectionRow,
    DashboardStaff,
    DashboardSummary,
)

REVIEW_QUEUE_LIMIT = 50
RECENT_ACTIVITY_LIMIT = 5
EXPIRING_WINDOW_DAYS = 14

PAGE_SECTION_LABELS: dict[str, str] = {
    "hero": "Hero",
    "proof_figures": "Proof figures",
    "services": "Services",
    "not_sure": "Not sure",
    "featured_work": "Featured work",
    "how_we_work": "How we work",
    "about": "About",
    "testimonials": "Testimonials",
    "faqs": "FAQs",
    "contact": "Contact",
}

PROOF_KIND_LABELS: dict[str, str] = {
    "figure": "Figure",
    "testimonial": "Testimonial",
    "logo": "Logo",
}

_ReviewedCollection = Literal[
    "page-sections",
    "services",
    "service-categories",
    "projects",
    "proof-items",
    "faqs",
    "legal-pages",
]


@dataclass(frozen=True)
class _CollectionSpec:
    key: _ReviewedCollection
    identity_model: Any
    section: str
    href: str
    title_kind: Literal["page_section", "proof_kind", "version"]
    version_model: Any | None = None
    title_column: str | None = None
    fallback_column: str | None = None


@dataclass(frozen=True)
class _SectionGroup:
    id: str
    label: str
    section: str
    href: str
    collections: tuple[_ReviewedCollection, ...]


COLLECTION_SPECS: tuple[_CollectionSpec, ...] = (
    _CollectionSpec(
        key="page-sections",
        identity_model=PageSection,
        section="Page section",
        href="/sections",
        title_kind="page_section",
    ),
    _CollectionSpec(
        key="services",
        identity_model=Service,
        section="Service",
        href="/services",
        title_kind="version",
        version_model=ServiceVersion,
        title_column="title",
        fallback_column="slug",
    ),
    _CollectionSpec(
        key="service-categories",
        identity_model=ServiceCategory,
        section="Service",
        href="/services",
        title_kind="version",
        version_model=ServiceCategoryVersion,
        title_column="name",
        fallback_column="slug",
    ),
    _CollectionSpec(
        key="projects",
        identity_model=Project,
        section="Project",
        href="/projects",
        title_kind="version",
        version_model=ProjectVersion,
        title_column="title",
        fallback_column="slug",
    ),
    _CollectionSpec(
        key="proof-items",
        identity_model=ProofItem,
        section="Proof item",
        href="/proof-items",
        title_kind="proof_kind",
    ),
    _CollectionSpec(
        key="faqs",
        identity_model=FAQ,
        section="FAQ",
        href="/faqs",
        title_kind="version",
        version_model=FAQVersion,
        title_column="question",
    ),
    _CollectionSpec(
        key="legal-pages",
        identity_model=LegalPage,
        section="Legal page",
        href="/legal-pages",
        title_kind="version",
        version_model=LegalPageVersion,
        title_column="title",
        fallback_column="page_key",
    ),
)

SECTION_GROUPS: tuple[_SectionGroup, ...] = (
    _SectionGroup(
        id="sections",
        label="Page sections",
        section="Page section",
        href="/sections",
        collections=("page-sections",),
    ),
    _SectionGroup(
        id="services",
        label="Services",
        section="Service",
        href="/services",
        collections=("services", "service-categories"),
    ),
    _SectionGroup(
        id="projects",
        label="Projects",
        section="Project",
        href="/projects",
        collections=("projects",),
    ),
    _SectionGroup(
        id="proof-items",
        label="Proof items",
        section="Proof item",
        href="/proof-items",
        collections=("proof-items",),
    ),
    _SectionGroup(
        id="faqs",
        label="FAQs",
        section="FAQ",
        href="/faqs",
        collections=("faqs",),
    ),
    _SectionGroup(
        id="legal-pages",
        label="Legal pages",
        section="Legal page",
        href="/legal-pages",
        collections=("legal-pages",),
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
) -> dict[_ReviewedCollection, _Counts]:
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
    by_collection: dict[_ReviewedCollection, _Counts] = {
        spec.key: _Counts(0, 0, 0, 0, 0) for spec in COLLECTION_SPECS
    }
    for row in rows:
        key = cast(_ReviewedCollection, row.collection)
        by_collection[key] = _Counts(
            total=int(row.total or 0),
            draft=int(row.draft or 0),
            in_review=int(row.in_review or 0),
            unpublished_changes=int(row.unpublished_changes or 0),
            published=int(row.published or 0),
        )
    return by_collection


async def _review_queue_items(
    session: AsyncSession,
) -> list[DashboardReviewQueueItem]:
    candidates: list[dict[str, Any]] = []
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
            raw = row.raw_title
            if spec.title_kind == "page_section":
                title = PAGE_SECTION_LABELS.get(raw, raw)
            elif spec.title_kind == "proof_kind":
                title = PROOF_KIND_LABELS.get(raw, raw)
            else:
                title = raw if raw is not None else ""
            candidates.append(
                {
                    "id": row.id,
                    "title": title,
                    "collection": spec.key,
                    "href": spec.href,
                    "status": row.draft_state,
                    "section": spec.section,
                    "owner": row.owner,
                    "updated_at": row.updated_at,
                }
            )
    candidates.sort(
        key=lambda item: (item["updated_at"], str(item["id"])),
        reverse=True,
    )
    return [
        DashboardReviewQueueItem(
            id=item["id"],
            title=item["title"],
            collection=cast(_ReviewedCollection, item["collection"]),
            href=item["href"],
            status=cast(Literal["draft", "in_review"], item["status"]),
            section=item["section"],
            owner=item["owner"],
            updated_at=item["updated_at"],
        )
        for item in candidates[:REVIEW_QUEUE_LIMIT]
    ]


async def _content_section(session: AsyncSession) -> DashboardContent:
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
    by_section = [
        DashboardSectionRow(
            id=group.id,
            label=group.label,
            section=group.section,
            href=group.href,
            total=sum(counts[key].total for key in group.collections),
            to_review=sum(
                counts[key].non_published for key in group.collections
            ),
        )
        for group in SECTION_GROUPS
    ]
    items = await _review_queue_items(session)
    non_published_total = (
        pipeline.draft + pipeline.in_review + pipeline.unpublished_changes
    )
    return DashboardContent(
        pipeline=pipeline,
        by_section=by_section,
        review_queue=DashboardReviewQueue(
            total=non_published_total,
            items=items,
        ),
    )


async def _approvals_section(
    session: AsyncSession, today: date
) -> DashboardApprovals:
    rows = (
        await session.execute(
            select(
                Approval.id,
                Approval.project_version_id,
                Approval.proof_item_version_id,
                Approval.expires_on,
                ProjectVersion.title.label("project_title"),
                ProjectVersion.project_id.label("project_id"),
                ProofItemVersion.proof_item_id.label("proof_item_id"),
                ProofItem.kind.label("proof_kind"),
            )
            .outerjoin(
                ProjectVersion,
                Approval.project_version_id == ProjectVersion.id,
            )
            .outerjoin(
                ProofItemVersion,
                Approval.proof_item_version_id == ProofItemVersion.id,
            )
            .outerjoin(
                ProofItem,
                ProofItem.id == ProofItemVersion.proof_item_id,
            )
            .where(
                Approval.revoked_at.is_(None),
                Approval.approved_on <= today,
                or_(
                    Approval.expires_on.is_(None),
                    Approval.expires_on >= today,
                ),
            )
        )
    ).all()
    expiries = [row.expires_on for row in rows if row.expires_on is not None]
    next_expiry = min(expiries) if expiries else None
    expiring_limit = today + timedelta(days=EXPIRING_WINDOW_DAYS)
    expiring_rows = [
        row
        for row in rows
        if row.expires_on is not None
        and today <= row.expires_on <= expiring_limit
    ]
    expiring_rows.sort(
        key=lambda row: (
            (row.expires_on - today).days,
            str(row.id),
        )
    )
    expiring: list[DashboardExpiringApproval] = []
    for row in expiring_rows:
        if row.project_version_id is not None:
            record_title = row.project_title
            record_kind: Literal["Project approval", "Proof approval"] = (
                "Project approval"
            )
            href = f"/projects/{row.project_id}"
        else:
            record_title = PROOF_KIND_LABELS.get(row.proof_kind, row.proof_kind)
            record_kind = "Proof approval"
            href = f"/proof-items/{row.proof_item_id}"
        assert row.expires_on is not None
        expiring.append(
            DashboardExpiringApproval(
                id=row.id,
                record_title=record_title,
                record_kind=record_kind,
                href=href,
                expires_on=row.expires_on,
                days_left=(row.expires_on - today).days,
            )
        )
    return DashboardApprovals(
        active=len(rows),
        next_expiry=next_expiry,
        expiring=expiring,
    )


async def _media_section(session: AsyncSession) -> DashboardMedia:
    row = (
        await session.execute(
            select(
                func.count(Media.id).label("total"),
                func.count(Media.id)
                .filter(Media.visibility == "private")
                .label("private"),
            ).where(Media.deleted_at.is_(None))
        )
    ).one()
    return DashboardMedia(
        total=int(row.total or 0),
        private=int(row.private or 0),
    )


async def _enquiries_section(
    session: AsyncSession, now: datetime
) -> DashboardEnquiries:
    row = (
        await session.execute(
            select(
                func.count(Enquiry.id)
                .filter(Enquiry.status == "New")
                .label("new"),
                func.count(Enquiry.id)
                .filter(Enquiry.status == "In progress")
                .label("in_progress"),
                func.count(Enquiry.id)
                .filter(Enquiry.status == "Closed")
                .label("closed"),
                func.min(Enquiry.created_at)
                .filter(Enquiry.status == "New")
                .label("oldest_new"),
            )
        )
    ).one()
    new = int(row.new or 0)
    in_progress = int(row.in_progress or 0)
    closed = int(row.closed or 0)
    oldest_new = row.oldest_new
    return DashboardEnquiries(
        total=new + in_progress + closed,
        new=new,
        in_progress=in_progress,
        closed=closed,
        oldest_unanswered_days=(
            (now - oldest_new).days if oldest_new is not None else None
        ),
    )


async def _staff_section(session: AsyncSession, now: datetime) -> DashboardStaff:
    counts = (
        await session.execute(
            select(
                func.count(User.id)
                .filter(User.disabled_at.is_(None))
                .label("active"),
                func.count(User.id)
                .filter(
                    and_(
                        User.disabled_at.is_(None),
                        User.mfa_enrolled_at.is_not(None),
                    )
                )
                .label("mfa_enrolled"),
            )
        )
    ).one()
    invites = (
        await session.scalars(
            select(Invite)
            .where(
                Invite.accepted_at.is_(None),
                Invite.revoked_at.is_(None),
                Invite.expires_at > now,
            )
            .order_by(Invite.created_at.desc(), Invite.id.desc())
        )
    ).all()
    return DashboardStaff(
        active=int(counts.active or 0),
        mfa_enrolled=int(counts.mfa_enrolled or 0),
        pending_invites=[
            DashboardPendingInvite(
                id=invite.id,
                name=invite.name,
                email=invite.email,
                role=cast(Literal["Admin", "Editor"], invite.role),
                expires_at=invite.expires_at,
            )
            for invite in invites
        ],
    )


async def _activity_section(
    session: AsyncSession, *, now: datetime, window_days: int
) -> DashboardActivity:
    window_start = now - timedelta(days=window_days)
    row = (
        await session.execute(
            select(
                func.count(AuditLog.id)
                .filter(
                    AuditLog.action.in_(("content.publish", "content.rollback"))
                )
                .label("publishes"),
                func.count(AuditLog.id)
                .filter(AuditLog.action.in_(("content.create", "content.draft")))
                .label("edits"),
                func.count(distinct(AuditLog.actor_user_id))
                .filter(AuditLog.action.like("content.%"))
                .label("contributors"),
                func.max(AuditLog.created_at)
                .filter(AuditLog.action.like("content.%"))
                .label("last_change_at"),
            ).where(
                AuditLog.created_at >= window_start,
                AuditLog.created_at <= now,
            )
        )
    ).one()
    return DashboardActivity(
        publishes=int(row.publishes or 0),
        edits=int(row.edits or 0),
        contributors=int(row.contributors or 0),
        last_change_at=row.last_change_at,
    )


async def _recent_activity(
    session: AsyncSession, now: datetime
) -> list[DashboardRecentActivity]:
    rows = (
        await session.execute(
            select(
                AuditLog.id,
                AuditLog.summary,
                User.name,
                AuditLog.created_at,
            )
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(AuditLog.created_at >= audit_cutoff(now))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(RECENT_ACTIVITY_LIMIT)
        )
    ).all()
    return [
        DashboardRecentActivity(
            id=row.id,
            summary=row.summary,
            actor=row.name,
            created_at=row.created_at,
        )
        for row in rows
    ]


async def get_dashboard(
    session: AsyncSession,
    *,
    role: str,
    window_days: int,
) -> DashboardSummary:
    now = utc_now()
    content = await _content_section(session)
    approvals = await _approvals_section(session, london_today())
    media = await _media_section(session)

    enquiries: DashboardEnquiries | None = None
    staff: DashboardStaff | None = None
    activity: DashboardActivity | None = None
    recent_activity: list[DashboardRecentActivity] | None = None
    if role == "Admin":
        enquiries = await _enquiries_section(session, now)
        staff = await _staff_section(session, now)
        activity = await _activity_section(
            session,
            now=now,
            window_days=window_days,
        )
        recent_activity = await _recent_activity(session, now)

    return DashboardSummary(
        generated_at=now,
        window_days=window_days,
        content=content,
        approvals=approvals,
        media=media,
        enquiries=enquiries,
        staff=staff,
        activity=activity,
        recent_activity=recent_activity,
    )
