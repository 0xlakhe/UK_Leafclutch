"""Pydantic v2 schemas for the Phase 1 auth contract."""

from __future__ import annotations

import ipaddress
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

InviteToken = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)
]


class AuthUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    role: Literal["Admin", "Editor"]
    mfa_enrolled_at: datetime | None
    last_sign_in_at: datetime | None
    last_seen_at: datetime | None


class SessionInfo(BaseModel):
    session_id: UUID
    aal: Literal["aal1", "aal2"]
    idle_expires_at: datetime
    token_expires_at: datetime


class AuthSessionResponse(BaseModel):
    user: AuthUser
    session: SessionInfo


class InvitePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    role: Literal["Admin", "Editor"]
    expires_at: datetime
    accepted_at: datetime | None = None
    created_at: datetime


class InviteAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: InviteToken
    password: str = Field(min_length=12, max_length=128)


class InviteAcceptResponse(BaseModel):
    user: AuthUser


class AuthAuditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: Literal["sign_in_failed", "sign_out", "password_reset"]
    email_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    user_id: UUID | None = None
    ip: str | None = None
    user_agent: str | None = Field(default=None, max_length=512)

    @field_validator("ip")
    @classmethod
    def validate_ip(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        try:
            return str(ipaddress.ip_address(value.strip()))
        except ValueError as exc:
            raise ValueError("Enter a valid IP address.") from exc

    @field_validator("user_agent")
    @classmethod
    def blank_user_agent(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class Accepted(BaseModel):
    status: Literal["accepted"] = "accepted"


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: dict[str, str] | None = None
    details: dict[str, Any] | None = None
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
