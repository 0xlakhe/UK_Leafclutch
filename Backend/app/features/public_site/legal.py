"""Published Legal page projection over the published-read seam."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.features.public_site import published
from app.features.public_site.schemas import LEGAL_PAGE_KEYS, LegalPage


async def load_published_legal_page(
    session: AsyncSession, key: str
) -> LegalPage:
    if key not in LEGAL_PAGE_KEYS:
        raise APIError(404, "not_found")
    page = await published.load_published_legal_page(session, key)
    if page is None:
        raise APIError(404, "not_found")
    return page
