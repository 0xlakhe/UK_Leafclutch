"""Shared publication-gate rules used by workflows and published reads."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy import and_

from app.features.approvals.policy import ApprovalPublishState

if TYPE_CHECKING:
    from app.features.content.collections.base import (
        CategoryDependency,
        PublicationGate,
    )


GateBlockReason = Literal[
    "staff_approval_required",
    "client_approval_required",
    "client_approval_expired",
]
STAFF_APPROVAL_GATES: frozenset[str] = frozenset(
    {"legal_approval", "product_approval"}
)


def gate_requires_staff_approval(gate: PublicationGate | None) -> bool:
    return gate in STAFF_APPROVAL_GATES


def legal_version_is_approved(version: Any) -> bool:
    return (
        version.approver_id is not None
        and version.approved_at is not None
        and version.approver_id != version.author_id
    )


def legal_version_approved_condition(model: Any):
    """SQL counterpart for a published Legal page version."""
    return and_(
        model.approver_id.is_not(None),
        model.approved_at.is_not(None),
        model.approver_id != model.author_id,
    )


def product_version_is_approved(version: Any) -> bool:
    return (
        bool(version.approved_for_uk)
        and version.approved_by_user_id is not None
        and version.approved_at is not None
    )


def staff_version_is_approved(
    gate: PublicationGate | None, version: Any
) -> bool:
    if gate == "legal_approval":
        return legal_version_is_approved(version)
    if gate == "product_approval":
        return product_version_is_approved(version)
    return False


def staff_version_approval(
    gate: PublicationGate | None, version: Any
) -> tuple[UUID, datetime] | None:
    if not staff_version_is_approved(gate, version):
        return None
    if gate == "legal_approval":
        return version.approver_id, version.approved_at
    if gate == "product_approval":
        return version.approved_by_user_id, version.approved_at
    return None


def publication_gate_block_reason(
    gate: PublicationGate | None,
    version: Any,
    *,
    client_approval_state: ApprovalPublishState | None = None,
) -> GateBlockReason | None:
    if gate == "client_approval":
        if client_approval_state is None:
            raise RuntimeError(
                "client approval gate requires an approval publish state"
            )
        if client_approval_state == "expired":
            return "client_approval_expired"
        if client_approval_state == "required":
            return "client_approval_required"
        return None
    if gate_requires_staff_approval(gate) and not staff_version_is_approved(
        gate, version
    ):
        return "staff_approval_required"
    return None


def category_dependency_block_reason(
    dependency: CategoryDependency | None,
    version: Any,
    *,
    category_published: bool = False,
) -> Literal["category_not_published"] | None:
    if dependency is None:
        return None
    category_id = getattr(version, dependency.version_attr)
    if category_id is None:
        return "category_not_published" if dependency.required else None
    if not category_published:
        return "category_not_published"
    return None
