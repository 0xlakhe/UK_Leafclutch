"""The single service-side map of references to a Media row.

Collection-owned Media-reference declarations supply the editorial entries; the
Approval record evidence reference is the one non-collection entry. Deletion
and storage repair read this map. Database triggers stay the last line for
concurrent inserts, and a contract test checks guard-table parity.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Approval
from app.features.content.collections.registry import all_collection_adapters


@dataclass(frozen=True)
class MediaReference:
    name: str
    query: Callable[[UUID], Select]


def _approval_evidence(media_id: UUID) -> Select:
    return select(Approval.id).where(Approval.evidence_media_id == media_id)


MEDIA_REFERENCE_MAP: tuple[MediaReference, ...] = (
    MediaReference(name="approval_evidence", query=_approval_evidence),
    *(
        MediaReference(name=reference.name, query=reference.reference_query)
        for adapter in all_collection_adapters()
        for reference in adapter.rules.media_references
    ),
)


async def media_is_referenced(session: AsyncSession, media_id: UUID) -> bool:
    for reference in MEDIA_REFERENCE_MAP:
        if await session.scalar(reference.query(media_id).limit(1)) is not None:
            return True
    return False


async def has_approval_evidence(session: AsyncSession, media_id: UUID) -> bool:
    return await session.scalar(_approval_evidence(media_id).limit(1)) is not None
