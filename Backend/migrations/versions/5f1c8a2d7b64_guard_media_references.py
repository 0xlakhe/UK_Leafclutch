"""guard editorial media references against soft deletion

Revision ID: 5f1c8a2d7b64
Revises: 9b7d2e4a6c1f
Create Date: 2026-11-28 22:00:00

Every editorial reference to ``media`` takes a shared row lock and rejects a
soft-deleted row. A media soft delete takes ``FOR UPDATE`` on the same row, so
the two transactions serialise: whichever arrives second sees the committed
state. Approval evidence keeps its own ``guard_evidence_media`` trigger.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "5f1c8a2d7b64"
down_revision: Union[str, None] = "9b7d2e4a6c1f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GUARD_FUNCTION = r"""
CREATE OR REPLACE FUNCTION guard_media_reference() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    referenced_media uuid;
BEGIN
    IF TG_TABLE_NAME = 'page_section_versions' THEN
        referenced_media := NULLIF(NEW.payload ->> 'media_id', '')::uuid;
    ELSIF TG_TABLE_NAME = 'site_setting_versions' THEN
        referenced_media := NULLIF(
            NEW.seo_defaults ->> 'default_social_image_media_id', ''
        )::uuid;
    ELSIF TG_TABLE_NAME = 'project_media' THEN
        referenced_media := NEW.media_id;
    ELSIF TG_TABLE_NAME = 'proof_item_versions' THEN
        referenced_media := NEW.media_id;
    ELSIF TG_TABLE_NAME = 'service_versions' THEN
        referenced_media := NEW.icon_media_id;
    ELSIF TG_TABLE_NAME = 'product_versions' THEN
        referenced_media := NEW.cover_media_id;
    END IF;

    IF referenced_media IS NULL THEN
        RETURN NEW;
    END IF;

    PERFORM 1 FROM media
    WHERE id = referenced_media AND deleted_at IS NULL
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'media % cannot be referenced because it is deleted',
            referenced_media;
    END IF;

    RETURN NEW;
END;
$$;
"""

TRIGGERS = (
    "project_media",
    "proof_item_versions",
    "service_versions",
    "product_versions",
    "page_section_versions",
    "site_setting_versions",
)


def upgrade() -> None:
    op.execute(GUARD_FUNCTION)
    for table in TRIGGERS:
        op.execute(
            f"""
            CREATE TRIGGER {table}_media_reference_guard
            BEFORE INSERT ON {table}
            FOR EACH ROW EXECUTE FUNCTION guard_media_reference();
            """
        )


def downgrade() -> None:
    for table in TRIGGERS:
        op.execute(
            f"DROP TRIGGER IF EXISTS {table}_media_reference_guard ON {table}"
        )
    op.execute("DROP FUNCTION IF EXISTS guard_media_reference()")
