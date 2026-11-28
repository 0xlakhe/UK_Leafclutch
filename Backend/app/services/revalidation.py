"""Private Next.js revalidation after a published-pointer change.

Publishing is committed before this hook runs. An unconfigured hook is a safe
no-op: the 60-second public cache TTL remains the fallback. A hook failure is
logged without the URL or secret and never rolls the publish back.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class Revalidator(Protocol):
    async def revalidate(
        self,
        *,
        collection: str,
        entity_id: UUID,
        version_id: UUID | None,
        action: str,
    ) -> None: ...


class NoopRevalidator:
    """Used when ``NEXT_REVALIDATE_URL`` or ``REVALIDATE_SECRET`` is unset."""

    async def revalidate(
        self,
        *,
        collection: str,
        entity_id: UUID,
        version_id: UUID | None,
        action: str,
    ) -> None:
        logger.info(
            "revalidation skipped reason=not_configured collection=%s action=%s",
            collection,
            action,
        )


@dataclass(frozen=True)
class HttpRevalidator:
    url: str
    secret: str
    timeout: float = 3.0

    async def revalidate(
        self,
        *,
        collection: str,
        entity_id: UUID,
        version_id: UUID | None,
        action: str,
    ) -> None:
        payload = {
            "collection": collection,
            "entity_id": str(entity_id),
            "version_id": str(version_id) if version_id is not None else None,
            "action": action,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.url,
                json=payload,
                headers={"X-Revalidate-Secret": self.secret},
            )
            response.raise_for_status()


def build_revalidator(settings: Settings) -> Revalidator:
    if settings.next_revalidate_url and settings.revalidate_secret:
        return HttpRevalidator(
            url=settings.next_revalidate_url,
            secret=settings.revalidate_secret,
        )
    return NoopRevalidator()


async def revalidate_safely(
    revalidator: Revalidator,
    *,
    collection: str,
    entity_id: UUID,
    version_id: UUID | None,
    action: str,
) -> None:
    try:
        await revalidator.revalidate(
            collection=collection,
            entity_id=entity_id,
            version_id=version_id,
            action=action,
        )
    except Exception as exc:  # noqa: BLE001 - publish is already committed
        logger.warning(
            "revalidation hook failed collection=%s action=%s exception_type=%s",
            collection,
            action,
            type(exc).__name__,
        )
