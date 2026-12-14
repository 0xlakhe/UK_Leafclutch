"""Liveness and readiness endpoints.

Liveness proves the process is up. Readiness also proves the database accepts a
trivial query; it returns the shared error envelope with ``503`` when it does
not, so a deploy or load balancer holds traffic back.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.session import get_session

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])

READINESS_TIMEOUT_SECONDS = 5.0


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def check_database(session: AsyncSession) -> None:
    """Run a trivial query through the application session."""
    async with asyncio.timeout(READINESS_TIMEOUT_SECONDS):
        await session.execute(text("SELECT 1"))


@router.get("/health/ready")
async def readiness(
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    try:
        await check_database(session)
    except Exception as exc:  # any failure means the service is not ready
        logger.warning(
            "readiness check failed exception_type=%s", type(exc).__name__
        )
        raise APIError(503, "dependency_unavailable") from exc
    return {"status": "ready"}
