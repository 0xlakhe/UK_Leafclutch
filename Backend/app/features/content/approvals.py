"""Admin content workflow over the collection adapter seam.

Draft versions are immutable inserts, the identity owns the draft and published
pointers, and the published pointer only moves after the stored payload has been
validated. Every mutation writes an append-only audit row with version metadata
only; payload copy never reaches ``summary`` or ``changes``.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import User
from app.features.audit.service import record_audit
from app.features.content.collections.base import CollectionAdapter
from app.features.content.common import (
    _build_detail,
    _commit,
    _load_version,
    _next_version_number,
    _require_item,
    _store_version,
    _touch,
)
from app.features.content.invariants import version_payload
from app.features.content.schemas import (
    ContentItemDetail,
)


async def _store_approved_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item: Any,
    version: Any,
    *,
    action: str,
    summary: str,
) -> ContentItemDetail:
    """Clone the approved version with its approval fields and audit it."""
    payload = await version_payload(session, adapter, item, version)
    approved = adapter.build_approved_version(
        item,
        await _next_version_number(session, adapter, item.id),
        payload.model_dump(mode="json"),
        actor.id,
        version,
    )
    await _store_version(
        session, adapter, item, approved, payload.model_dump(mode="json")
    )

    item.draft_version_id = approved.id
    item.draft_state = "draft"
    _touch(item, actor)
    await record_audit(
        session,
        action=action,
        entity_type=adapter.entity_type,
        entity_id=item.id,
        actor_user_id=actor.id,
        summary=summary,
        changes={
            "source_version_id": str(version.id),
            "source_version_number": version.version_number,
            "version_id": str(approved.id),
            "version_number": approved.version_number,
            "item_key": adapter.identity_key(item),
        },
        created_at=item.updated_at,
    )
    await _commit(session)
    return await _build_detail(session, adapter, item)


async def approve_legal_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
    version_id: UUID,
) -> ContentItemDetail:
    if adapter.name != "legal-pages":
        raise APIError(404, "not_found")
    item = await _require_item(session, adapter, item_id, lock=True)
    version = await _load_version(session, adapter, item, version_id)
    if item.draft_version_id != version_id:
        raise APIError(
            409,
            "invalid_state",
            message="Only the current draft can be approved.",
        )
    if version.author_id == actor.id:
        raise APIError(
            409,
            "invalid_state",
            message="The approver must differ from the author.",
        )
    return await _store_approved_version(
        session,
        adapter,
        actor,
        item,
        version,
        action="legal.approve",
        summary="Legal version approved.",
    )


async def approve_product_version(
    session: AsyncSession,
    adapter: CollectionAdapter,
    actor: User,
    item_id: UUID,
    version_id: UUID,
) -> ContentItemDetail:
    if adapter.name != "products":
        raise APIError(404, "not_found")
    item = await _require_item(session, adapter, item_id, lock=True)
    version = await _load_version(session, adapter, item, version_id)
    if item.draft_version_id != version_id:
        raise APIError(
            409,
            "invalid_state",
            message="Only the current draft can be approved.",
        )
    return await _store_approved_version(
        session,
        adapter,
        actor,
        item,
        version,
        action="product.approve",
        summary="Product version approved for UK sale or demo.",
    )
