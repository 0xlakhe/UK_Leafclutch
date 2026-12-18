"""Assemble the published Landing page projection over the published-read seam."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.public_site import published
from app.features.public_site.schemas import Landing


async def load_published_landing(session: AsyncSession) -> Landing:
    figures, testimonials, logos = await published.load_published_proof_items(session)
    return Landing(
        seo=await published.load_published_seo_defaults(session),
        sections=await published.load_published_sections(session),
        services=await published.load_published_service_groups(session),
        featured_projects=await published.load_published_projects(session),
        proof_figures=figures,
        testimonials=testimonials,
        client_logos=logos,
        faqs=await published.load_published_faqs(session),
    )
