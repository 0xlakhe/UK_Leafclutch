"""Shared response projections used across feature packages."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    name: str


class Accepted(BaseModel):
    status: Literal["accepted"] = "accepted"
