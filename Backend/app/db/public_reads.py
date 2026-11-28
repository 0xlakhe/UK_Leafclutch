"""Canonical SQL fragments for public reads; no public database role is granted access."""

ACTIVE_APPROVAL_PREDICATE = """
a.revoked_at IS NULL
AND a.approved_on <= (now() AT TIME ZONE 'Europe/London')::date
AND (a.expires_on IS NULL OR a.expires_on >= (now() AT TIME ZONE 'Europe/London')::date)
"""

PUBLIC_PROJECTS_WHERE = f"""
p.deleted_at IS NULL
AND EXISTS (
    SELECT 1 FROM approvals AS a
    WHERE a.project_version_id = v.id AND {ACTIVE_APPROVAL_PREDICATE}
)
"""

PUBLIC_PROOF_ITEMS_WHERE = f"""
p.deleted_at IS NULL
AND EXISTS (
    SELECT 1 FROM approvals AS a
    WHERE a.proof_item_version_id = v.id AND {ACTIVE_APPROVAL_PREDICATE}
)
"""

PUBLIC_PROJECTS_SQL = f"""
SELECT p.id, p.slug, p.published_sort_order, v.*
FROM projects AS p
JOIN project_versions AS v
  ON v.id = p.published_version_id AND v.project_id = p.id
WHERE {PUBLIC_PROJECTS_WHERE}
ORDER BY p.published_sort_order, p.id
"""

PUBLIC_PROOF_ITEMS_SQL = f"""
SELECT p.id, p.kind, p.published_sort_order, v.*
FROM proof_items AS p
JOIN proof_item_versions AS v
  ON v.id = p.published_version_id AND v.proof_item_id = p.id
WHERE {PUBLIC_PROOF_ITEMS_WHERE}
ORDER BY p.published_sort_order, p.id
"""
