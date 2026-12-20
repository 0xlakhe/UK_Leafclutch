"""Published Site settings projection over the published-read seam."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.features.public_site import published
from app.features.public_site.schemas import SiteSettingsPublic


async def load_published_site_settings(
    session: AsyncSession,
) -> SiteSettingsPublic:
    settings = await published.load_published_site_settings(session)
    if settings is None:
        raise APIError(404, "not_found")
    return settings
