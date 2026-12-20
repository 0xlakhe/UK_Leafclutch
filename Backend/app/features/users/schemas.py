"""Pydantic v2 schemas for the admin staff lifecycle contract."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.contracts import UserSummary
from app.core.validation import DisplayName

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AdminUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    role: Literal["Admin", "Editor"]
    mfa_enrolled_at: datetime | None
    last_sign_in_at: datetime | None
    last_seen_at: datetime | None
    disabled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AdminUserList(BaseModel):
    items: list[AdminUser]
    next_cursor: str | None


class UserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["Admin", "Editor"] | None = None
    name: DisplayName | None = None
    disabled: bool | None = Field(default=None, strict=True)

    @field_validator("name", mode="before")
    @classmethod
    def reject_explicit_null_name(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Enter a name.")
        return value

    @model_validator(mode="after")
    def require_a_change(self) -> "UserPatch":
        if self.role is None and self.name is None and self.disabled is None:
            raise ValueError("Provide name, role, disabled or a combination.")
        return self


class InvitePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    role: Literal["Admin", "Editor"]
    expires_at: datetime
    accepted_at: datetime | None = None
    created_at: datetime


class AdminInvite(BaseModel):
    id: UUID
    email: str
    name: str
    role: Literal["Admin", "Editor"]
    expires_at: datetime
    created_at: datetime
    invited_by: UserSummary | None


class InviteList(BaseModel):
    items: list[AdminInvite]
    next_cursor: str | None


class InviteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=320)
    name: DisplayName
    role: Literal["Admin", "Editor"]

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip()
        if not EMAIL_PATTERN.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value
