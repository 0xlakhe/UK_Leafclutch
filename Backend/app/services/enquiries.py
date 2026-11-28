"""Enquiry submission, admin handling and retention.

Submission order is fixed by ``docs/schema.md``: validate anti-spam controls,
insert the enquiry and both outbox rows in one transaction, commit, and only
then let the worker send. No IP address or user agent is stored on the
enquiry, and audit rows carry metadata only.
"""

from __future__ import annotations

import calendar
import csv
import hashlib
import io
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Select, and_, delete, func, or_, select, tuple_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.core.rate_limit import (
    RateLimiter,
    denied_headers,
    rate_limit_headers,
)
from app.models import (
    Enquiry,
    EnquiryNote,
    LegalPage,
    LegalPageVersion,
    Service,
    ServiceVersion,
    User,
)
from app.schemas.admin_users import UserSummary
from app.schemas.enquiries import (
    EnquiryCreate,
    EnquiryCreated,
    EnquiryDetail,
    EnquiryPatch,
    EnquiryStatus,
)
from app.schemas.enquiries import (
    EnquiryNote as EnquiryNoteSchema,
)
from app.services.audit import record_audit
from app.services.outbox import OutboxConfigurationError, enqueue_enquiry_emails
from app.services.turnstile import TurnstileUnavailable, TurnstileVerifier

logger = logging.getLogger(__name__)

IP_LIMIT = 3
IP_WINDOW_SECONDS = 10 * 60
EMAIL_LIMIT = 10
EMAIL_WINDOW_SECONDS = 24 * 60 * 60
NOT_SURE_LABEL = "Not sure"
RETENTION_MONTHS = 24

CSV_COLUMNS = (
    "id",
    "created_at",
    "name",
    "email",
    "company",
    "service_label",
    "message",
    "source_page",
    "consent_notice_version_label",
    "status",
    "first_replied_at",
)


def _now() -> datetime:
    return datetime.now(UTC)


def months_before(moment: datetime, months: int) -> datetime:
    """Calendar-month subtraction, clamping the day for short months."""
    month_index = moment.month - 1 - months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def _fallback_details() -> dict[str, str]:
    settings = get_settings()
    email = settings.enquiry_fallback_email or settings.email_reply_to
    return {"fallback_email": email} if email else {}


def _unavailable(reason: str) -> APIError:
    logger.warning(
        "enquiry dependency unavailable reason=%s",
        reason,
        extra={"event": "enquiry_dependency_unavailable", "reason": reason},
    )
    return APIError(503, "dependency_unavailable", details=_fallback_details())


@dataclass(frozen=True)
class SubmissionOutcome:
    created: EnquiryCreated
    headers: dict[str, str]


async def _published_privacy_version(session: AsyncSession) -> tuple[Any, str]:
    result = (
        await session.execute(
            select(LegalPageVersion.id, LegalPageVersion.version_number)
            .join(LegalPage, LegalPage.id == LegalPageVersion.legal_page_id)
            .where(
                LegalPage.page_key == "privacy",
                LegalPage.deleted_at.is_(None),
                LegalPage.published_version_id == LegalPageVersion.id,
                LegalPageVersion.approver_id.is_not(None),
                LegalPageVersion.approved_at.is_not(None),
            )
        )
    ).first()
    if result is None:
        raise APIError(409, "privacy_unavailable")
    version_id, version_number = result
    return version_id, f"Version {version_number}"


async def _published_service(
    session: AsyncSession, service_id: UUID
) -> tuple[Any, str] | None:
    row = (
        await session.execute(
            select(Service.id, ServiceVersion.title)
            .join(
                ServiceVersion,
                and_(
                    ServiceVersion.id == Service.published_version_id,
                    ServiceVersion.service_id == Service.id,
                ),
            )
            .where(Service.id == service_id, Service.deleted_at.is_(None))
        )
    ).first()
    if row is None:
        return None
    return row[0], row[1]


