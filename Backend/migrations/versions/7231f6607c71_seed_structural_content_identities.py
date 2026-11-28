"""seed structural content identities

Revision ID: 7231f6607c71
Revises: 0e53351bd321
Create Date: 2026-11-28 11:54:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "7231f6607c71"
down_revision: Union[str, None] = "0e53351bd321"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SECTIONS = (
    ("hero", 1, "01a220c2-a3a6-7b6c-a3b2-f6d5e047f525"),
    ("proof_figures", 2, "01a220c2-a3a6-7712-9c99-a490f3f7d958"),
    ("services", 3, "01a220c2-a3a6-78eb-90ae-5aec2255b8f3"),
    ("not_sure", 4, "01a220c2-a3a6-7bbd-a246-80dde3a7d10c"),
    ("featured_work", 5, "01a220c2-a3a6-7dab-a823-396edfff3250"),
    ("how_we_work", 6, "01a220c2-a3a6-747e-a39d-3e2083692deb"),
    ("about", 7, "01a220c2-a3a6-7aa9-9763-fb730c785860"),
    ("testimonials", 8, "01a220c2-a3a6-7153-8082-1ad1cb997eab"),
    ("faqs", 9, "01a220c2-a3a6-7753-b252-57f6f93b670d"),
    ("contact", 10, "01a220c2-a3a6-7925-9ad2-d6fc4d2a940c"),
)
LEGAL_PAGES = (
    ("privacy", "01a220c2-a3a6-76af-b9ff-315977990182"),
    ("cookies", "01a220c2-a3a6-7fec-b5c2-e2d166eada3c"),
    ("terms", "01a220c2-a3a6-780f-acb7-d2a76054ed55"),
    ("accessibility", "01a220c2-a3a6-71c4-825c-a0e829a4f45b"),
)


def upgrade() -> None:
    for key, position, identity_id in SECTIONS:
        op.execute(
            f"INSERT INTO page_sections (id, section_key, position) "
            f"VALUES ('{identity_id}', '{key}', {position})"
        )
    for key, identity_id in LEGAL_PAGES:
        op.execute(
            f"INSERT INTO legal_pages (id, page_key, slug) "
            f"VALUES ('{identity_id}', '{key}', '{key}')"
        )
    op.execute(
        "INSERT INTO site_settings (id, settings_key) "
        "VALUES ('01a220c2-a3a6-7cf5-bcdd-419696e5da88', 'site')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM site_settings WHERE settings_key = 'site'")
    op.execute("DELETE FROM legal_pages WHERE page_key IN ('privacy', 'cookies', 'terms', 'accessibility')")
    op.execute("DELETE FROM page_sections WHERE section_key IN ('hero', 'proof_figures', 'services', 'not_sure', 'featured_work', 'how_we_work', 'about', 'testimonials', 'faqs', 'contact')")
