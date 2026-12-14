"""Admin enquiry CSV export."""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Enquiry, User
from app.features.audit.service import record_audit
from app.features.enquiries.queries import _filtered_query
from app.features.enquiries.schemas import EnquiryStatus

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