async def submit_enquiry(
    session: AsyncSession,
    payload: EnquiryCreate,
    *,
    source_ip: str,
    turnstile: TurnstileVerifier,
    limiter: RateLimiter,
) -> SubmissionOutcome:
    if payload.honeypot:
        # A filled honeypot gets the same success shape but touches nothing.
        return SubmissionOutcome(created=EnquiryCreated(), headers={})

    ip_decision = await limiter.consume(
        f"enquiry:ip:{source_ip}",
        limit=IP_LIMIT,
        window_seconds=IP_WINDOW_SECONDS,
    )
    if not ip_decision.allowed:
        raise APIError(429, "rate_limited", headers=denied_headers(ip_decision))

    try:
        verified = await turnstile.verify(payload.turnstile_token, source_ip)
    except TurnstileUnavailable as exc:
        raise _unavailable("turnstile") from exc
    if not verified:
        raise APIError(400, "turnstile_failed")

    # Per-email counting starts only after Turnstile succeeds so an attacker
    # cannot exhaust a victim's daily quota with unverified submissions.
    email_key = hashlib.sha256(
        payload.email.strip().lower().encode("utf-8")
    ).hexdigest()
    email_decision = await limiter.consume(
        f"enquiry:email:{email_key}",
        limit=EMAIL_LIMIT,
        window_seconds=EMAIL_WINDOW_SECONDS,
    )
    if not email_decision.allowed:
        raise APIError(429, "rate_limited", headers=denied_headers(email_decision))
    headers = rate_limit_headers(ip_decision, email_decision)

    try:
        version_id, version_label = await _published_privacy_version(session)
        if payload.consent_notice_version_id != version_id:
            raise APIError(
                409,
                "privacy_notice_changed",
                details={"current_version_id": str(version_id)},
            )

        service_id = payload.service_id
        service_label = NOT_SURE_LABEL
        if service_id is not None:
            service = await _published_service(session, service_id)
            if service is None:
                raise APIError(
                    422,
                    "validation_error",
                    fields={
                        "service_id": "Choose a published service, or leave it blank."
                    },
                )
            service_label = str(service[1])

        enquiry = Enquiry(
            name=payload.name,
            email=payload.email,
            company=payload.company,
            service_id=service_id,
            service_label=service_label,
            message=payload.message,
            source_page=payload.source_page,
            consent_notice_version_id=version_id,
            consent_notice_version_label=version_label,
            status="New",
        )
        session.add(enquiry)
        await session.flush()
        enqueue_enquiry_emails(session, enquiry)
        await session.commit()
    except APIError:
        raise
    except OutboxConfigurationError as exc:
        await session.rollback()
        raise _unavailable("outbox_configuration") from exc
    except SQLAlchemyError as exc:
        await session.rollback()
        raise _unavailable("database") from exc

    return SubmissionOutcome(created=EnquiryCreated(), headers=headers)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_condition(q: str):
    needle = f"%{_escape_like(q.strip().lower())}%"
    return or_(
        func.lower(Enquiry.name).like(needle, escape="\\"),
        func.lower(Enquiry.email).like(needle, escape="\\"),
        func.lower(func.coalesce(Enquiry.company, "")).like(needle, escape="\\"),
    )


def _date_conditions(
    date_from: date | None, date_to: date | None
) -> list[Any]:
    conditions: list[Any] = []
    if date_from is not None:
        conditions.append(
            Enquiry.created_at >= datetime.combine(date_from, datetime.min.time()).replace(tzinfo=UTC)
        )
    if date_to is not None:
        conditions.append(
            Enquiry.created_at
            < datetime.combine(date_to + timedelta(days=1), datetime.min.time()).replace(tzinfo=UTC)
        )
    return conditions


