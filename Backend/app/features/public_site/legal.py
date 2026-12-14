"""Published legal pages and legal route helpers."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.features.public_site.loaders import _load_seo_defaults
from app.features.public_site.schemas import LEGAL_PAGE_KEYS, LegalPage
from app.features.public_site.sql import PUBLISHED_LEGAL_PAGE_SQL


def legal_path(slug: str) -> str:
    """Public legal routes are the fixed top-level slug paths."""
    return f"/{slug}"


_LEGAL_ORDER: dict[str, int] = {
    key: index for index, key in enumerate(LEGAL_PAGE_KEYS)
}


def _legal_order(page_key: str) -> int:
    return _LEGAL_ORDER.get(page_key, len(LEGAL_PAGE_KEYS))


async def load_published_legal_page(
    session: AsyncSession, key: str
) -> LegalPage:
    if key not in LEGAL_PAGE_KEYS:
        raise APIError(404, "not_found")
    row = (
        (
            await session.execute(
                text(PUBLISHED_LEGAL_PAGE_SQL), {"key": key}
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise APIError(404, "not_found")
    return LegalPage(
        key=row["page_key"],
        slug=row["slug"],
        title=row["title"],
        body=row["body"],
        version_number=row["version_number"],
        effective_on=row["effective_on"],
        seo=await _load_seo_defaults(session),
    )
