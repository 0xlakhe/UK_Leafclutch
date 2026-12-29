"""Development seed for the full demo dataset.

Run from ``Backend/``:

    # Local Docker PostgreSQL, local auth stub profiles and filesystem media.
    uv run python -m scripts.seed_dev --local --yes
    uv run python -m scripts.seed_dev --local --reset --yes

    # Hosted development Supabase project.
    uv run python -m scripts.seed_dev --yes
    uv run python -m scripts.seed_dev --reset --yes

The seed is development-only and fail-closed. It refuses any ``APP_ENV`` other
than ``development``. Hosted mode requires a Supabase host matching the project
named by ``SUPABASE_URL``. ``--local`` ignores ``.env``, targets localhost
PostgreSQL only, and strips Supabase, storage, email and revalidation provider
settings before writing. Neither mode prints a database URL, key or password.

Content uses deterministic UUIDv5 ids and ``sample-`` slugs. A second run skips
existing rows and uploads; ``--reset`` removes the seed-owned rows and restores
the fixed-identity pointers that the seed replaced. Versions are append-only by
database design, so reset leaves immutable version rows in place and hides them
by soft-deleting the seed identities. Non-seed rows and staff profiles are
never deleted.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import struct
import sys
import zlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlparse
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import ARRAY, String, bindparam, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.adapters.supabase_admin import (
    HttpSupabaseAdminClient,
    SupabaseAdminError,
    SupabaseUserExistsError,
)
from app.core.config import Settings, get_settings
from app.db.ids import uuid7

SEED_NAMESPACE = UUID("7b1c9f60-6f3a-4a1e-9f65-2d4b8a7c1e30")
SEED_ADMIN_EMAIL = "seed.admin@leafclutch.test"
SEED_ADMIN_NAME = "Seed Admin"
SEED_EDITOR_EMAIL = "seed.editor@leafclutch.test"
SEED_EDITOR_NAME = "Seed Editor"
LOCAL_SEED_DATABASE_URL = (
    "postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch"
)
LOCAL_SEED_DATABASE_URL_ENV = "LEAFCLUTCH_LOCAL_SEED_DATABASE_URL"
LOCAL_SEED_MEDIA_DIR_ENV = "LEAFCLUTCH_LOCAL_SEED_MEDIA_DIR"
_LOCAL_DATABASE_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
SEED_AUDIT_ACTION = "development.seed"
SEED_AUDIT_ENTITY = "development_seed"
SAMPLE_APPROVAL = "Sample permission record — development only"
SAMPLE_MARK = "SAMPLE"
LEGAL_KEYS = ("privacy", "cookies", "terms", "accessibility")
SECTION_IDS = {
    "hero": UUID("01a220c2-a3a6-7b6c-a3b2-f6d5e047f525"),
    "proof_figures": UUID("01a220c2-a3a6-7712-9c99-a490f3f7d958"),
    "services": UUID("01a220c2-a3a6-78eb-90ae-5aec2255b8f3"),
    "not_sure": UUID("01a220c2-a3a6-7bbd-a246-80dde3a7d10c"),
    "featured_work": UUID("01a220c2-a3a6-7dab-a823-396edfff3250"),
    "how_we_work": UUID("01a220c2-a3a6-747e-a39d-3e2083692deb"),
    "about": UUID("01a220c2-a3a6-7aa9-9763-fb730c785860"),
    "testimonials": UUID("01a220c2-a3a6-7153-8082-1ad1cb997eab"),
    "faqs": UUID("01a220c2-a3a6-7753-b252-57f6f93b670d"),
    "contact": UUID("01a220c2-a3a6-7925-9ad2-d6fc4d2a940c"),
}
SECTION_ORDER = tuple(SECTION_IDS)
LEGAL_IDS = {
    "privacy": UUID("01a220c2-a3a6-76af-b9ff-315977990182"),
    "cookies": UUID("01a220c2-a3a6-7fec-b5c2-e2d166eada3c"),
    "terms": UUID("01a220c2-a3a6-780f-acb7-d2a76054ed55"),
    "accessibility": UUID("01a220c2-a3a6-71c4-825c-a0e829a4f45b"),
}
SITE_SETTINGS_ID = UUID("01a220c2-a3a6-7cf5-bcdd-419696e5da88")


class SeedGuardError(Exception):
    """The environment is not safe for the development seed."""


class SeedError(Exception):
    """The seed cannot continue; the message is safe to show."""


def _seed_id(kind: str, value: str) -> UUID:
    return uuid5(SEED_NAMESPACE, f"{kind}:{value}")


def _sample_slug(value: str) -> str:
    return value if value.startswith("sample-") else f"sample-{value}"


# --- Placeholder media -------------------------------------------------------


def _glyph_rows() -> dict[str, tuple[str, ...]]:
    return {
        "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
        "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
        "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
        "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
        "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
        "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
        "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01111"),
        "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
        "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
        "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
        "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
        "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
        "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
        "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
        "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
        "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
        "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
        "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
        "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
        "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
        "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
        "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
        "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
        "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
        "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
        "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
        "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
        "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
        "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
        "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
        "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
        "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
        "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
        "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
        "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
        "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
        " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
        "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    }


_FONT = _glyph_rows()


def _png(width: int, height: int, pixels: list[bytearray]) -> bytes:
    raw = b"".join(b"\x00" + bytes(row) for row in pixels)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _new_image(width: int, height: int) -> list[bytearray]:
    pixels = [bytearray([245, 245, 245] * width) for _ in range(height)]
    border = max(2, min(width, height) // 80)
    grey = bytes((120, 120, 120))
    for y in range(height):
        for x in range(width):
            if (
                x < border
                or y < border
                or x >= width - border
                or y >= height - border
            ):
                offset = x * 3
                pixels[y][offset : offset + 3] = grey
    return pixels


def _draw_text(
    pixels: list[bytearray],
    width: int,
    height: int,
    text: str,
    *,
    scale: int,
    y: int,
    colour: tuple[int, int, int],
) -> None:
    glyph_width, spacing = 5, 1
    total = (len(text) * (glyph_width + spacing) - spacing) * scale
    x = max(0, (width - total) // 2)
    for character in text:
        glyph = _FONT.get(character.upper(), _FONT[" "])
        for row_index, bits in enumerate(glyph):
            for column_index, bit in enumerate(bits):
                if bit != "1":
                    continue
                for dy in range(scale):
                    py = y + row_index * scale + dy
                    if py >= height:
                        continue
                    for dx in range(scale):
                        px = x + column_index * scale + dx
                        if px >= width:
                            continue
                        offset = px * 3
                        pixels[py][offset : offset + 3] = bytes(colour)
        x += (glyph_width + spacing) * scale


def _placeholder_png(width: int, height: int, label: str) -> bytes:
    pixels = _new_image(width, height)
    main_scale = max(2, min(width // 40, height // 12))
    _draw_text(
        pixels,
        width,
        height,
        SAMPLE_MARK,
        scale=main_scale,
        y=max(8, height // 2 - main_scale * 4),
        colour=(170, 30, 30),
    )
    small_scale = max(1, main_scale // 3)
    _draw_text(
        pixels,
        width,
        height,
        label,
        scale=small_scale,
        y=min(height - small_scale * 8, height // 2 + main_scale * 4),
        colour=(60, 60, 60),
    )
    return _png(width, height, pixels)


def _sample_evidence_pdf() -> bytes:
    """A minimal one-page PDF that visibly marks the sample evidence."""
    title = b"SAMPLE EVIDENCE"
    body = b"Sample evidence - not a real client approval or permission record."
    stream = (
        b"BT /F1 24 Tf 72 720 Td (" + title + b") Tj ET\n"
        b"BT /F1 12 Tf 72 690 Td (" + body + b") Tj ET\n"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    document = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body_bytes in enumerate(objects, start=1):
        offsets.append(len(document))
        document += f"{number} 0 obj\n".encode("ascii") + body_bytes + b"\nendobj\n"

    xref_offset = len(document)
    document += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    document += b"0000000000 65535 f \n"
    for offset in offsets:
        document += f"{offset:010d} 00000 n \n".encode("ascii")
    document += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")
    return bytes(document)


# --- Dataset ----------------------------------------------------------------


@dataclass(frozen=True)
class SeedActors:
    admin_id: UUID
    editor_id: UUID


@dataclass(frozen=True)
class LocalActorSetup:
    actors: SeedActors
    created_admin: bool
    created_editor: bool


@dataclass(frozen=True)
class SeedMedia:
    media_id: UUID
    bucket: str
    object_key: str
    filename: str
    mime_type: str
    data: bytes
    width: int | None
    height: int | None
    alt_text: str | None
    visibility: str


@dataclass(frozen=True)
class SectionSeed:
    identity_id: UUID
    section_key: str
    position: int
    version_id: UUID
    payload: dict


@dataclass(frozen=True)
class CategorySeed:
    identity_id: UUID
    slug: str
    order: int
    version_id: UUID
    name: str
    description: str


@dataclass(frozen=True)
class ServiceSeed:
    identity_id: UUID
    slug: str
    order: int
    version_id: UUID
    category_id: UUID
    icon_media_id: UUID
    title: str
    short_description: str
    long_description: str


@dataclass(frozen=True)
class ProjectMediaSeed:
    id: UUID
    project_version_id: UUID
    media_id: UUID
    role: str
    sort_order: int


@dataclass(frozen=True)
class ProjectSeed:
    identity_id: UUID
    slug: str
    order: int
    version_id: UUID
    draft_version_id: UUID | None
    category_id: UUID
    title: str
    client_need: str
    work_done: str
    result: str
    technologies: tuple[str, ...]
    cover_media_id: UUID
    media: tuple[ProjectMediaSeed, ...]


@dataclass(frozen=True)
class ProofSeed:
    identity_id: UUID
    kind: str
    order: int
    version_id: UUID
    media_id: UUID | None
    payload: dict


@dataclass(frozen=True)
class FaqSeed:
    identity_id: UUID
    order: int
    version_id: UUID
    question: str
    answer: str


@dataclass(frozen=True)
class LegalSeed:
    identity_id: UUID
    page_key: str
    version_id: UUID
    title: str
    body: str
    effective_on: date


@dataclass(frozen=True)
class ProductSeed:
    identity_id: UUID
    slug: str
    order: int
    version_id: UUID
    name: str
    summary: str
    description: str
    cover_media_id: UUID
    draft_state: str = "draft"


@dataclass(frozen=True)
class ApprovalSeed:
    approval_id: UUID
    project_version_id: UUID | None
    proof_item_version_id: UUID | None
    evidence_media_id: UUID
    approved_by: str
    approved_on: date
    expires_on: date


@dataclass(frozen=True)
class SiteSettingsSeed:
    identity_id: UUID
    version_id: UUID
    legal_name: str
    country_of_incorporation: str
    geographic_address: str
    contact_email: str
    phone: str
    home_registry: str
    registration_number: str
    head_office_location: str
    legal_form: str
    limited_liability_status: str
    insolvency_information: str
    vat_number: str
    working_hours: list[dict]
    footer_links: list[dict]
    seo_defaults: dict


@dataclass(frozen=True)
class SeedDataset:
    actors: SeedActors | None
    media: tuple[SeedMedia, ...]
    sections: tuple[SectionSeed, ...]
    categories: tuple[CategorySeed, ...]
    services: tuple[ServiceSeed, ...]
    projects: tuple[ProjectSeed, ...]
    proof_items: tuple[ProofSeed, ...]
    faqs: tuple[FaqSeed, ...]
    legal_pages: tuple[LegalSeed, ...]
    products: tuple[ProductSeed, ...]
    approvals: tuple[ApprovalSeed, ...]
    site_settings: SiteSettingsSeed

    def ids(self) -> tuple[str, ...]:
        values: list[UUID] = []
        values.extend(media.media_id for media in self.media)
        values.extend(section.version_id for section in self.sections)
        for category in self.categories:
            values.extend((category.identity_id, category.version_id))
        for service in self.services:
            values.extend((service.identity_id, service.version_id))
        for project in self.projects:
            values.extend((project.identity_id, project.version_id))
            if project.draft_version_id is not None:
                values.append(project.draft_version_id)
            values.extend(item.id for item in project.media)
        for proof in self.proof_items:
            values.extend((proof.identity_id, proof.version_id))
        for faq in self.faqs:
            values.extend((faq.identity_id, faq.version_id))
        for legal in self.legal_pages:
            values.extend((legal.identity_id, legal.version_id))
        for product in self.products:
            values.extend((product.identity_id, product.version_id))
        values.extend(approval.approval_id for approval in self.approvals)
        values.extend((self.site_settings.identity_id, self.site_settings.version_id))
        return tuple(sorted(str(value) for value in values))

    def media_ids(self) -> tuple[str, ...]:
        return tuple(sorted(str(media.media_id) for media in self.media))

    def version_ids(self) -> tuple[str, ...]:
        values: list[UUID] = [self.site_settings.version_id]
        values.extend(section.version_id for section in self.sections)
        values.extend(category.version_id for category in self.categories)
        values.extend(service.version_id for service in self.services)
        for project in self.projects:
            values.append(project.version_id)
            if project.draft_version_id is not None:
                values.append(project.draft_version_id)
        values.extend(proof.version_id for proof in self.proof_items)
        values.extend(faq.version_id for faq in self.faqs)
        values.extend(legal.version_id for legal in self.legal_pages)
        values.extend(product.version_id for product in self.products)
        return tuple(sorted(str(value) for value in values))


def _image_media(
    key: str,
    *,
    bucket: str,
    filename: str,
    width: int,
    height: int,
    alt_text: str,
    label: str,
) -> SeedMedia:
    return SeedMedia(
        media_id=_seed_id("media", key),
        bucket=bucket,
        object_key=f"sample/media/{filename}",
        filename=filename,
        mime_type="image/png",
        data=_placeholder_png(width, height, label),
        width=width,
        height=height,
        alt_text=alt_text,
        visibility="public",
    )


def _judgement_date(today: date | None) -> date:
    if today is not None:
        return today
    return datetime.now(UTC).astimezone(ZoneInfo("Europe/London")).date()


def build_dataset(
    actors: SeedActors | None = None,
    *,
    today: date | None = None,
    public_bucket: str = "site-media",
    private_bucket: str = "proof-evidence",
) -> SeedDataset:
    """Build the deterministic demo dataset without touching the database."""
    from app.features.content.payloads import (
        footer_links_adapter,
        proof_payload_adapter,
        section_payload_adapter,
        working_hours_adapter,
    )

    day = _judgement_date(today)

    media = (
        _image_media(
            "hero",
            bucket=public_bucket,
            filename="hero.png",
            width=1200,
            height=800,
            alt_text="Sample placeholder image for the hero section",
            label="DEV HERO IMAGE",
        ),
        _image_media(
            "about",
            bucket=public_bucket,
            filename="about.png",
            width=1200,
            height=800,
            alt_text="Sample placeholder image for the about section",
            label="DEV ABOUT IMAGE",
        ),
        _image_media(
            "service-web",
            bucket=public_bucket,
            filename="service-web.png",
            width=256,
            height=256,
            alt_text="Sample icon for website design",
            label="DEV ICON",
        ),
        _image_media(
            "service-care",
            bucket=public_bucket,
            filename="service-care.png",
            width=256,
            height=256,
            alt_text="Sample icon for care plans",
            label="DEV ICON",
        ),
        _image_media(
            "project-one",
            bucket=public_bucket,
            filename="project-one.png",
            width=1200,
            height=800,
            alt_text="Sample cover image for project one",
            label="DEV PROJECT ONE",
        ),
        _image_media(
            "project-two",
            bucket=public_bucket,
            filename="project-two.png",
            width=1200,
            height=800,
            alt_text="Sample cover image for project two",
            label="DEV PROJECT TWO",
        ),
        _image_media(
            "logo",
            bucket=public_bucket,
            filename="client-logo.png",
            width=400,
            height=200,
            alt_text="Sample client logo placeholder",
            label="DEV LOGO",
        ),
        _image_media(
            "social",
            bucket=public_bucket,
            filename="social-share.png",
            width=1200,
            height=630,
            alt_text="Sample social share image",
            label="DEV SOCIAL IMAGE",
        ),
        _image_media(
            "product",
            bucket=public_bucket,
            filename="product.png",
            width=800,
            height=600,
            alt_text="Sample product placeholder image",
            label="DEV PRODUCT",
        ),
    )
    media_ids = {media.object_key.rsplit("/", 1)[-1]: media.media_id for media in media}

    evidence_data = _sample_evidence_pdf()
    evidence_project = SeedMedia(
        media_id=_seed_id("media", "evidence-project"),
        bucket=private_bucket,
        object_key="sample/evidence/project-approval.pdf",
        filename="project-approval.pdf",
        mime_type="application/pdf",
        data=evidence_data,
        width=None,
        height=None,
        alt_text=None,
        visibility="private",
    )
    evidence_proof = SeedMedia(
        media_id=_seed_id("media", "evidence-proof"),
        bucket=private_bucket,
        object_key="sample/evidence/proof-approval.pdf",
        filename="proof-approval.pdf",
        mime_type="application/pdf",
        data=evidence_data,
        width=None,
        height=None,
        alt_text=None,
        visibility="private",
    )
    all_media = (*media, evidence_project, evidence_proof)

    hero = media_ids["hero.png"]
    about = media_ids["about.png"]
    social = media_ids["social-share.png"]

    section_payloads = {
        "hero": {
            "section_key": "hero",
            "headline": "Sample headline for the development site",
            "introduction": (
                "This copy exists only in the development environment. Replace "
                "it before any launch."
            ),
            "primary_action": {"label": "Start an enquiry", "href": "/contact"},
            "secondary_action": {"label": "See sample work", "href": "/#work"},
            "media_id": str(hero),
        },
        "proof_figures": {
            "section_key": "proof_figures",
            "heading": "Sample figures",
        },
        "services": {
            "section_key": "services",
            "heading": "Sample services",
            "introduction": "Demo services used to exercise the layout.",
        },
        "not_sure": {
            "section_key": "not_sure",
            "heading": "Not sure what you need?",
            "body": "This is sample guidance for the development environment.",
            "action": {"label": "Send a sample enquiry", "href": "/contact"},
        },
        "featured_work": {
            "section_key": "featured_work",
            "heading": "Sample work",
            "introduction": "Placeholder projects with no real client content.",
        },
        "how_we_work": {
            "section_key": "how_we_work",
            "heading": "How the sample process works",
            "introduction": "Development-only process copy.",
            "stages": [
                {
                    "title": "Sample stage one",
                    "body": "A placeholder description for the first stage.",
                },
                {
                    "title": "Sample stage two",
                    "body": "A placeholder description for the second stage.",
                },
                {
                    "title": "Sample stage three",
                    "body": "A placeholder description for the third stage.",
                },
            ],
            "code_ownership_note": "Sample note: the client owns the code.",
            "security_note": "Sample note: security practices are documented.",
            "uk_hours_note": "Sample note: work happens in UK hours.",
        },
        "about": {
            "section_key": "about",
            "heading": "About this sample site",
            "body": (
                "This is placeholder company copy for development. It describes "
                "no real organisation, person or claim."
            ),
            "media_id": str(about),
        },
        "testimonials": {
            "section_key": "testimonials",
            "heading": "Sample testimonials",
            "introduction": "Fictional text for the demo only.",
        },
        "faqs": {
            "section_key": "faqs",
            "heading": "Sample questions",
            "introduction": "Demo answers for the development environment.",
        },
        "contact": {
            "section_key": "contact",
            "heading": "Contact the sample site",
            "introduction": "This form writes demo enquiries to a dev database.",
            "response_time_text": "Sample response time: two working days.",
            "what_happens_next": "Sample next steps for the demo form.",
            "calendar_link": {
                "label": "Sample calendar link",
                "href": "https://example.org/sample-booking",
            },
        },
    }
    sections = []
    for position, key in enumerate(SECTION_ORDER, start=1):
        payload = section_payload_adapter.validate_python(section_payloads[key])
        sections.append(
            SectionSeed(
                identity_id=SECTION_IDS[key],
                section_key=key,
                position=position,
                version_id=_seed_id("section-version", key),
                payload=payload.model_dump(mode="json"),
            )
        )

    categories = (
        CategorySeed(
            identity_id=_seed_id("category", "web"),
            slug="sample-web-services",
            order=1,
            version_id=_seed_id("category-version", "web"),
            name="Sample web services",
            description="Sample category for development.",
        ),
        CategorySeed(
            identity_id=_seed_id("category", "care"),
            slug="sample-care-plans",
            order=2,
            version_id=_seed_id("category-version", "care"),
            name="Sample care plans",
            description="Sample support category for development.",
        ),
    )

    services = (
        ServiceSeed(
            identity_id=_seed_id("service", "website-design"),
            slug="sample-website-design",
            order=1,
            version_id=_seed_id("service-version", "website-design"),
            category_id=categories[0].identity_id,
            icon_media_id=media_ids["service-web.png"],
            title="Sample website design",
            short_description="A demo service description for the layout.",
            long_description=(
                "This is placeholder service copy for development only."
            ),
        ),
        ServiceSeed(
            identity_id=_seed_id("service", "landing-page"),
            slug="sample-landing-page",
            order=2,
            version_id=_seed_id("service-version", "landing-page"),
            category_id=categories[0].identity_id,
            icon_media_id=media_ids["service-web.png"],
            title="Sample landing page",
            short_description="Another demo service used in the sample grid.",
            long_description="Placeholder copy. Replace before launch.",
        ),
        ServiceSeed(
            identity_id=_seed_id("service", "care-plan"),
            slug="sample-care-plan",
            order=3,
            version_id=_seed_id("service-version", "care-plan"),
            category_id=categories[1].identity_id,
            icon_media_id=media_ids["service-care.png"],
            title="Sample care plan",
            short_description="A demo support plan with no real terms.",
            long_description="Sample support copy for development only.",
        ),
    )

    projects = []
    for number, slug in enumerate(("sample-project-one", "sample-project-two"), 1):
        version_id = _seed_id("project-version", slug)
        cover_id = media_ids[f"project-{'one' if number == 1 else 'two'}.png"]
        project_media = (
            ProjectMediaSeed(
                id=_seed_id("project-media", f"{slug}:cover"),
                project_version_id=version_id,
                media_id=cover_id,
                role="cover",
                sort_order=0,
            ),
        )
        projects.append(
            ProjectSeed(
                identity_id=_seed_id("project", slug),
                slug=slug,
                order=number,
                version_id=version_id,
                draft_version_id=(
                    _seed_id("project-version", f"{slug}:draft")
                    if number == 1
                    else None
                ),
                category_id=categories[0].identity_id,
                title=f"Sample Project {'One' if number == 1 else 'Two'}",
                client_need="A sample client need for development testing.",
                work_done="Sample work completed for the demo dataset.",
                result="Sample result — this is not a real client outcome.",
                technologies=("Sample CMS", "Sample analytics"),
                cover_media_id=cover_id,
                media=project_media,
            )
        )

    proof_items = (
        ProofSeed(
            identity_id=_seed_id("proof", "figure"),
            kind="figure",
            order=1,
            version_id=_seed_id("proof-version", "figure"),
            media_id=None,
            payload={
                "kind": "figure",
                "value": "0",
                "label": "Sample figure — demo only",
                "context": "Not a real client metric.",
            },
        ),
        ProofSeed(
            identity_id=_seed_id("proof", "testimonial"),
            kind="testimonial",
            order=2,
            version_id=_seed_id("proof-version", "testimonial"),
            media_id=None,
            payload={
                "kind": "testimonial",
                "quote": (
                    "This is a sample testimonial for the development "
                    "environment. It is not a real client statement."
                ),
                "attribution_name": "Sample Client",
                "attribution_role": "Sample role",
                "attribution_organisation": "Sample Organisation",
            },
        ),
        ProofSeed(
            identity_id=_seed_id("proof", "logo"),
            kind="logo",
            order=3,
            version_id=_seed_id("proof-version", "logo"),
            media_id=media_ids["client-logo.png"],
            payload={
                "kind": "logo",
                "organisation_name": "Sample Client",
                "website_url": "https://example.org",
            },
        ),
    )
    for proof in proof_items:
        proof_payload_adapter.validate_python(proof.payload)

    faqs = (
        FaqSeed(
            identity_id=_seed_id("faq", "one"),
            order=1,
            version_id=_seed_id("faq-version", "one"),
            question="What is this sample site?",
            answer="A development dataset with placeholder content only.",
        ),
        FaqSeed(
            identity_id=_seed_id("faq", "two"),
            order=2,
            version_id=_seed_id("faq-version", "two"),
            question="Is any of this real client content?",
            answer="No. Every person, logo and figure here is a sample.",
        ),
        FaqSeed(
            identity_id=_seed_id("faq", "three"),
            order=3,
            version_id=_seed_id("faq-version", "three"),
            question="Can this content be published as-is?",
            answer="No. Replace it with approved content before launch.",
        ),
    )

    legal_pages = []
    for key in LEGAL_KEYS:
        legal_pages.append(
            LegalSeed(
                identity_id=LEGAL_IDS[key],
                page_key=key,
                version_id=_seed_id("legal-version", key),
                title=f"Sample {key} notice",
                body=(
                    f"# Sample {key} notice\n\n"
                    "This is placeholder legal copy for the development "
                    "environment only. It is not legal advice and must be "
                    "replaced with approved wording before launch.\n\n"
                    "## Sample section\n\n"
                    "No real company, person or contractual term is described."
                ),
                effective_on=day - timedelta(days=1),
            )
        )

    products = tuple(
        ProductSeed(
            identity_id=_seed_id("product", str(number)),
            slug=f"sample-product-{number}",
            order=number,
            version_id=_seed_id("product-version", str(number)),
            name=f"Sample Product {'One' if number == 1 else 'Two'}",
            summary="Sample product placeholder. Not approved for the UK.",
            description=(
                "Development-only product copy. This product is not published."
            ),
            cover_media_id=media_ids["product.png"],
        )
        for number in (1, 2)
    )

    working_hours = working_hours_adapter.validate_python(
        [
            {
                "day": day_name,
                "closed": day_name in {"Saturday", "Sunday"},
                **(
                    {}
                    if day_name in {"Saturday", "Sunday"}
                    else {"opens": "09:00", "closes": "17:00"}
                ),
            }
            for day_name in (
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            )
        ]
    )
    footer_links = footer_links_adapter.validate_python(
        [
            {"label": "Sample services", "href": "/#services"},
            {"label": "Sample contact", "href": "/contact"},
        ]
    )
    site_settings = SiteSettingsSeed(
        identity_id=SITE_SETTINGS_ID,
        version_id=_seed_id("site-settings-version", "site"),
        legal_name="Leafclutch Sample Ltd",
        country_of_incorporation="England and Wales",
        geographic_address="1 Example Street, London",
        contact_email="hello@example.org",
        phone="+44 20 0000 0000",
        home_registry="Companies House",
        registration_number="00000000",
        head_office_location="London",
        legal_form="Limited company",
        limited_liability_status="Limited liability",
        insolvency_information="None — sample data",
        vat_number="GB000000000",
        working_hours=working_hours.model_dump(mode="json"),
        footer_links=footer_links.model_dump(mode="json"),
        seo_defaults={
            "meta_title": "Leafclutch development sample site",
            "meta_description": (
                "Sample content for the development environment. "
                "Replace before launch."
            ),
            "default_social_image_media_id": str(social),
        },
    )

    approvals = []
    for project in projects:
        approvals.append(
            ApprovalSeed(
                approval_id=_seed_id("approval", f"project:{project.slug}"),
                project_version_id=project.version_id,
                proof_item_version_id=None,
                evidence_media_id=evidence_project.media_id,
                approved_by=SAMPLE_APPROVAL,
                approved_on=day,
                expires_on=day + timedelta(days=365),
            )
        )
    for proof in proof_items:
        approvals.append(
            ApprovalSeed(
                approval_id=_seed_id("approval", f"proof:{proof.identity_id}"),
                project_version_id=None,
                proof_item_version_id=proof.version_id,
                evidence_media_id=evidence_proof.media_id,
                approved_by=SAMPLE_APPROVAL,
                approved_on=day,
                expires_on=day + timedelta(days=365),
            )
        )

    return SeedDataset(
        actors=actors,
        media=all_media,
        sections=tuple(sections),
        categories=categories,
        services=services,
        projects=tuple(projects),
        proof_items=proof_items,
        faqs=faqs,
        legal_pages=tuple(legal_pages),
        products=products,
        approvals=tuple(approvals),
        site_settings=site_settings,
    )


# --- Guards and storage -----------------------------------------------------


def _project_ref(supabase_url: str) -> str:
    host = (urlparse(supabase_url).hostname or "").lower()
    if not host.endswith(".supabase.co"):
        raise SeedGuardError(
            "SUPABASE_URL must be a Supabase project URL "
            "(https://<ref>.supabase.co)."
        )
    ref = host.split(".", 1)[0]
    if not ref:
        raise SeedGuardError("SUPABASE_URL has no project ref.")
    return ref


def check_seed_environment(settings: Settings) -> None:
    """Fail closed unless this is the development environment and database."""
    if (settings.app_env or "").strip().lower() != "development":
        raise SeedGuardError(
            "The development seed only runs with APP_ENV=development."
        )
    if not settings.database_url:
        raise SeedGuardError("DATABASE_URL is not set.")
    if not settings.supabase_url:
        raise SeedGuardError(
            "SUPABASE_URL must name the development project so the seed can "
            "check the database host."
        )
    ref = _project_ref(settings.supabase_url)

    url = make_url(settings.database_url)
    host = (url.host or "").lower()
    username = url.username or ""
    direct_hosts = {f"db.{ref}.supabase.co", f"{ref}.supabase.co"}
    pooler = host.endswith(".pooler.supabase.com") and username.endswith(
        f".{ref}"
    )
    if host in direct_hosts or pooler:
        return
    raise SeedGuardError(
        "Refusing to seed: DATABASE_URL is not the development project "
        f"derived from SUPABASE_URL ({ref}). Use the development project."
    )


def local_seed_settings(
    base: Settings | None = None, *, database_url: str | None = None
) -> Settings:
    """Build local-only settings, discarding any hosted or provider secrets."""
    base_settings = base if base is not None else Settings(_env_file=None)
    chosen = (
        database_url
        or (os.environ.get(LOCAL_SEED_DATABASE_URL_ENV) or "").strip()
        or LOCAL_SEED_DATABASE_URL
    )
    return base_settings.model_copy(
        update={
            "database_url": chosen,
            "migration_database_url": None,
            "supabase_url": None,
            "supabase_secret_key": None,
            "supabase_jwks_url": None,
            "supabase_jwt_issuer": None,
            "bff_shared_secret": None,
            "turnstile_secret_key": None,
            "resend_api_key": None,
            "seed_editor_password": None,
            "next_revalidate_url": None,
            "revalidate_secret": None,
            "sentry_dsn": None,
        }
    )


def check_local_seed_environment(settings: Settings) -> None:
    """Fail closed unless the local seed targets a localhost PostgreSQL database."""
    if (settings.app_env or "").strip().lower() != "development":
        raise SeedGuardError(
            "The development seed only runs with APP_ENV=development."
        )
    if not settings.database_url:
        raise SeedGuardError("DATABASE_URL is not set.")
    if any(
        (
            settings.supabase_url,
            settings.supabase_secret_key,
            settings.supabase_jwks_url,
            settings.supabase_jwt_issuer,
        )
    ):
        raise SeedGuardError(
            "Refusing to seed locally: local mode must not use Supabase Auth "
            "or Storage settings."
        )
    try:
        url = make_url(settings.database_url)
    except Exception as exc:
        raise SeedGuardError("DATABASE_URL is not a valid database URL.") from exc
    host = (url.host or "").lower()
    if host not in _LOCAL_DATABASE_HOSTS:
        raise SeedGuardError(
            "Refusing to seed locally: DATABASE_URL must point at a local "
            "PostgreSQL host (localhost, 127.0.0.1 or ::1)."
        )


class SeedStorage(Protocol):
    async def upload(
        self, *, bucket: str, object_key: str, content_type: str, data: bytes
    ) -> None: ...


class SeedStorageError(Exception):
    """Storage rejected or did not answer the upload."""


class LocalSeedStorage:
    """Write seed objects under a local directory; never calls Supabase Storage."""

    def __init__(self, root: Path | str) -> None:
        self._root = Path(root).expanduser().resolve()

    async def upload(
        self, *, bucket: str, object_key: str, content_type: str, data: bytes
    ) -> None:
        target = (self._root / bucket / object_key).resolve()
        if not target.is_relative_to(self._root):
            raise SeedStorageError("local storage path escapes the seed directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


class SupabaseSeedStorage:
    """Upload seed objects with the server-side project secret."""

    def __init__(
        self,
        *,
        base_url: str,
        secret_key: str,
        timeout: float = 30,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._secret_key = secret_key
        self._timeout = timeout
        self._client = client

    async def upload(
        self, *, bucket: str, object_key: str, content_type: str, data: bytes
    ) -> None:
        url = (
            f"{self._base_url}/storage/v1/object/"
            f"{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
        )
        headers = {
            "apikey": self._secret_key,
            "content-type": content_type,
            "x-upsert": "true",
        }
        try:
            if self._client is not None:
                response = await self._client.post(url, headers=headers, content=data)
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(url, headers=headers, content=data)
        except httpx.HTTPError as exc:
            raise SeedStorageError("storage unavailable") from exc
        if response.is_error:
            raise SeedStorageError("storage rejected the sample upload")


# --- Database application ---------------------------------------------------


@dataclass
class SeedStats:
    inserted: int = 0
    updated: int = 0
    restored: int = 0
    skipped: int = 0
    uploads: int = 0

    def wrote(self) -> bool:
        return bool(self.inserted or self.updated or self.restored or self.uploads)


async def _apply_media(
    session: AsyncSession,
    plan: SeedDataset,
    storage: SeedStorage,
    stats: SeedStats,
) -> None:
    uploader = plan.actors.editor_id if plan.actors is not None else None
    for media in plan.media:
        row = (
            (
                await session.execute(
                    text("SELECT id, deleted_at FROM media WHERE id = :id"),
                    {"id": media.media_id},
                )
            )
            .mappings()
            .first()
        )
        if row is not None and row["deleted_at"] is None:
            stats.skipped += 1
            continue
        await storage.upload(
            bucket=media.bucket,
            object_key=media.object_key,
            content_type=media.mime_type,
            data=media.data,
        )
        stats.uploads += 1
        checksum = hashlib.sha256(media.data).hexdigest()
        if row is None:
            await session.execute(
                text(
                    "INSERT INTO media "
                    "(id, bucket, object_key, original_filename, mime_type, "
                    "byte_size, width, height, checksum, alt_text, visibility, "
                    "uploader_user_id) "
                    "VALUES (:id, :bucket, :key, :filename, :mime, :size, "
                    ":width, :height, :checksum, :alt, :visibility, :uploader)"
                ),
                {
                    "id": media.media_id,
                    "bucket": media.bucket,
                    "key": media.object_key,
                    "filename": media.filename,
                    "mime": media.mime_type,
                    "size": len(media.data),
                    "width": media.width,
                    "height": media.height,
                    "checksum": checksum,
                    "alt": media.alt_text,
                    "visibility": media.visibility,
                    "uploader": uploader,
                },
            )
            stats.inserted += 1
        else:
            await session.execute(
                text(
                    "UPDATE media SET deleted_at = NULL, bucket = :bucket, "
                    "object_key = :key, original_filename = :filename, "
                    "mime_type = :mime, byte_size = :size, width = :width, "
                    "height = :height, checksum = :checksum, alt_text = :alt, "
                    "visibility = :visibility WHERE id = :id"
                ),
                {
                    "id": media.media_id,
                    "bucket": media.bucket,
                    "key": media.object_key,
                    "filename": media.filename,
                    "mime": media.mime_type,
                    "size": len(media.data),
                    "width": media.width,
                    "height": media.height,
                    "checksum": checksum,
                    "alt": media.alt_text,
                    "visibility": media.visibility,
                },
            )
            stats.restored += 1


async def _ensure_identity(
    session: AsyncSession,
    stats: SeedStats,
    *,
    table: str,
    identity_id: UUID,
    values: dict,
    actor_id: UUID | None,
    fixed: bool = False,
) -> None:
    row = (
        (
            await session.execute(
                text(f"SELECT id, deleted_at FROM {table} WHERE id = :id"),
                {"id": identity_id},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        if fixed:
            raise SeedError(
                f"The structural table {table} is missing its seeded row. "
                "Run `uv run alembic upgrade head` first."
            )
        columns = list(values)
        params = dict(values)
        params["id"] = identity_id
        params["created_by"] = actor_id
        params["updated_by"] = actor_id
        await session.execute(
            text(
                f"INSERT INTO {table} (id, {', '.join(columns)}, "
                "created_by_user_id, updated_by_user_id) VALUES "
                f"(:id, {', '.join(':' + column for column in columns)}, "
                ":created_by, :updated_by)"
            ),
            params,
        )
        stats.inserted += 1
        return
    if fixed:
        return
    if row["deleted_at"] is not None:
        await session.execute(
            text(
                f"UPDATE {table} SET deleted_at = NULL, updated_at = now(), "
                "updated_by_user_id = :actor WHERE id = :id"
            ),
            {"id": identity_id, "actor": actor_id},
        )
        stats.restored += 1
    else:
        stats.skipped += 1


async def _ensure_version(
    session: AsyncSession,
    stats: SeedStats,
    *,
    table: str,
    identity_column: str,
    identity_id: UUID,
    version_id: UUID,
    values: dict,
    actor_id: UUID | None,
) -> None:
    exists = await session.scalar(
        text(f"SELECT 1 FROM {table} WHERE id = :id"), {"id": version_id}
    )
    if exists:
        stats.skipped += 1
        return
    number = await session.scalar(
        text(
            f"SELECT COALESCE(MAX(version_number), 0) + 1 FROM {table} "
            f"WHERE {identity_column} = :identity"
        ),
        {"identity": identity_id},
    )
    columns = list(values)
    params = dict(values)
    params.update(
        {
            "id": version_id,
            "identity": identity_id,
            "number": number,
            "created_by": actor_id,
        }
    )
    statement = text(
        f"INSERT INTO {table} (id, {identity_column}, version_number, "
        f"{', '.join(columns)}, created_by_user_id) VALUES "
        f"(:id, :identity, :number, "
        f"{', '.join(':' + column for column in columns)}, :created_by)"
    )
    if "technologies" in values:
        statement = statement.bindparams(
            bindparam("technologies", type_=ARRAY(String))
        )
    await session.execute(statement, params)
    stats.inserted += 1


async def _set_pointer(
    session: AsyncSession,
    stats: SeedStats,
    *,
    table: str,
    identity_id: UUID,
    column: str,
    version_id: UUID,
    actor_id: UUID | None,
) -> None:
    current = await session.scalar(
        text(f"SELECT {column} FROM {table} WHERE id = :id"),
        {"id": identity_id},
    )
    if current == version_id:
        stats.skipped += 1
        return
    await session.execute(
        text(
            f"UPDATE {table} SET {column} = :version, updated_at = now(), "
            "updated_by_user_id = :actor WHERE id = :id"
        ),
        {"id": identity_id, "version": version_id, "actor": actor_id},
    )
    stats.updated += 1


async def _baseline_entries(
    session: AsyncSession, plan: SeedDataset
) -> list[dict[str, str | None]]:
    targets = [
        ("site_settings", plan.site_settings.identity_id, plan.site_settings.version_id),
        *[
            ("page_sections", section.identity_id, section.version_id)
            for section in plan.sections
        ],
        *[
            ("legal_pages", legal.identity_id, legal.version_id)
            for legal in plan.legal_pages
        ],
    ]
    entries: list[dict[str, str | None]] = []
    for table, identity_id, version_id in targets:
        row = (
            (
                await session.execute(
                    text(
                        f"SELECT id, published_version_id, draft_version_id "
                        f"FROM {table} WHERE id = :id"
                    ),
                    {"id": identity_id},
                )
            )
            .mappings()
            .first()
        )
        if row is None or row["published_version_id"] == version_id:
            continue
        entries.append(
            {
                "table": table,
                "id": str(row["id"]),
                "published_version_id": (
                    str(row["published_version_id"])
                    if row["published_version_id"] is not None
                    else None
                ),
                "draft_version_id": (
                    str(row["draft_version_id"])
                    if row["draft_version_id"] is not None
                    else None
                ),
            }
        )
    return entries


async def _record_baseline(
    session: AsyncSession, entries: list[dict[str, str | None]]
) -> None:
    if not entries:
        return
    await session.execute(
        text(
            "INSERT INTO audit_log "
            "(id, action, entity_type, summary, changes) "
            "VALUES (:id, :action, :entity, :summary, CAST(:changes AS jsonb))"
        ),
        {
            "id": uuid7(),
            "action": SEED_AUDIT_ACTION,
            "entity": SEED_AUDIT_ENTITY,
            "summary": "Development seed applied; previous pointers recorded.",
            "changes": json.dumps({"pointers": entries}),
        },
    )


async def apply_seed(
    session: AsyncSession, plan: SeedDataset, storage: SeedStorage
) -> SeedStats:
    """Insert or restore the demo dataset without committing."""
    if plan.actors is None:
        raise SeedError("The seed dataset needs an Admin and Editor to apply.")
    stats = SeedStats()
    actor = plan.actors.editor_id

    await _apply_media(session, plan, storage, stats)
    baseline = await _baseline_entries(session, plan)

    site = plan.site_settings
    await _ensure_identity(
        session,
        stats,
        table="site_settings",
        identity_id=site.identity_id,
        values={},
        actor_id=actor,
        fixed=True,
    )
    await _ensure_version(
        session,
        stats,
        table="site_setting_versions",
        identity_column="site_settings_id",
        identity_id=site.identity_id,
        version_id=site.version_id,
        values={
            "legal_name": site.legal_name,
            "country_of_incorporation": site.country_of_incorporation,
            "geographic_address": site.geographic_address,
            "contact_email": site.contact_email,
            "phone": site.phone,
            "home_registry": site.home_registry,
            "registration_number": site.registration_number,
            "head_office_location": site.head_office_location,
            "legal_form": site.legal_form,
            "limited_liability_status": site.limited_liability_status,
            "insolvency_information": site.insolvency_information,
            "vat_number": site.vat_number,
            "working_hours": json.dumps(site.working_hours),
            "footer_links": json.dumps(site.footer_links),
            "seo_defaults": json.dumps(site.seo_defaults),
        },
        actor_id=actor,
    )
    await _set_pointer(
        session,
        stats,
        table="site_settings",
        identity_id=site.identity_id,
        column="published_version_id",
        version_id=site.version_id,
        actor_id=actor,
    )

    for section in plan.sections:
        await _ensure_identity(
            session,
            stats,
            table="page_sections",
            identity_id=section.identity_id,
            values={},
            actor_id=actor,
            fixed=True,
        )
        await _ensure_version(
            session,
            stats,
            table="page_section_versions",
            identity_column="page_section_id",
            identity_id=section.identity_id,
            version_id=section.version_id,
            values={"payload": json.dumps(section.payload)},
            actor_id=actor,
        )
        await _set_pointer(
            session,
            stats,
            table="page_sections",
            identity_id=section.identity_id,
            column="published_version_id",
            version_id=section.version_id,
            actor_id=actor,
        )

    for category in plan.categories:
        await _ensure_identity(
            session,
            stats,
            table="service_categories",
            identity_id=category.identity_id,
            values={
                "slug": category.slug,
                "published_sort_order": category.order,
                "draft_sort_order": category.order,
            },
            actor_id=actor,
        )
        await _ensure_version(
            session,
            stats,
            table="service_category_versions",
            identity_column="service_category_id",
            identity_id=category.identity_id,
            version_id=category.version_id,
            values={
                "name": category.name,
                "description": category.description,
            },
            actor_id=actor,
        )
        await _set_pointer(
            session,
            stats,
            table="service_categories",
            identity_id=category.identity_id,
            column="published_version_id",
            version_id=category.version_id,
            actor_id=actor,
        )

    for service in plan.services:
        await _ensure_identity(
            session,
            stats,
            table="services",
            identity_id=service.identity_id,
            values={
                "slug": service.slug,
                "published_sort_order": service.order,
                "draft_sort_order": service.order,
            },
            actor_id=actor,
        )
        await _ensure_version(
            session,
            stats,
            table="service_versions",
            identity_column="service_id",
            identity_id=service.identity_id,
            version_id=service.version_id,
            values={
                "service_category_id": service.category_id,
                "icon_media_id": service.icon_media_id,
                "title": service.title,
                "short_description": service.short_description,
                "long_description": service.long_description,
            },
            actor_id=actor,
        )
        await _set_pointer(
            session,
            stats,
            table="services",
            identity_id=service.identity_id,
            column="published_version_id",
            version_id=service.version_id,
            actor_id=actor,
        )

    for project in plan.projects:
        await _ensure_identity(
            session,
            stats,
            table="projects",
            identity_id=project.identity_id,
            values={
                "slug": project.slug,
                "published_sort_order": project.order,
                "draft_sort_order": project.order,
            },
            actor_id=actor,
        )
        await _ensure_version(
            session,
            stats,
            table="project_versions",
            identity_column="project_id",
            identity_id=project.identity_id,
            version_id=project.version_id,
            values={
                "service_category_id": project.category_id,
                "title": project.title,
                "client_need": project.client_need,
                "work_done": project.work_done,
                "result": project.result,
                "technologies": list(project.technologies),
            },
            actor_id=actor,
        )
        approval = next(
            item
            for item in plan.approvals
            if item.project_version_id == project.version_id
        )
        exists = await session.scalar(
            text("SELECT 1 FROM approvals WHERE id = :id"),
            {"id": approval.approval_id},
        )
        if exists:
            stats.skipped += 1
        else:
            await session.execute(
                text(
                    "INSERT INTO approvals "
                    "(id, project_version_id, proof_item_version_id, "
                    "evidence_media_id, approved_by, approved_on, expires_on) "
                    "VALUES (:id, :project, NULL, :evidence, :by, :on, :expires)"
                ),
                {
                    "id": approval.approval_id,
                    "project": project.version_id,
                    "evidence": approval.evidence_media_id,
                    "by": approval.approved_by,
                    "on": approval.approved_on,
                    "expires": approval.expires_on,
                },
            )
            stats.inserted += 1
        for item in project.media:
            exists = await session.scalar(
                text("SELECT 1 FROM project_media WHERE id = :id"),
                {"id": item.id},
            )
            if exists:
                stats.skipped += 1
            else:
                await session.execute(
                    text(
                        "INSERT INTO project_media "
                        "(id, project_version_id, media_id, role, sort_order) "
                        "VALUES (:id, :version, :media, :role, :order)"
                    ),
                    {
                        "id": item.id,
                        "version": item.project_version_id,
                        "media": item.media_id,
                        "role": item.role,
                        "order": item.sort_order,
                    },
                )
                stats.inserted += 1
        await _set_pointer(
            session,
            stats,
            table="projects",
            identity_id=project.identity_id,
            column="published_version_id",
            version_id=project.version_id,
            actor_id=actor,
        )
        if project.draft_version_id is None:
            continue
        await _ensure_version(
            session,
            stats,
            table="project_versions",
            identity_column="project_id",
            identity_id=project.identity_id,
            version_id=project.draft_version_id,
            values={
                "service_category_id": project.category_id,
                "title": f"{project.title} — sample draft update",
                "client_need": project.client_need,
                "work_done": (
                    "A sample draft change for the review screen. "
                    "Not published."
                ),
                "result": project.result,
                "technologies": list(project.technologies),
            },
            actor_id=actor,
        )
        current_draft = await session.scalar(
            text("SELECT draft_version_id FROM projects WHERE id = :id"),
            {"id": project.identity_id},
        )
        if current_draft != project.draft_version_id:
            await session.execute(
                text(
                    "UPDATE projects SET draft_version_id = :version, "
                    "draft_state = 'in_review', updated_at = now(), "
                    "updated_by_user_id = :actor WHERE id = :id"
                ),
                {
                    "id": project.identity_id,
                    "version": project.draft_version_id,
                    "actor": actor,
                },
            )
            stats.updated += 1
        else:
            stats.skipped += 1

    for proof in plan.proof_items:
        await _ensure_identity(
            session,
            stats,
            table="proof_items",
            identity_id=proof.identity_id,
            values={
                "kind": proof.kind,
                "published_sort_order": proof.order,
                "draft_sort_order": proof.order,
            },
            actor_id=actor,
        )
        await _ensure_version(
            session,
            stats,
            table="proof_item_versions",
            identity_column="proof_item_id",
            identity_id=proof.identity_id,
            version_id=proof.version_id,
            values={
                "media_id": proof.media_id,
                "payload": json.dumps(proof.payload),
            },
            actor_id=actor,
        )
        approval = next(
            item
            for item in plan.approvals
            if item.proof_item_version_id == proof.version_id
        )
        exists = await session.scalar(
            text("SELECT 1 FROM approvals WHERE id = :id"),
            {"id": approval.approval_id},
        )
        if exists:
            stats.skipped += 1
        else:
            await session.execute(
                text(
                    "INSERT INTO approvals "
                    "(id, project_version_id, proof_item_version_id, "
                    "evidence_media_id, approved_by, approved_on, expires_on) "
                    "VALUES (:id, NULL, :proof, :evidence, :by, :on, :expires)"
                ),
                {
                    "id": approval.approval_id,
                    "proof": proof.version_id,
                    "evidence": approval.evidence_media_id,
                    "by": approval.approved_by,
                    "on": approval.approved_on,
                    "expires": approval.expires_on,
                },
            )
            stats.inserted += 1
        await _set_pointer(
            session,
            stats,
            table="proof_items",
            identity_id=proof.identity_id,
            column="published_version_id",
            version_id=proof.version_id,
            actor_id=actor,
        )

    for faq in plan.faqs:
        await _ensure_identity(
            session,
            stats,
            table="faqs",
            identity_id=faq.identity_id,
            values={
                "published_sort_order": faq.order,
                "draft_sort_order": faq.order,
            },
            actor_id=actor,
        )
        await _ensure_version(
            session,
            stats,
            table="faq_versions",
            identity_column="faq_id",
            identity_id=faq.identity_id,
            version_id=faq.version_id,
            values={"question": faq.question, "answer": faq.answer},
            actor_id=actor,
        )
        await _set_pointer(
            session,
            stats,
            table="faqs",
            identity_id=faq.identity_id,
            column="published_version_id",
            version_id=faq.version_id,
            actor_id=actor,
        )

    for legal in plan.legal_pages:
        await _ensure_identity(
            session,
            stats,
            table="legal_pages",
            identity_id=legal.identity_id,
            values={},
            actor_id=actor,
            fixed=True,
        )
        await _ensure_version(
            session,
            stats,
            table="legal_page_versions",
            identity_column="legal_page_id",
            identity_id=legal.identity_id,
            version_id=legal.version_id,
            values={
                "title": legal.title,
                "body": legal.body,
                "effective_on": legal.effective_on,
                "author_id": actor,
                "approver_id": plan.actors.admin_id,
                "approved_at": datetime.now(UTC),
            },
            actor_id=actor,
        )
        await _set_pointer(
            session,
            stats,
            table="legal_pages",
            identity_id=legal.identity_id,
            column="published_version_id",
            version_id=legal.version_id,
            actor_id=actor,
        )

    for product in plan.products:
        await _ensure_identity(
            session,
            stats,
            table="products",
            identity_id=product.identity_id,
            values={
                "slug": product.slug,
                "published_sort_order": product.order,
                "draft_sort_order": product.order,
            },
            actor_id=actor,
        )
        await _ensure_version(
            session,
            stats,
            table="product_versions",
            identity_column="product_id",
            identity_id=product.identity_id,
            version_id=product.version_id,
            values={
                "name": product.name,
                "summary": product.summary,
                "description": product.description,
                "cover_media_id": product.cover_media_id,
                "author_id": actor,
            },
            actor_id=actor,
        )
        await _set_pointer(
            session,
            stats,
            table="products",
            identity_id=product.identity_id,
            column="draft_version_id",
            version_id=product.version_id,
            actor_id=actor,
        )

    await _record_baseline(session, baseline)
    return stats


async def _latest_baseline(session: AsyncSession) -> list[dict]:
    raw = await session.scalar(
        text(
            "SELECT changes FROM audit_log "
            "WHERE action = :action AND entity_type = :entity "
            "ORDER BY created_at DESC, id DESC LIMIT 1"
        ),
        {"action": SEED_AUDIT_ACTION, "entity": SEED_AUDIT_ENTITY},
    )
    if not isinstance(raw, dict):
        return []
    pointers = raw.get("pointers")
    return pointers if isinstance(pointers, list) else []


async def _seed_version_ids(plan: SeedDataset) -> set[UUID]:
    values = {plan.site_settings.version_id}
    values.update(section.version_id for section in plan.sections)
    values.update(category.version_id for category in plan.categories)
    values.update(service.version_id for service in plan.services)
    for project in plan.projects:
        values.add(project.version_id)
        if project.draft_version_id is not None:
            values.add(project.draft_version_id)
    # A previous seed created a draft for both projects; reset clears the
    # retired project-two draft pointer even though the current dataset keeps
    # only one draft for the review screen.
    values.add(_seed_id("project-version", "sample-project-two:draft"))
    values.update(proof.version_id for proof in plan.proof_items)
    values.update(faq.version_id for faq in plan.faqs)
    values.update(legal.version_id for legal in plan.legal_pages)
    values.update(product.version_id for product in plan.products)
    return values


async def _clear_seed_pointer(
    session: AsyncSession,
    stats: SeedStats,
    *,
    table: str,
    identity_id: UUID,
    column: str,
    seed_ids: set[UUID],
    actor_id: UUID | None,
) -> None:
    current = await session.scalar(
        text(f"SELECT {column} FROM {table} WHERE id = :id"),
        {"id": identity_id},
    )
    if current is None or current not in seed_ids:
        return
    draft_reset = (
        ", draft_state = 'draft'" if column == "draft_version_id" else ""
    )
    await session.execute(
        text(
            f"UPDATE {table} SET {column} = NULL{draft_reset}, "
            "updated_at = now(), updated_by_user_id = :actor WHERE id = :id"
        ),
        {"id": identity_id, "actor": actor_id},
    )
    stats.updated += 1


async def reset_seed(session: AsyncSession, plan: SeedDataset) -> SeedStats:
    """Remove seed-owned rows and restore the fixed pointers it replaced."""
    stats = SeedStats()
    actor = plan.actors.editor_id if plan.actors is not None else None
    seed_ids = await _seed_version_ids(plan)

    for approval in plan.approvals:
        result = await session.execute(
            text("DELETE FROM approvals WHERE id = :id"),
            {"id": approval.approval_id},
        )
        stats.updated += result.rowcount or 0

    # project_media is append-only with its version. Reset hides the project by
    # clearing and soft-deleting the identity; the media links stay with the
    # immutable version and become reachable again when the seed is reapplied.

    fixed = [
        ("site_settings", plan.site_settings.identity_id),
        *[("page_sections", section.identity_id) for section in plan.sections],
        *[("legal_pages", legal.identity_id) for legal in plan.legal_pages],
    ]
    for table, identity_id in fixed:
        await _clear_seed_pointer(
            session,
            stats,
            table=table,
            identity_id=identity_id,
            column="published_version_id",
            seed_ids=seed_ids,
            actor_id=actor,
        )
        await _clear_seed_pointer(
            session,
            stats,
            table=table,
            identity_id=identity_id,
            column="draft_version_id",
            seed_ids=seed_ids,
            actor_id=actor,
        )

    for entry in await _latest_baseline(session):
        table = entry.get("table")
        identity_id = entry.get("id")
        if table not in {"site_settings", "page_sections", "legal_pages"}:
            continue
        if not isinstance(identity_id, str):
            continue
        for column in ("published_version_id", "draft_version_id"):
            value = entry.get(column)
            if not isinstance(value, str):
                continue
            try:
                version_id = UUID(value)
            except ValueError:
                continue
            if version_id in seed_ids:
                continue
            current = await session.scalar(
                text(f"SELECT {column} FROM {table} WHERE id = :id"),
                {"id": identity_id},
            )
            if current is None:
                await session.execute(
                    text(
                        f"UPDATE {table} SET {column} = :version, "
                        "updated_at = now(), updated_by_user_id = :actor "
                        "WHERE id = :id"
                    ),
                    {
                        "id": identity_id,
                        "version": version_id,
                        "actor": actor,
                    },
                )
                stats.restored += 1

    # Clear dependants before their category: a category cannot be unpublished
    # while a published service or project points at it.
    for table, identity_ids, soft_delete in (
        ("projects", [p.identity_id for p in plan.projects], True),
        ("proof_items", [p.identity_id for p in plan.proof_items], True),
        ("services", [s.identity_id for s in plan.services], True),
        ("service_categories", [c.identity_id for c in plan.categories], False),
        ("faqs", [f.identity_id for f in plan.faqs], True),
        ("products", [p.identity_id for p in plan.products], True),
    ):
        for identity_id in identity_ids:
            await _clear_seed_pointer(
                session,
                stats,
                table=table,
                identity_id=identity_id,
                column="published_version_id",
                seed_ids=seed_ids,
                actor_id=actor,
            )
            await _clear_seed_pointer(
                session,
                stats,
                table=table,
                identity_id=identity_id,
                column="draft_version_id",
                seed_ids=seed_ids,
                actor_id=actor,
            )
            if not soft_delete:
                # Category versions are referenced by immutable service and
                # project versions, so the category identity stays live and
                # simply has no published pointer.
                continue
            result = await session.execute(
                text(
                    f"UPDATE {table} SET deleted_at = now(), "
                    "draft_state = 'draft', updated_at = now(), "
                    "updated_by_user_id = :actor "
                    "WHERE id = :id AND deleted_at IS NULL"
                ),
                {"id": identity_id, "actor": actor},
            )
            stats.updated += result.rowcount or 0

    for media in plan.media:
        result = await session.execute(
            text(
                "UPDATE media SET deleted_at = now() "
                "WHERE id = :id AND deleted_at IS NULL"
            ),
            {"id": media.media_id},
        )
        stats.updated += result.rowcount or 0

    return stats


# --- Actors and CLI ---------------------------------------------------------


async def _create_local_stub_user(
    session: AsyncSession, *, email: str, name: str, role: str
) -> UUID:
    user_id = _seed_id("user", email)
    await session.execute(
        text(
            "INSERT INTO auth.users (id, email) VALUES (:id, :email) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        {"id": user_id, "email": email},
    )
    await session.execute(
        text(
            "INSERT INTO users (id, name, email, role) "
            "VALUES (:id, :name, :email, :role)"
        ),
        {"id": user_id, "name": name, "email": email, "role": role},
    )
    await session.flush()
    return user_id


async def resolve_local_actors(session: AsyncSession) -> LocalActorSetup:
    """Create or reuse local stub staff without calling Supabase Auth."""
    auth_stub = await session.scalar(text("SELECT to_regclass('auth.users')"))
    if auth_stub is None:
        raise SeedError(
            "The local auth.users stub is missing. Run "
            "`./scripts/bootstrap_local_auth_stub.sh` or recreate the Docker "
            "volume, then rerun the local seed."
        )
    admin_id = await session.scalar(
        text(
            "SELECT id FROM users WHERE role = 'Admin' AND disabled_at IS NULL "
            "ORDER BY created_at, id LIMIT 1"
        )
    )
    created_admin = False
    if admin_id is None:
        existing_seed_admin = await session.scalar(
            text("SELECT id FROM users WHERE email = :email"),
            {"email": SEED_ADMIN_EMAIL},
        )
        if existing_seed_admin is not None:
            raise SeedError(
                "The local seed Admin profile exists but is not active. "
                "Re-enable it before rerunning the local seed."
            )
        admin_id = await _create_local_stub_user(
            session,
            email=SEED_ADMIN_EMAIL,
            name=SEED_ADMIN_NAME,
            role="Admin",
        )
        created_admin = True
    editor_id = await session.scalar(
        text("SELECT id FROM users WHERE email = :email"),
        {"email": SEED_EDITOR_EMAIL},
    )
    created_editor = False
    if editor_id is None:
        editor_id = await _create_local_stub_user(
            session,
            email=SEED_EDITOR_EMAIL,
            name=SEED_EDITOR_NAME,
            role="Editor",
        )
        created_editor = True
    return LocalActorSetup(
        actors=SeedActors(admin_id=admin_id, editor_id=editor_id),
        created_admin=created_admin,
        created_editor=created_editor,
    )


async def apply_local_seed(
    session: AsyncSession,
    storage: SeedStorage,
    *,
    public_bucket: str = "site-media",
    private_bucket: str = "proof-evidence",
    today: date | None = None,
) -> tuple[SeedStats, LocalActorSetup]:
    """Apply the demo dataset to local PostgreSQL with local stub actors."""
    setup = await resolve_local_actors(session)
    plan = build_dataset(
        setup.actors,
        today=today,
        public_bucket=public_bucket,
        private_bucket=private_bucket,
    )
    stats = await apply_seed(session, plan, storage)
    return stats, setup


async def resolve_actors(
    session: AsyncSession,
    settings: Settings,
    *,
    password: str | None = None,
) -> tuple[SeedActors, bool]:
    """Return (actors, created_editor). Never prints or returns a password."""
    admin_id = await session.scalar(
        text(
            "SELECT id FROM users WHERE role = 'Admin' AND disabled_at IS NULL "
            "ORDER BY created_at, id LIMIT 1"
        )
    )
    if admin_id is None:
        raise SeedError(
            "No active Admin exists. Create the first Admin with "
            "`uv run python -m scripts.create_admin` and rerun the seed."
        )
    editor_id = await session.scalar(
        text("SELECT id FROM users WHERE email = :email"),
        {"email": SEED_EDITOR_EMAIL},
    )
    if editor_id is not None:
        return SeedActors(admin_id=admin_id, editor_id=editor_id), False

    if not settings.supabase_url or not settings.supabase_secret_key:
        raise SeedError(
            "SUPABASE_URL and SUPABASE_SECRET_KEY are required to create the "
            "seed Editor."
        )
    chosen = password or secrets.token_urlsafe(24)
    if len(chosen) < 12:
        raise SeedError("SEED_EDITOR_PASSWORD must contain at least 12 characters.")

    client = HttpSupabaseAdminClient(
        base_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key,
    )
    try:
        user_id = await client.create_user(SEED_EDITOR_EMAIL, chosen)
    except SupabaseUserExistsError as exc:
        raise SeedError(
            "A Supabase user already exists for the seed Editor email but no "
            "staff profile does. Reconcile the user in the Supabase dashboard, "
            "or remove the stale Auth user, then rerun the seed."
        ) from exc
    except SupabaseAdminError as exc:
        raise SeedError("The Supabase Admin API could not create the seed Editor.") from exc

    try:
        await session.execute(
            text(
                "INSERT INTO users (id, name, email, role) "
                "VALUES (:id, :name, :email, 'Editor')"
            ),
            {"id": user_id, "name": SEED_EDITOR_NAME, "email": SEED_EDITOR_EMAIL},
        )
        await session.flush()
    except Exception:
        try:
            await client.delete_user(user_id)
        except SupabaseAdminError:
            pass
        raise
    return SeedActors(admin_id=admin_id, editor_id=user_id), True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Seed the development database with demo content."
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help=(
            "Seed the local Docker PostgreSQL database using local auth stub "
            "profiles and local filesystem media. Ignores .env and never "
            "contacts Supabase."
        ),
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Remove seed-owned rows and restore the pointers they replaced.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Run without the interactive confirmation.",
    )
    return parser.parse_args(argv)


def _confirm(*, local: bool = False) -> None:
    if not sys.stdin.isatty():
        return
    target = "local Docker database" if local else "development database"
    answer = input(
        f"This writes demo content to the {target}. "
        "Type 'seed' to continue: "
    )
    if answer.strip().lower() != "seed":
        raise SystemExit("Seed cancelled.")


def _local_media_dir() -> Path:
    configured = (os.environ.get(LOCAL_SEED_MEDIA_DIR_ENV) or "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parents[1] / ".seed-media"


async def _run_hosted(
    args: argparse.Namespace,
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> int:
    public_bucket = settings.supabase_public_bucket
    private_bucket = settings.supabase_private_bucket

    if args.reset:
        plan = build_dataset(
            None, public_bucket=public_bucket, private_bucket=private_bucket
        )
        async with session_factory() as session:
            stats = await reset_seed(session, plan)
            await session.commit()
        print(
            "Seed reset: "
            f"{stats.updated} rows removed or restored, "
            f"{stats.restored} pointers restored."
        )
        return 0

    async with session_factory() as session:
        actors, created_editor = await resolve_actors(
            session, settings, password=settings.seed_editor_password
        )
        await session.commit()

    plan = build_dataset(
        actors, public_bucket=public_bucket, private_bucket=private_bucket
    )
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise SeedError(
            "SUPABASE_URL and SUPABASE_SECRET_KEY are required to upload the "
            "sample media."
        )
    storage = SupabaseSeedStorage(
        base_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key,
    )
    async with session_factory() as session:
        stats = await apply_seed(session, plan, storage)
        await session.commit()

    print(
        "Seed applied: "
        f"{stats.inserted} inserted, {stats.updated} updated, "
        f"{stats.restored} restored, {stats.skipped} skipped, "
        f"{stats.uploads} media uploads."
    )
    if created_editor:
        print(
            "Seed Editor created. A password was set but is not shown; use the "
            "admin password reset for the seed Editor if sign-in is needed."
        )
    return 0


async def _run_local(
    args: argparse.Namespace,
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> int:
    public_bucket = settings.supabase_public_bucket
    private_bucket = settings.supabase_private_bucket

    if args.reset:
        plan = build_dataset(
            None, public_bucket=public_bucket, private_bucket=private_bucket
        )
        async with session_factory() as session:
            stats = await reset_seed(session, plan)
            await session.commit()
        print(
            "Local seed reset: "
            f"{stats.updated} rows removed or restored, "
            f"{stats.restored} pointers restored."
        )
        return 0

    storage = LocalSeedStorage(_local_media_dir())
    async with session_factory() as session:
        stats, setup = await apply_local_seed(
            session,
            storage,
            public_bucket=public_bucket,
            private_bucket=private_bucket,
        )
        await session.commit()

    print(
        "Local seed applied: "
        f"{stats.inserted} inserted, {stats.updated} updated, "
        f"{stats.restored} restored, {stats.skipped} skipped, "
        f"{stats.uploads} media uploads."
    )
    if setup.created_admin:
        print(
            "Local seed Admin created. It is a local auth.users stub with no "
            "Supabase Auth credentials and cannot sign in."
        )
    if setup.created_editor:
        print(
            "Local seed Editor created. It is a local auth.users stub with no "
            "Supabase Auth credentials and cannot sign in."
        )
    return 0


async def _run(args: argparse.Namespace) -> int:
    if args.local:
        settings = local_seed_settings()
        check_local_seed_environment(settings)
    else:
        settings = get_settings()
        check_seed_environment(settings)
    if not args.yes:
        _confirm(local=args.local)

    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        if args.local:
            return await _run_local(args, settings, session_factory)
        return await _run_hosted(args, settings, session_factory)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except (SeedGuardError, SeedError, SeedStorageError) as exc:
        print(f"Seed refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
