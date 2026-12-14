"""Admin dashboard aggregates: one overview from a fixed set of queries.

The content counts use a single ``UNION ALL`` over every registered
collection (registry order, non-deleted rows only). Draft and in-review
counts come from ``draft_state``; published and unpublished from the
``published_version_id`` pointer, so the counts may overlap. Approvals use
the Europe/London civil-date rule from ``app.features.approvals.service``.

Admin-only sections (enquiries, staff, audit) are queried only when the
caller is an Admin; for an Editor they stay ``None`` and no Admin-only
query runs. Nothing here returns enquiry contents, contact details, audit
summaries or changes, actor details, IP addresses or user agents, and
query results are never logged.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

from sqlalchemy import and_, case, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now
from app.db.models import (
    Approval,
    AuditLog,
    Enquiry,
    Invite,
    Media,
    ProjectVersion,
    ProofItemVersion,
    User,
)
from app.features.approvals.policy import LONDON
from app.features.audit.service import audit_cutoff
from app.features.content.collections.registry import list_collection_adapters
from app.features.dashboard.schemas import (
    ApprovalsSection,
    AuditSection,
    CollectionCounts,
    ContentCounts,
    ContentSection,
    Dashboard,
    EnquiriesSection,
    ExpiringApproval,
    LatestAuditEntry,
    LatestEnquiry,
    MediaSection,
    StaffSection,
)
from app.features.enquiries.schemas import EnquiryStatus

EXPIRY_WINDOW_DAYS = 30
INVITE_EXPIRY_WINDOW = timedelta(hours=48)
LATEST_LIMIT = 5

def _sum(condition: Any) -> Any:
    return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)


async def _content_section(session: AsyncSession) -> ContentSection:
    selects = []
    for index, adapter in enumerate(list_collection_adapters()):
        model = adapter.identity_model
        selects.append(
            select(
                literal(index).label("ord"),
                literal(adapter.name).label("collection"),
                func.count(model.id).label("items"),
                _sum(model.draft_state == "draft").label("draft"),
                _sum(model.draft_state == "in_review").label("in_review"),
                _sum(model.published_version_id.is_not(None)).label("published"),
                _sum(model.published_version_id.is_(None)).label("unpublished"),
            ).where(model.deleted_at.is_(None))
        )
    union = union_all(*selects).subquery()
    rows = (
        await session.execute(select(union).order_by(union.c.ord))
    ).all()

    collections: list[CollectionCounts] = [
        CollectionCounts(
            collection=row.collection,
            items=int(row.items),
            draft=int(row.draft),
            in_review=int(row.in_review),
            published=int(row.published),
            unpublished=int(row.unpublished),
        )
        for row in rows
    ]
    totals = ContentCounts(
        items=sum(item.items for item in collections),
        draft=sum(item.draft for item in collections),
        in_review=sum(item.in_review for item in collections),
        published=sum(item.published for item in collections),
        unpublished=sum(item.unpublished for item in collections),
    )
    return ContentSection(totals=totals, collections=collections)


def _active_approval_condition(today: date):
    return and_(
        Approval.revoked_at.is_(None),
        Approval.approved_on <= today,
        or_(Approval.expires_on.is_(None), Approval.expires_on >= today),
    )


async def _approvals_section(session: AsyncSession, today: date) -> ApprovalsSection:
    window_end = today + timedelta(days=EXPIRY_WINDOW_DAYS)
    active = _active_approval_condition(today)
    expiring_soon = and_(
        active, Approval.expires_on.between(today, window_end)
    )
    expired = and_(
        Approval.revoked_at.is_(None),
        Approval.expires_on.is_not(None),
        Approval.expires_on < today,
    )
    counts = (
        await session.execute(
            select(
                _sum(active).label("active"),
                _sum(expiring_soon).label("expiring_soon"),
                _sum(expired).label("expired"),
            )
        )
    ).one()

    proof_title = func.coalesce(
        ProofItemVersion.payload["label"].astext,
        ProofItemVersion.payload["value"].astext,
        ProofItemVersion.payload["quote"].astext,
        ProofItemVersion.payload["organisation_name"].astext,
        "",
    )
    kind = case(
        (Approval.project_version_id.is_not(None), "project"),
        else_="proof_item",
    )
    title = case(
        (Approval.project_version_id.is_not(None), ProjectVersion.title),
        else_=proof_title,
    )
    rows = (
        await session.execute(
            select(
                Approval.id.label("id"),
                kind.label("kind"),
                title.label("title"),
                Approval.expires_on.label("expires_on"),
            )
            .outerjoin(
                ProjectVersion, ProjectVersion.id == Approval.project_version_id
            )
            .outerjoin(
                ProofItemVersion,
                ProofItemVersion.id == Approval.proof_item_version_id,
            )
            .where(expiring_soon)
            .order_by(Approval.expires_on.asc(), Approval.id.asc())
            .limit(LATEST_LIMIT)
        )
    ).all()

    return ApprovalsSection(
        active=int(counts.active),
        expiring_soon=int(counts.expiring_soon),
        expired=int(counts.expired),
        expiring=[
            ExpiringApproval(
                id=row.id,
                kind=row.kind,
                title=row.title or "",
                expires_on=row.expires_on,
            )
            for row in rows
        ],
    )


async def _media_section(session: AsyncSession) -> MediaSection:
    live = Media.deleted_at.is_(None)
    row = (
        await session.execute(
            select(
                func.count(Media.id).label("total"),
                _sum(and_(live, Media.visibility == "public")).label("public"),
                _sum(and_(live, Media.visibility == "private")).label("private"),
            ).where(live)
        )
    ).one()
    return MediaSection(
        total=int(row.total), public=int(row.public), private=int(row.private)
    )


async def _enquiries_section(session: AsyncSession) -> EnquiriesSection:
    awaiting = and_(
        Enquiry.status.in_(["New", "In progress"]),
        Enquiry.first_replied_at.is_(None),
    )
    counts = (
        await session.execute(
            select(
                _sum(Enquiry.status == "New").label("new"),
                _sum(Enquiry.status == "In progress").label("in_progress"),
                _sum(Enquiry.status == "Closed").label("closed"),
                _sum(awaiting).label("awaiting_reply"),
            )
        )
    ).one()
    rows = (
        await session.execute(
            select(
                Enquiry.id, Enquiry.status, Enquiry.created_at,
                Enquiry.first_replied_at,
            )
            .order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
            .limit(LATEST_LIMIT)
        )
    ).all()
    return EnquiriesSection(
        new=int(counts.new),
        in_progress=int(counts.in_progress),
        closed=int(counts.closed),
        awaiting_reply=int(counts.awaiting_reply),
        latest=[
            LatestEnquiry(
                id=row.id,
                status=cast(EnquiryStatus, row.status),
                created_at=row.created_at,
                first_replied_at=row.first_replied_at,
            )
            for row in rows
        ],
    )


async def _staff_section(session: AsyncSession, now: datetime) -> StaffSection:
    active_user = User.disabled_at.is_(None)
    users = (
        await session.execute(
            select(
                _sum(active_user).label("active"),
                _sum(and_(active_user, User.role == "Admin")).label("admins"),
                _sum(and_(active_user, User.role == "Editor")).label("editors"),
            )
        )
    ).one()
    pending = and_(
        Invite.accepted_at.is_(None),
        Invite.revoked_at.is_(None),
        Invite.expires_at > now,
    )
    invites = (
        await session.execute(
            select(
                _sum(pending).label("pending"),
                _sum(and_(pending, Invite.expires_at <= now + INVITE_EXPIRY_WINDOW)).label(
                    "expiring"
                ),
            )
        )
    ).one()
    return StaffSection(
        active=int(users.active),
        admins=int(users.admins),
        editors=int(users.editors),
        pending_invites=int(invites.pending),
        expiring_invites=int(invites.expiring),
    )


async def _audit_section(session: AsyncSession, now: datetime) -> AuditSection:
    cutoff = audit_cutoff(now)
    rows = (
        await session.execute(
            select(
                AuditLog.id, AuditLog.action, AuditLog.entity_type,
                AuditLog.created_at,
            )
            .where(AuditLog.created_at >= cutoff)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(LATEST_LIMIT)
        )
    ).all()
    latest = [
        LatestAuditEntry(
            id=row.id,
            action=row.action,
            entity_type=row.entity_type,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return AuditSection(
        last_entry_at=latest[0].created_at if latest else None,
        latest=latest,
    )


async def get_dashboard(
    session: AsyncSession,
    *,
    role: str,
    now: datetime | None = None,
) -> Dashboard:
    """Build the overview for a staff caller of the given role.

    Admin-only sections run only for ``role == "Admin"``; an Editor gets
    ``None`` for them and no Admin-only query is executed.
    """
    moment = now or utc_now()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    else:
        moment = moment.astimezone(UTC)
    today = moment.astimezone(LONDON).date()

    content = await _content_section(session)
    approvals = await _approvals_section(session, today)
    media = await _media_section(session)

    enquiries: EnquiriesSection | None = None
    staff: StaffSection | None = None
    audit: AuditSection | None = None
    if role == "Admin":
        enquiries = await _enquiries_section(session)
        staff = await _staff_section(session, moment)
        audit = await _audit_section(session, moment)

    return Dashboard(
        generated_at=moment,
        expiry_window_days=EXPIRY_WINDOW_DAYS,
        content=content,
        approvals=approvals,
        media=media,
        enquiries=enquiries,
        staff=staff,
        audit=audit,
    )


__all__ = ["EXPIRY_WINDOW_DAYS", "get_dashboard"]
