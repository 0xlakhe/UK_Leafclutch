"""Published-only queries behind the public content reads.

The three public endpoints never receive a session and never touch drafts,
deleted identities, audit rows, user profiles or private evidence. Ordering is
the published order; approval predicates use the date rules in
``docs/schema.md`` (Europe/London civil dates).
"""

from __future__ import annotations

import logging
from urllib.parse import quote
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import APIError
from app.db.public_reads import PUBLIC_PROJECTS_WHERE, PUBLIC_PROOF_ITEMS_WHERE
from app.features.content.payloads import (
    FooterLink,
    WorkingHour,
    footer_links_adapter,
    proof_payload_adapter,
    section_payload_adapter,
    working_hours_adapter,
)
from app.schemas.public_content import (
    FAQ,
    LEGAL_PAGE_KEYS,
    ClientLogo,
    Landing,
    LegalLink,
    LegalPage,
    MediaRef,
    PageSection,
    PrivacyNoticeRef,
    ProjectMediaPublic,
    ProjectPublic,
    ProofFigure,
    PublicSEODefaults,
    ServiceCategoryPublic,
    ServiceGroup,
    ServicePublic,
    SiteSettingsPublic,
    Testimonial,
)

logger = logging.getLogger(__name__)

PUBLISHED_SITE_SETTINGS_SQL = """
SELECT v.legal_name,
       v.country_of_incorporation,
       v.geographic_address,
       v.contact_email,
       v.phone,
       v.home_registry,
       v.registration_number,
       v.head_office_location,
       v.legal_form,
       v.limited_liability_status,
       v.insolvency_information,
       v.vat_number,
       v.working_hours,
       v.footer_links,
       v.seo_defaults
FROM site_settings AS s
JOIN site_setting_versions AS v
  ON v.id = s.published_version_id
 AND v.site_settings_id = s.id
WHERE s.settings_key = 'site'
  AND s.deleted_at IS NULL
"""

PUBLISHED_LEGAL_LINKS_SQL = """
SELECT lp.page_key,
       lp.slug,
       lv.title,
       lv.version_number,
       lv.id AS version_id
FROM legal_pages AS lp
JOIN legal_page_versions AS lv
  ON lv.id = lp.published_version_id
 AND lv.legal_page_id = lp.id
WHERE lp.deleted_at IS NULL
  AND lv.approver_id IS NOT NULL
  AND lv.approved_at IS NOT NULL
"""

PUBLISHED_SECTIONS_SQL = """
SELECT ps.section_key,
       ps.position,
       pv.payload
FROM page_sections AS ps
JOIN page_section_versions AS pv
  ON pv.id = ps.published_version_id
 AND pv.page_section_id = ps.id
WHERE ps.deleted_at IS NULL
ORDER BY ps.position, ps.id
"""

PUBLISHED_CATEGORIES_SQL = """
SELECT c.id,
       c.slug,
       cv.name,
       cv.description
FROM service_categories AS c
JOIN service_category_versions AS cv
  ON cv.id = c.published_version_id
 AND cv.service_category_id = c.id
WHERE c.deleted_at IS NULL
ORDER BY c.published_sort_order, c.id
"""

PUBLISHED_SERVICES_SQL = """
SELECT s.id,
       s.slug,
       sv.service_category_id,
       sv.title,
       sv.short_description,
       sv.icon_media_id
FROM services AS s
JOIN service_versions AS sv
  ON sv.id = s.published_version_id
 AND sv.service_id = s.id
WHERE s.deleted_at IS NULL
ORDER BY s.published_sort_order, s.id
"""

PUBLIC_MEDIA_SQL = """
SELECT id,
       bucket,
       object_key,
       alt_text,
       width,
       height
FROM media
WHERE visibility = 'public'
  AND deleted_at IS NULL
  AND id IN :ids
"""

FEATURED_PROJECTS_SQL = f"""
SELECT p.id AS project_id,
       p.slug,
       v.id AS version_id,
       v.service_category_id,
       v.title,
       v.client_need,
       v.work_done,
       v.result,
       v.technologies
FROM projects AS p
JOIN project_versions AS v
  ON v.id = p.published_version_id
 AND v.project_id = p.id
WHERE {PUBLIC_PROJECTS_WHERE}
ORDER BY p.published_sort_order, p.id
LIMIT 6
"""

PROJECT_MEDIA_SQL = """
SELECT project_version_id,
       role,
       media_id
FROM project_media
WHERE project_version_id IN :versions
ORDER BY CASE role WHEN 'cover' THEN 0 ELSE 1 END, sort_order, id
"""

PUBLISHED_PROOF_ITEMS_SQL = f"""
SELECT p.id AS proof_item_id,
       p.kind,
       v.id AS version_id,
       v.media_id,
       v.payload
FROM proof_items AS p
JOIN proof_item_versions AS v
  ON v.id = p.published_version_id
 AND v.proof_item_id = p.id
WHERE {PUBLIC_PROOF_ITEMS_WHERE}
ORDER BY p.published_sort_order, p.id
"""

PUBLISHED_FAQS_SQL = """
SELECT f.id,
       fv.question,
       fv.answer
FROM faqs AS f
JOIN faq_versions AS fv
  ON fv.id = f.published_version_id
 AND fv.faq_id = f.id
WHERE f.deleted_at IS NULL
ORDER BY f.published_sort_order, f.id
"""

