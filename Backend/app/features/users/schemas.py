"""Pydantic v2 schemas for the admin staff lifecycle contract."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.contracts import UserSummary
from app.core.validation import validate_display_name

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
    disabled: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def require_a_change(self) -> "UserPatch":
        if self.role is None and self.disabled is None:
            raise ValueError("Provide role, disabled or both.")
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
    name: str = Field(min_length=1, max_length=200)
    role: Literal["Admin", "Editor"]

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip()
        if not EMAIL_PATTERN.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        return validate_display_name(value)
