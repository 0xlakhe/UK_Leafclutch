"""Proof items: figures, testimonials and logos with approval-gated publication."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy import Text as SAText
from sqlalchemy import cast as sql_cast
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import ProofItem, ProofItemVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    MediaReference,
    PayloadIdentityRule,
    ReviewQueueSpec,
    _as_uuid_or_none,
    _needle,
)
from app.features.content.payloads import proof_payload_adapter
from app.features.content.schemas import Collection, ProofItemData


class ProofItemAdapter(BaseAdapter):
    name: Collection = "proof-items"
    entity_type = "proof_items"
    fixed = False
    ordered = True
    identity_model = ProofItem
    version_model = ProofItemVersion
    version_identity_attr = "proof_item_id"
    subject_attr: str | None = "proof_item_version_id"
    payload_model = ProofItemData
    rules = CollectionRules(
        media_references=(
            MediaReference(
                name="proof_item_version",
                payload_path=("media_id",),
                live_public_on_draft=True,
                version_attr="media_id",
                guard_table="proof_item_versions",
                reference_query=lambda media_id: select(
                    ProofItemVersion.id
                ).where(ProofItemVersion.media_id == media_id),
            ),
        ),
        payload_identity=(
            PayloadIdentityRule(
                identity_attr="kind",
                payload_path=("payload", "kind"),
                stored_payload_path=("kind",),
                field="data.payload.kind",
                draft_message="The proof payload kind must match the item kind.",
                stored_message="The stored proof payload does not match the item kind.",
            ),
        ),
        publication_gate="client_approval",
    )
    review_queue = ReviewQueueSpec(title_kind="proof_kind")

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
