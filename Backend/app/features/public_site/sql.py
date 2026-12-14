"""Published-only SQL used by the public content reads."""

from __future__ import annotations

from app.db.public_reads import PUBLIC_PROJECTS_WHERE, PUBLIC_PROOF_ITEMS_WHERE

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