PUBLISHED_LEGAL_PAGE_SQL = """
SELECT lp.page_key,
       lp.slug,
       lv.title,
       lv.body,
       lv.version_number,
       lv.effective_on
FROM legal_pages AS lp
JOIN legal_page_versions AS lv
  ON lv.id = lp.published_version_id
 AND lv.legal_page_id = lp.id
WHERE lp.page_key = :key
  AND lp.deleted_at IS NULL
  AND lv.approver_id IS NOT NULL
  AND lv.approved_at IS NOT NULL
"""


def legal_path(slug: str) -> str:
    """Public legal routes are the fixed top-level slug paths."""
    return f"/{slug}"


_LEGAL_ORDER: dict[str, int] = {
    key: index for index, key in enumerate(LEGAL_PAGE_KEYS)
}


def _legal_order(page_key: str) -> int:
    return _LEGAL_ORDER.get(page_key, len(LEGAL_PAGE_KEYS))


def _published_hours(value: object) -> list[WorkingHour]:
    try:
        return working_hours_adapter.validate_python(value).root
    except ValidationError:
        logger.warning(
            "published site settings field is invalid field=working_hours"
        )
        return []


def _published_footer_links(value: object) -> list[FooterLink]:
    try:
        return footer_links_adapter.validate_python(value).root
    except ValidationError:
        logger.warning(
            "published site settings field is invalid field=footer_links"
        )
        return []


async def load_published_site_settings(session: AsyncSession) -> SiteSettingsPublic:
    row = (await session.execute(text(PUBLISHED_SITE_SETTINGS_SQL))).mappings().first()
    if row is None:
        raise APIError(404, "not_found")

    legal_rows = (
        (await session.execute(text(PUBLISHED_LEGAL_LINKS_SQL))).mappings().all()
    )
    legal_rows = sorted(legal_rows, key=lambda item: _legal_order(item["page_key"]))

    legal_pages = [
        LegalLink(
            key=item["page_key"],
            slug=item["slug"],
            title=item["title"],
            path=legal_path(item["slug"]),
        )
        for item in legal_rows
    ]
    privacy = next(
        (item for item in legal_rows if item["page_key"] == "privacy"), None
    )
    privacy_notice = (
        PrivacyNoticeRef(
            version_id=privacy["version_id"],
            version_label=f"Version {privacy['version_number']}",
            title=privacy["title"],
            path=legal_path(privacy["slug"]),
        )
        if privacy is not None
        else None
    )

    return SiteSettingsPublic(
        legal_name=row["legal_name"],
        country_of_incorporation=row["country_of_incorporation"],
        geographic_address=row["geographic_address"],
        contact_email=row["contact_email"],
        phone=row["phone"],
        home_registry=row["home_registry"],
        registration_number=row["registration_number"],
        head_office_location=row["head_office_location"],
        legal_form=row["legal_form"],
        limited_liability_status=row["limited_liability_status"],
        insolvency_information=row["insolvency_information"],
        vat_number=row["vat_number"],
        working_hours=_published_hours(row["working_hours"]),
        footer_links=_published_footer_links(row["footer_links"]),
        legal_pages=legal_pages,
        privacy_notice=privacy_notice,
        seo_defaults=await _load_seo_defaults(session),
    )


def public_media_url(bucket: str, object_key: str) -> str:
    base = (get_settings().supabase_url or "").rstrip("/")
    path = (
        "/storage/v1/object/public/"
        f"{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    )
    return f"{base}{path}"


def _media_ref(row) -> MediaRef | None:
    alt_text = row["alt_text"]
    if not isinstance(alt_text, str) or not alt_text.strip():
        return None
    return MediaRef(
        id=row["id"],
        url=public_media_url(row["bucket"], row["object_key"]),
        alt=alt_text,
        width=row["width"],
        height=row["height"],
    )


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


async def load_published_landing(session: AsyncSession) -> Landing:
    rows = (await session.execute(text(PUBLISHED_SECTIONS_SQL))).mappings().all()
    sections: list[PageSection] = []
    for row in rows:
        try:
            payload = section_payload_adapter.validate_python(row["payload"])
        except ValidationError:
            logger.warning(
                "public page section skipped section_key=%s reason=invalid_payload",
                row["section_key"],
            )
            continue
        if payload.section_key != row["section_key"]:
            logger.warning(
                "public page section skipped section_key=%s reason=key_mismatch",
                row["section_key"],
            )
            continue
        sections.append(
            PageSection(
                key=row["section_key"],
                position=row["position"],
                payload=payload,
            )
        )

    figures, testimonials, logos = await _load_proof_items(session)
    section_media_ids = {
        media_id
        for section in sections
        if (media_id := getattr(section.payload, "media_id", None)) is not None
    }
    section_media = await _load_public_media(session, section_media_ids)
    for section in sections:
        media_id = getattr(section.payload, "media_id", None)
        if media_id is not None and media_id not in section_media:
            logger.warning(
                "public page section media omitted section_key=%s reason=not_public",
                section.key,
            )
            setattr(section.payload, "media_id", None)

    return Landing(
        seo=await _load_seo_defaults(session),
        sections=sections,
        services=await _load_service_groups(session),
        featured_projects=await _load_featured_projects(session),
        proof_figures=figures,
        testimonials=testimonials,
        client_logos=logos,
        faqs=await _load_faqs(session),
    )
