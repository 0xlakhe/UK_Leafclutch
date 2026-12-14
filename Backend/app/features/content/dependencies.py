"""Content publishing dependency."""

from __future__ import annotations

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.features.content.revalidation import Revalidator, build_revalidator


def get_revalidator(settings: Settings = Depends(get_settings)) -> Revalidator:
    """The private Next.js hook, or a logged no-op when it is unconfigured."""
    return build_revalidator(settings)
