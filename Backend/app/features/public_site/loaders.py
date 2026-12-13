"""Published-only row loaders for landing content."""

from __future__ import annotations

import logging
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.features.content.payloads import proof_payload_adapter
from app.features.public_site.helpers import _media_ref
from app.features.public_site.schemas import (
    FAQ,
    ClientLogo,
    MediaRef,
    ProjectMediaPublic,
    ProjectPublic,
    ProofFigure,
    PublicSEODefaults,
    ServiceCategoryPublic,
    ServiceGroup,
    ServicePublic,
    Testimonial,
)
from app.features.public_site.sql import (
    FEATURED_PROJECTS_SQL,
    PROJECT_MEDIA_SQL,
    PUBLIC_MEDIA_SQL,
    PUBLISHED_CATEGORIES_SQL,
    PUBLISHED_FAQS_SQL,
    PUBLISHED_PROOF_ITEMS_SQL,
    PUBLISHED_SERVICES_SQL,
)

logger = logging.getLogger(__name__)

async def _load_public_media(
    session: AsyncSession, media_ids: set[UUID]
) -> dict[UUID, MediaRef]:
    if not media_ids:
        return {}
    statement = text(PUBLIC_MEDIA_SQL).bindparams(
        bindparam("ids", expanding=True)
    )
    rows = (
        await session.execute(statement, {"ids": sorted(media_ids)})
    ).mappings().all()
    refs: dict[UUID, MediaRef] = {}
    for row in rows:
        ref = _media_ref(row)
        if ref is not None:
            refs[row["id"]] = ref
    return refs


async def _load_published_categories(
    session: AsyncSession,
) -> list[ServiceCategoryPublic]:
    rows = (await session.execute(text(PUBLISHED_CATEGORIES_SQL))).mappings().all()
    return [
        ServiceCategoryPublic(
            id=row["id"],
            slug=row["slug"],
            name=row["name"],
            description=row["description"],
        )
        for row in rows
    ]


async def _load_service_groups(session: AsyncSession) -> list[ServiceGroup]:
    groups = {
        category.id: ServiceGroup(category=category, items=[])
        for category in await _load_published_categories(session)
    }

    service_rows = (
        await session.execute(text(PUBLISHED_SERVICES_SQL))
    ).mappings().all()
    media = await _load_public_media(
        session,
        {
            row["icon_media_id"]
            for row in service_rows
            if row["icon_media_id"] is not None
        },
    )
    for row in service_rows:
        group = groups.get(row["service_category_id"])
        if group is None:
            continue
        group.items.append(
            ServicePublic(
                id=row["id"],
                slug=row["slug"],
                title=row["title"],
                short_description=row["short_description"],
                icon=media.get(row["icon_media_id"]),
            )
        )
    return [group for group in groups.values() if group.items]


async def _load_featured_projects(session: AsyncSession) -> list[ProjectPublic]:
    rows = (await session.execute(text(FEATURED_PROJECTS_SQL))).mappings().all()
    categories = {
        category.id: category
        for category in await _load_published_categories(session)
    }
    version_ids = [row["version_id"] for row in rows]
    media_rows = (
        (
            await session.execute(
                text(PROJECT_MEDIA_SQL).bindparams(
                    bindparam("versions", expanding=True)
                ),
                {"versions": version_ids},
            )
        )
        .mappings()
        .all()
        if version_ids
        else []
    )
    media = await _load_public_media(
        session, {row["media_id"] for row in media_rows}
    )

    projects: list[ProjectPublic] = []
    for row in rows:
        project_media = []
        for item in media_rows:
            if item["project_version_id"] != row["version_id"]:
                continue
            ref = media.get(item["media_id"])
            if ref is None:
                continue
            project_media.append(ProjectMediaPublic(role=item["role"], media=ref))
        projects.append(
            ProjectPublic(
                id=row["project_id"],
                slug=row["slug"],
                title=row["title"],
                client_need=row["client_need"],
                work_done=row["work_done"],
                result=row["result"],
                technologies=row["technologies"],
                category=categories.get(row["service_category_id"]),
                media=project_media,
            )
        )
    return projects


async def _load_proof_items(
    session: AsyncSession,
) -> tuple[list[ProofFigure], list[Testimonial], list[ClientLogo]]:
    rows = (
        await session.execute(text(PUBLISHED_PROOF_ITEMS_SQL))
    ).mappings().all()
    media = await _load_public_media(
        session,
        {
            row["media_id"]
            for row in rows
            if row["kind"] == "logo" and row["media_id"] is not None
        },
    )

    figures: list[ProofFigure] = []
    testimonials: list[Testimonial] = []
    logos: list[ClientLogo] = []
    for row in rows:
        try:
            payload = proof_payload_adapter.validate_python(row["payload"])
        except ValidationError:
            logger.warning(
                "public proof item skipped proof_item_id=%s reason=invalid_payload",
                row["proof_item_id"],
            )
            continue
        if payload.kind != row["kind"]:
            logger.warning(
                "public proof item skipped proof_item_id=%s reason=kind_mismatch",
                row["proof_item_id"],
            )
            continue
        if payload.kind == "figure":
            figures.append(
                ProofFigure(
                    id=row["proof_item_id"],
                    value=payload.value,
                    label=payload.label,
                    context=payload.context,
                )
            )
        elif payload.kind == "testimonial":
            testimonials.append(
                Testimonial(
                    id=row["proof_item_id"],
                    quote=payload.quote,
                    attribution_name=payload.attribution_name,
                    attribution_role=payload.attribution_role,
                    attribution_organisation=payload.attribution_organisation,
                )
            )
        else:
            logo_media = media.get(row["media_id"])
            if logo_media is None:
                logger.warning(
                    "public proof item skipped proof_item_id=%s reason=no_public_media",
                    row["proof_item_id"],
                )
                continue
            logos.append(
                ClientLogo(
                    id=row["proof_item_id"],
                    organisation_name=payload.organisation_name,
                    website_url=payload.website_url,
                    media=logo_media,
                )
            )
    return figures, testimonials, logos


async def _load_faqs(session: AsyncSession) -> list[FAQ]:
    rows = (await session.execute(text(PUBLISHED_FAQS_SQL))).mappings().all()
    return [
        FAQ(id=row["id"], question=row["question"], answer=row["answer"])
        for row in rows
    ]


async def _load_seo_defaults(session: AsyncSession) -> PublicSEODefaults:
    raw = await session.scalar(
        text(
            "SELECT v.seo_defaults "
            "FROM site_settings AS s "
            "JOIN site_setting_versions AS v "
            "  ON v.id = s.published_version_id "
            " AND v.site_settings_id = s.id "
            "WHERE s.settings_key = 'site' AND s.deleted_at IS NULL"
        )
    )
    if not isinstance(raw, dict):
        return PublicSEODefaults()
    try:
        defaults = PublicSEODefaults.model_validate(raw)
    except ValidationError:
        logger.warning("public seo defaults are invalid; using empty defaults")
        return PublicSEODefaults()
    media_id = defaults.default_social_image_media_id
    if media_id is not None:
        media = await _load_public_media(session, {media_id})
        ref = media.get(media_id)
        if ref is None:
            logger.warning(
                "public seo default social image is not public; omitted"
            )
            defaults.default_social_image_media_id = None
        elif (get_settings().supabase_url or "").strip():
            # A relative path is not a valid Open Graph URL; only emit an
            # absolute URL built from the public media reference.
            defaults.default_social_image_url = ref.url
    return defaults
