"""Retention entry point: enquiries at 24 months, audit at 12, outbox links.

    uv run python -m app.workers.retention --once

The pass is idempotent and accepts a clock so tests can pin the cutoffs. It
hard-deletes enquiries older than 24 months (notes and outbox rows cascade),
audit rows older than 12 months under the transaction-local
``leafclutch.audit_retention = 'on'`` exception, delivered staff invite and
password-reset rows older than 24 hours, and failed staff invite and
password-reset rows older than seven days. Pending outbox rows and recent audit
rows stay intact. The pass logs counts only.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.observability import capture_exception, init_sentry
from app.db.session import SessionLocal
from app.features.audit.service import purge_expired_audit
from app.features.enquiries.retention import purge_expired_enquiries
from app.features.outbox.retention import purge_outbox_links

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetentionReport:
    enquiries_deleted: int = 0
    audit_deleted: int = 0
    outbox_links_deleted: int = 0


async def run_pass(
    session: AsyncSession, *, now: datetime | None = None
) -> RetentionReport:
    enquiries = await purge_expired_enquiries(session, now=now)
    audit = await purge_expired_audit(session, now=now)
    links = await purge_outbox_links(session, now=now)
    return RetentionReport(
        enquiries_deleted=enquiries,
        audit_deleted=audit,
        outbox_links_deleted=links,
    )


async def run_once(*, now: datetime | None = None) -> RetentionReport:
    async with SessionLocal() as session:
        report = await run_pass(session, now=now)
    if (
        report.enquiries_deleted
        or report.audit_deleted
        or report.outbox_links_deleted
    ):
        logger.info(
            "retention pass enquiries=%d audit=%d outbox_links=%d",
            report.enquiries_deleted,
            report.audit_deleted,
            report.outbox_links_deleted,
            extra={
                "event": "retention_pass",
                "enquiries_deleted": report.enquiries_deleted,
                "audit_deleted": report.audit_deleted,
                "outbox_links_deleted": report.outbox_links_deleted,
            },
        )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Delete expired enquiries, audit rows and staff email links."
        )
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="run one pass and exit (the only supported mode)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO)
    init_sentry()
    parse_args(argv)
    try:
        asyncio.run(run_once())
    except Exception as exc:  # noqa: BLE001 - one safe record, then exit non-zero
        capture_exception(exc)
        logger.error(
            "retention pass failed error_type=%s",
            type(exc).__name__,
            extra={"event": "retention_error", "error_type": type(exc).__name__},
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
