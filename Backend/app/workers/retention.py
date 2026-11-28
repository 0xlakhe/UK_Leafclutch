"""24-month enquiry retention entry point.

    uv run python -m app.workers.retention --once

The job hard-deletes enquiries older than 24 months; notes and outbox rows
cascade. It writes one audit row per pass with metadata only. Audit-row
retention at 12 months and outbox cleanup belong to P6.2 and are not part of
this slice.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from app.db.session import SessionLocal
from app.services.enquiries import purge_expired_enquiries

logger = logging.getLogger(__name__)


async def run_once() -> int:
    async with SessionLocal() as session:
        deleted = await purge_expired_enquiries(session)
    if deleted:
        logger.info(
            "enquiry retention deleted=%d",
            deleted,
            extra={"event": "enquiry_retention_pass", "deleted": deleted},
        )
    return deleted


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Hard-delete enquiries older than 24 months."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="run one pass and exit (the only supported mode)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO)
    parse_args(argv)
    asyncio.run(run_once())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
