"""Admin enquiry filters, lists and detail reads."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Select, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.models import Enquiry, EnquiryNote, User
from app.features.enquiries.schemas import (
    EnquiryDetail,
    EnquiryStatus,
)
from app.features.enquiries.schemas import (
    EnquiryNote as EnquiryNoteSchema,
)
from app.features.users.schemas import UserSummary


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
