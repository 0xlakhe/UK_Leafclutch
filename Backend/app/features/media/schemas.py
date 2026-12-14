"""Pydantic v2 schemas for the admin media contract."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.features.users.schemas import UserSummary

Visibility = Literal["public", "private"]
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


def _clean_filename(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Enter a file name.")
    if "/" in value or "\\" in value or CONTROL_CHARACTERS.search(value):
        raise ValueError("Enter a file name without a path.")
    if len(value) > 255:
        raise ValueError("The file name is too long.")
    return value


def _clean_mime_type(value: str) -> str:
    value = value.strip().lower()
    if not value or CONTROL_CHARACTERS.search(value) or len(value) > 255:
        raise ValueError("Enter a valid content type.")
    return value


def _clean_alt_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class MediaUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str
    mime_type: str
    byte_size: int = Field(ge=1)
    visibility: Visibility
    alt_text: str | None = Field(default=None, max_length=1000)

    @field_validator("filename")
    @classmethod
    def valid_filename(cls, value: str) -> str:
        return _clean_filename(value)

    @field_validator("mime_type")
    @classmethod
    def valid_mime_type(cls, value: str) -> str:
        return _clean_mime_type(value)

    @field_validator("alt_text")
    @classmethod
    def clean_alt_text(cls, value: str | None) -> str | None:
        return _clean_alt_text(value)


class MediaUploadResponse(BaseModel):
    bucket: str
    object_key: str
    upload_url: str
    method: Literal["PUT"]
    headers: dict[str, str]
    expires_at: datetime


class MediaCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket: str = Field(min_length=1, max_length=100)
    object_key: str = Field(min_length=1, max_length=255)
    original_filename: str
    mime_type: str
    byte_size: int = Field(ge=1)
    checksum: str = Field(min_length=1, max_length=256)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    alt_text: str | None = Field(default=None, max_length=1000)
    visibility: Visibility

    @field_validator("original_filename")
    @classmethod
    def valid_filename(cls, value: str) -> str:
        return _clean_filename(value)

    @field_validator("mime_type")
    @classmethod
    def valid_mime_type(cls, value: str) -> str:
        return _clean_mime_type(value)

    @field_validator("alt_text")
    @classmethod
    def clean_alt_text(cls, value: str | None) -> str | None:
        return _clean_alt_text(value)


class MediaPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alt_text: str | None = Field(default=None, max_length=1000)
    visibility: Visibility | None = None
    original_filename: str | None = None
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)

    @field_validator("alt_text")
    @classmethod
    def clean_alt_text(cls, value: str | None) -> str | None:
        return _clean_alt_text(value)

    @field_validator("original_filename")
    @classmethod
    def valid_filename(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_filename(value)

    @model_validator(mode="after")
    def require_a_change(self) -> "MediaPatch":
        if not self.model_fields_set:
            raise ValueError("Provide a metadata field to change.")
        if "visibility" in self.model_fields_set and self.visibility is None:
            raise ValueError("Visibility cannot be null.")
        if (
            "original_filename" in self.model_fields_set
            and self.original_filename is None
        ):
            raise ValueError("The file name cannot be null.")
        return self


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bucket: str
    object_key: str
    original_filename: str
    mime_type: str
    byte_size: int
    width: int | None
    height: int | None
    checksum: str
    alt_text: str | None
    visibility: Visibility
    uploader: UserSummary | None
    created_at: datetime
    deleted_at: datetime | None


class MediaList(BaseModel):
    items: list[MediaOut]
    next_cursor: str | None = None


class SignedUrl(BaseModel):
    url: str
    expires_at: datetime | None