def _filtered_query(
    *,
    status: EnquiryStatus | None,
    q: str | None,
    date_from: date | None,
    date_to: date | None,
) -> Select:
    query = select(Enquiry)
    if status is not None:
        query = query.where(Enquiry.status == status)
    if q and q.strip():
        query = query.where(_search_condition(q))
    for condition in _date_conditions(date_from, date_to):
        query = query.where(condition)
    return query


def _status(value: str) -> EnquiryStatus:
    return cast(EnquiryStatus, value)


def _base_detail(enquiry: Enquiry) -> EnquiryDetail:
    return EnquiryDetail(
        id=enquiry.id,
        name=enquiry.name,
        email=enquiry.email,
        company=enquiry.company,
        service_id=enquiry.service_id,
        service_label=enquiry.service_label,
        message=enquiry.message,
        source_page=enquiry.source_page,
        consent_notice_version_label=enquiry.consent_notice_version_label,
        status=_status(enquiry.status),
        first_replied_at=enquiry.first_replied_at,
        created_at=enquiry.created_at,
        notes=[],
    )


def _note_schema(
    note: EnquiryNote, author_id, author_name
) -> EnquiryNoteSchema:
    author = (
        UserSummary(id=author_id, name=author_name)
        if author_id is not None
        else None
    )
    return EnquiryNoteSchema(
        id=note.id, body=note.body, author=author, created_at=note.created_at
    )


async def _notes(
    session: AsyncSession, enquiry_id: UUID
) -> list[EnquiryNoteSchema]:
    rows = (
        await session.execute(
            select(EnquiryNote, User.id, User.name)
            .outerjoin(User, EnquiryNote.author_user_id == User.id)
            .where(EnquiryNote.enquiry_id == enquiry_id)
            .order_by(EnquiryNote.created_at, EnquiryNote.id)
        )
    ).all()
    return [
        _note_schema(note, author_id, author_name)
        for note, author_id, author_name in rows
    ]


async def _detail(session: AsyncSession, enquiry: Enquiry) -> EnquiryDetail:
    detail = _base_detail(enquiry)
    detail.notes = await _notes(session, enquiry.id)
    return detail


async def list_enquiries(
    session: AsyncSession,
    *,
    status: EnquiryStatus | None,
    q: str | None,
    date_from: date | None,
    date_to: date | None,
    cursor: str | None,
    limit: int,
) -> tuple[list[EnquiryDetail], str | None]:
    query = _filtered_query(
        status=status, q=q, date_from=date_from, date_to=date_to
    )
    query = query.order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
    if cursor is not None:
        created_at, item_id = decode_cursor(cursor)
        query = query.where(
            tuple_(Enquiry.created_at, Enquiry.id) < (created_at, item_id)
        )
    rows = (await session.execute(query.limit(limit + 1))).scalars().all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [_base_detail(row) for row in rows]
    next_cursor = (
        encode_cursor(rows[-1].created_at, rows[-1].id)
        if has_more and rows
        else None
    )
    return items, next_cursor


async def _locked_enquiry(
    session: AsyncSession, enquiry_id: UUID
) -> Enquiry:
    enquiry = await session.scalar(
        select(Enquiry).where(Enquiry.id == enquiry_id).with_for_update()
    )
    if enquiry is None:
        raise APIError(404, "not_found")
    return enquiry


async def get_enquiry(
    session: AsyncSession, enquiry_id: UUID
) -> EnquiryDetail:
    enquiry = await session.scalar(
        select(Enquiry).where(Enquiry.id == enquiry_id)
    )
    if enquiry is None:
        raise APIError(404, "not_found")
    return await _detail(session, enquiry)


