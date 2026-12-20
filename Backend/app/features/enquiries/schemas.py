"""Pydantic v2 schemas for the public and admin enquiry contract."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.contracts import UserSummary
from app.core.validation import validate_display_name
from app.features.users.schemas import EMAIL_PATTERN

EnquiryStatus = Literal["New", "In progress", "Closed"]


class EnquiryCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=320)
    company: str | None = Field(default=None, max_length=200)
    service_id: UUID | None = None
    message: str = Field(min_length=1, max_length=5000)
    consent: Literal[True]
    consent_notice_version_id: UUID
    source_page: str = Field(max_length=500)
    honeypot: str = Field(default="", max_length=200)
    turnstile_token: str

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        return validate_display_name(
            value, required_message="This field is required."
        )

    @field_validator("message")
    @classmethod
    def trimmed_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field is required.")
        return value

    @field_validator("company")
    @classmethod
    def trimmed_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip()
        if not EMAIL_PATTERN.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("source_page")
    @classmethod
    def trimmed_source_page(cls, value: str) -> str:
        return value.strip()


class EnquiryCreated(BaseModel):
    status: Literal["received"] = "received"


class EnquiryNote(BaseModel):
    id: UUID
    body: str
    author: UserSummary | None
    created_at: datetime


class EnquiryNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=5000)

    @field_validator("body")
    @classmethod
    def trimmed_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a note.")
        return value


class EnquiryDetail(BaseModel):
    id: UUID
    name: str
    email: str
    company: str | None
    service_id: UUID | None
    service_label: str
    message: str
    source_page: str
    consent_notice_version_label: str
    status: EnquiryStatus
    first_replied_at: datetime | None
    created_at: datetime
    notes: list[EnquiryNote] = Field(default_factory=list)


class EnquiryList(BaseModel):
    items: list[EnquiryDetail]
    next_cursor: str | None


class EnquiryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: EnquiryStatus | None = None
    first_replied_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def require_a_change(self) -> "EnquiryPatch":
        if not self.model_fields_set:
            raise ValueError("Provide status, first_replied_at or both.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("Status cannot be null.")
        return self
