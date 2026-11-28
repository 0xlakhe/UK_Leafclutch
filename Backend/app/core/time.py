"""Clock helpers shared by retention and the bounded audit read."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


def months_before(moment: datetime, months: int) -> datetime:
    """Calendar-month subtraction, clamping the day for short months."""
    month_index = moment.month - 1 - months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)
