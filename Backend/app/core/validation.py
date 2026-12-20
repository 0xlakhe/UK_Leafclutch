"""Shared validation for human display names."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, Field

# C0 controls (NUL through US) and DEL are unsafe in an email subject or text
# body. Normal Unicode letters, marks, punctuation and emoji stay valid.
_ASCII_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


def validate_display_name(
    value: str, *, required_message: str = "Enter a name."
) -> str:
    """Trim a display name, require content and reject ASCII controls."""
    value = value.strip()
    if not value:
        raise ValueError(required_message)
    if _ASCII_CONTROL_CHARACTERS.search(value):
        raise ValueError("Remove control characters from the name.")
    return value


DisplayName = Annotated[
    str,
    Field(min_length=1, max_length=200),
    AfterValidator(validate_display_name),
]
