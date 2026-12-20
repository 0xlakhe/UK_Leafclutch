"""Request and response models for client proof approvals."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

ApprovalStatus = Literal["active", "expired", "revoked"]
ApprovalName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
ApprovalContact = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class ApprovalModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ApprovalSummary(ApprovalModel):
    id: UUID
    approved_by: ApprovalName
    approved_on: date
    expires_on: date | None = None
    revoked_at: datetime | None = None
    active: bool


class Approval(ApprovalSummary):
    project_version_id: UUID | None = None
    proof_item_version_id: UUID | None = None
    evidence_media_id: UUID
    created_at: datetime


class ApprovalList(ApprovalModel):
    items: list[Approval]
    next_cursor: str | None = None


class ApprovalCreate(ApprovalModel):
    project_version_id: UUID | None = None
    proof_item_version_id: UUID | None = None
    approved_by: ApprovalContact
    approved_on: date
    expires_on: date | None = None
    evidence_media_id: UUID

    @model_validator(mode="after")
    def validate_approval(self) -> "ApprovalCreate":
        subjects = (self.project_version_id, self.proof_item_version_id)
        if sum(subject is not None for subject in subjects) != 1:
            raise ValueError(
                "exactly one of project_version_id or proof_item_version_id is required"
            )
        if self.expires_on is not None and self.expires_on < self.approved_on:
            raise ValueError("expires_on cannot be before approved_on")
        return self
