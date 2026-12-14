"""Admin-only enquiry handling.

Every route requires ``aal2`` and the Admin role through ``require_admin``.
List and detail responses are never cached; audit rows never carry message or
note contents. The export route is declared before ``/{enquiry_id}`` so the
literal path is not parsed as an id.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import User
from app.db.session import get_session
from app.features.auth.dependencies import require_admin
from app.features.enquiries.delete import delete_enquiry
from app.features.enquiries.export import export_enquiries
from app.features.enquiries.mutations import add_note, update_enquiry
from app.features.enquiries.queries import get_enquiry, list_enquiries
from app.features.enquiries.schemas import (
    EnquiryDetail,
    EnquiryList,
    EnquiryNote,
    EnquiryNoteCreate,
    EnquiryPatch,
    EnquiryStatus,
)

router = APIRouter(prefix="/api/v1/admin/enquiries", tags=["Admin enquiries"])

StatusFilter = Annotated[EnquiryStatus | None, Query(alias="status")]


def _check_date_range(date_from: date | None, date_to: date | None) -> None:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise APIError(
            422,
            "validation_error",
            fields={"from": "The start date must not be after the end date."},
        )


@router.get("", response_model=EnquiryList)
async def list_admin_enquiries(
    status_filter: StatusFilter = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> EnquiryList:
    _check_date_range(date_from, date_to)
    items, next_cursor = await list_enquiries(
        session,
        status=status_filter,
        q=q,
        date_from=date_from,
        date_to=date_to,
        cursor=cursor,
        limit=limit,
    )
    return EnquiryList(items=items, next_cursor=next_cursor)


@router.get("/export")
async def export_admin_enquiries(
    status_filter: StatusFilter = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> Response:
    _check_date_range(date_from, date_to)
    csv_text = await export_enquiries(
        session,
        actor,
        status=status_filter,
        q=q,
        date_from=date_from,
        date_to=date_to,
    )
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="enquiries.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/{enquiry_id}", response_model=EnquiryDetail)
async def read_admin_enquiry(
    enquiry_id: Annotated[UUID, Path()],
    _actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> EnquiryDetail:
    return await get_enquiry(session, enquiry_id)


@router.patch("/{enquiry_id}", response_model=EnquiryDetail)
async def update_admin_enquiry(
    enquiry_id: Annotated[UUID, Path()],
    payload: EnquiryPatch,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> EnquiryDetail:
    return await update_enquiry(session, actor, enquiry_id, payload)


@router.post(
    "/{enquiry_id}/notes",
    response_model=EnquiryNote,
    status_code=status.HTTP_201_CREATED,
)
async def add_admin_enquiry_note(
    enquiry_id: Annotated[UUID, Path()],
    payload: EnquiryNoteCreate,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> EnquiryNote:
    return await add_note(session, actor, enquiry_id, body=payload.body)


@router.delete("/{enquiry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_admin_enquiry(
    enquiry_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await delete_enquiry(session, actor, enquiry_id)
