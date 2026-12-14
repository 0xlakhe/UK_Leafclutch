"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Each collection adds an
adapter without changing the router or the publish workflow.

The adapter is the only place that knows a collection's payload shape or its
identity columns. The content workflow works through this seam.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy import Text as SAText
from sqlalchemy import cast as sql_cast
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    ProofItem,
    ProofItemVersion,
)
from app.features.approvals.service import require_active_approval
from app.features.content.collections.base import (
    BaseAdapter,
    _as_uuid_or_none,
    _needle,
    _require_data,
    _require_live_public_media,
)
from app.features.content.payloads import (
    proof_payload_adapter,
)
from app.features.content.schemas import (
    Collection,
    ProofItemData,
)


class ProofItemAdapter(BaseAdapter):
    name: Collection = "proof-items"
    entity_type = "proof_items"
    ordered = True
    identity_model = ProofItem
    version_model = ProofItemVersion
    version_identity_attr = "proof_item_id"
    subject_attr: str | None = "proof_item_version_id"

    def prepare_payload(
        self, identity: ProofItem | None, data: Any
    ) -> dict[str, Any]:
        _require_data(data, ProofItemData, self.name)
        assert isinstance(data, ProofItemData)
        if identity is not None and data.payload.kind != identity.kind:
            raise APIError(
                422,
                "validation_error",
                fields={
                    "data.payload.kind": "The proof payload kind must match the item kind."
                },
            )
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> ProofItem:
        if kind is None:
            raise APIError(
                422,
                "validation_error",
                fields={"kind": "Choose figure, testimonial or logo."},
            )
        return ProofItem(kind=kind, created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: ProofItem | None,
        payload: dict[str, Any],
    ) -> None:
        if (
            identity is not None
            and payload["payload"]["kind"] != identity.kind
        ):
            raise APIError(
                422,
                "validation_error",
                fields={
                    "data.payload.kind": "The proof payload kind must match the item kind."
                },
            )
        media_id = payload.get("media_id")
        if media_id is not None:
            await _require_live_public_media(
                session,
                [{"media_id": media_id}],
                field="data.media_id",
            )

    def build_version(
        self,
        identity: ProofItem,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ProofItemVersion:
        return ProofItemVersion(
            proof_item_id=identity.id,
            version_number=version_number,
            media_id=_as_uuid_or_none(payload.get("media_id")),
            payload=payload["payload"],
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: ProofItem, version: ProofItemVersion
    ) -> ProofItemData:
        try:
            payload = proof_payload_adapter.validate_python(version.payload)
        except ValidationError as exc:
            raise APIError(
                409,
                "invalid_state",
                message="The stored proof payload is invalid and cannot be published.",
            ) from exc
        if payload.kind != identity.kind:
            raise APIError(
                409,
                "invalid_state",
                message="The stored proof payload does not match the item kind.",
            )
        return ProofItemData(
            collection="proof-items",
            media_id=version.media_id,
            payload=payload,
        )

    def apply_kind(self, query: Select, kind: str) -> Select:
        return query.where(ProofItem.kind == kind)

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(ProofItemVersion.id).where(
            func.lower(sql_cast(ProofItemVersion.payload, SAText)).like(
                needle, escape="\\"
            )
        )
        return query.where(
            or_(
                ProofItem.draft_version_id.in_(matching),
                ProofItem.published_version_id.in_(matching),
            )
        )

    async def validate_publish(
        self,
        session: AsyncSession,
        identity: ProofItem,
        version: ProofItemVersion,
    ) -> None:
        await require_active_approval(
            session, "proof_item_version_id", version.id
        )