async def update_enquiry(
    session: AsyncSession,
    actor: User,
    enquiry_id: UUID,
    payload: EnquiryPatch,
) -> EnquiryDetail:
    enquiry = await _locked_enquiry(session, enquiry_id)
    changes: dict[str, Any] = {}

    if "first_replied_at" in payload.model_fields_set:
        replied_at = payload.first_replied_at
        if replied_at is not None and replied_at < enquiry.created_at:
            raise APIError(
                422,
                "validation_error",
                fields={
                    "first_replied_at": (
                        "The first reply cannot be before the enquiry was received."
                    )
                },
            )

    if "status" in payload.model_fields_set:
        new_status = _status(cast(str, payload.status))
        if new_status != enquiry.status:
            enquiry.status = new_status
            changes["status"] = new_status

    if "first_replied_at" in payload.model_fields_set:
        replied_at = payload.first_replied_at
        if replied_at != enquiry.first_replied_at:
            enquiry.first_replied_at = replied_at
            changes["first_replied_at"] = (
                replied_at.isoformat() if replied_at is not None else None
            )

    if changes:
        await record_audit(
            session,
            action="enquiry.status",
            entity_type="enquiry",
            entity_id=enquiry.id,
            actor_user_id=actor.id,
            summary="Enquiry status updated.",
            changes=changes,
        )
    await session.commit()
    return await _detail(session, enquiry)


async def add_note(
    session: AsyncSession,
    actor: User,
    enquiry_id: UUID,
    *,
    body: str,
) -> EnquiryNoteSchema:
    enquiry = await _locked_enquiry(session, enquiry_id)
    note = EnquiryNote(
        enquiry_id=enquiry.id,
        author_user_id=actor.id,
        body=body,
    )
    session.add(note)
    await session.flush()
    await record_audit(
        session,
        action="enquiry.note",
        entity_type="enquiry",
        entity_id=enquiry.id,
        actor_user_id=actor.id,
        summary="Enquiry note added.",
        changes={"note_id": str(note.id)},
    )
    await session.commit()
    await session.refresh(note)
    return _note_schema(note, actor.id, actor.name)


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    text = str(value)
    # Neutralise spreadsheet formulas in visitor-supplied cells. Excel and
    # LibreOffice evaluate a leading =, +, - or @ even inside quoted fields.
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


def _csv_text(rows: list[Enquiry]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for enquiry in rows:
        writer.writerow(
            [
                _csv_value(getattr(enquiry, column))
                for column in CSV_COLUMNS
            ]
        )
    return buffer.getvalue()


async def export_enquiries(
    session: AsyncSession,
    actor: User,
    *,
    status: EnquiryStatus | None,
    q: str | None,
    date_from: date | None,
    date_to: date | None,
) -> str:
    query = (
        _filtered_query(status=status, q=q, date_from=date_from, date_to=date_to)
        .order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
    )
    rows = list((await session.execute(query)).scalars().all())
    text = _csv_text(rows)
    await record_audit(
        session,
        action="enquiry.export",
        entity_type="enquiry",
        actor_user_id=actor.id,
        summary="Enquiries exported.",
        changes={"rows": len(rows)},
    )
    await session.commit()
    return text


async def delete_enquiry(
    session: AsyncSession, actor: User, enquiry_id: UUID
) -> None:
    enquiry = await _locked_enquiry(session, enquiry_id)
    await record_audit(
        session,
        action="enquiry.delete",
        entity_type="enquiry",
        entity_id=enquiry.id,
        actor_user_id=actor.id,
        summary="Enquiry deleted.",
        changes={"reason": "admin"},
    )
    await session.delete(enquiry)
    await session.commit()


async def purge_expired_enquiries(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Hard-delete enquiries older than 24 months; notes and outbox cascade."""
    cutoff = months_before(now or _now(), RETENTION_MONTHS)
    deleted_ids = (
        await session.execute(
            delete(Enquiry)
            .where(Enquiry.created_at < cutoff)
            .returning(Enquiry.id)
        )
    ).scalars().all()
    deleted = len(deleted_ids)
    if deleted:
        await record_audit(
            session,
            action="enquiry.delete",
            entity_type="enquiry",
            summary="Expired enquiries deleted by retention.",
            changes={"reason": "retention", "count": deleted},
        )
    await session.commit()
    return deleted
