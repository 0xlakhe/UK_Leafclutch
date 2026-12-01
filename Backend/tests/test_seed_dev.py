"""Development seed guards, determinism, idempotency and reset."""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db.ids import uuid7
from scripts.seed_dev import (
    SEED_EDITOR_EMAIL,
    SeedActors,
    SeedGuardError,
    apply_seed,
    build_dataset,
    check_seed_environment,
    reset_seed,
)
from tests.auth_helpers import create_profile

DEV_REF = "abcdefghijklmnopqrst"
POOL_URL = (
    f"postgresql+asyncpg://leafclutch_api.{DEV_REF}:pw@"
    "aws-0-eu-west-2.pooler.supabase.com:5432/postgres"
)
LOCAL_URL = "postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch"
SUPABASE_URL = f"https://{DEV_REF}.supabase.co"


def seed_settings(**overrides) -> Settings:
    values = {
        "app_env": "development",
        "database_url": POOL_URL,
        "supabase_url": SUPABASE_URL,
        "supabase_secret_key": "sb_secret_test",
        "_env_file": None,
    }
    values.update(overrides)
    return Settings(**values)


def test_seed_refuses_a_non_development_environment() -> None:
    with pytest.raises(SeedGuardError):
        check_seed_environment(seed_settings(app_env="production"))


def test_seed_refuses_an_unrelated_database_host() -> None:
    other = (
        "postgresql+asyncpg://leafclutch_api.otherref:secret@"
        "aws-0-eu-west-2.pooler.supabase.com:5432/postgres"
    )
    with pytest.raises(SeedGuardError):
        check_seed_environment(seed_settings(database_url=other))

    direct = "postgresql+asyncpg://postgres:pw@db.otherref.supabase.co:5432/postgres"
    with pytest.raises(SeedGuardError):
        check_seed_environment(seed_settings(database_url=direct))


def test_seed_allows_only_the_dev_project() -> None:
    check_seed_environment(seed_settings())
    with pytest.raises(SeedGuardError):
        check_seed_environment(seed_settings(database_url=LOCAL_URL))


def test_seed_requires_a_dev_supabase_project() -> None:
    with pytest.raises(SeedGuardError):
        check_seed_environment(seed_settings(supabase_url=None))


def test_the_dataset_ids_are_deterministic() -> None:
    actors = SeedActors(admin_id=uuid4(), editor_id=uuid4())

    first = build_dataset(actors, today=date(2026, 12, 1))
    second = build_dataset(actors, today=date(2027, 6, 1))

    assert first.ids() == second.ids()
    assert first.media_ids() == second.media_ids()
    assert first.version_ids() == second.version_ids()


def test_seed_evidence_is_pdf_and_fits_the_private_bucket() -> None:
    plan = build_dataset(today=date(2026, 12, 1))
    evidence = [media for media in plan.media if media.bucket == "proof-evidence"]

    assert len(evidence) == 2

    for media in evidence:
        assert media.mime_type == "application/pdf"
        assert media.filename.endswith(".pdf")
        assert media.object_key.endswith(".pdf")
        assert media.data.startswith(b"%PDF-")
        assert b"SAMPLE" in media.data
        assert b"Sample evidence" in media.data

    assert all(media.mime_type != "text/plain" for media in plan.media)


class FakeSeedStorage:
    def __init__(self) -> None:
        self.uploads: list[tuple[str, str, str, bytes]] = []

    async def upload(
        self, *, bucket: str, object_key: str, content_type: str, data: bytes
    ) -> None:
        self.uploads.append((bucket, object_key, content_type, data))


async def seed_non_seed_hero(db_session) -> UUID:
    version_id = uuid7()
    hero_id = await db_session.scalar(
        text("SELECT id FROM page_sections WHERE section_key = 'hero'")
    )
    await db_session.execute(
        text(
            "INSERT INTO page_section_versions "
            "(id, page_section_id, version_number, payload) "
            "VALUES (:id, :section, 1, CAST(:payload AS jsonb))"
        ),
        {
            "id": version_id,
            "section": hero_id,
            "payload": '{"section_key": "hero", "headline": "Non-seed hero"}',
        },
    )
    await db_session.execute(
        text(
            "UPDATE page_sections SET published_version_id = :version "
            "WHERE id = :id"
        ),
        {"version": version_id, "id": hero_id},
    )
    return version_id


async def seed_non_seed_faq(db_session) -> UUID:
    faq_id = uuid7()
    version_id = uuid7()
    await db_session.execute(
        text(
            "INSERT INTO faqs (id, published_sort_order) VALUES (:id, 99)"
        ),
        {"id": faq_id},
    )
    await db_session.execute(
        text(
            "INSERT INTO faq_versions (id, faq_id, version_number, question, answer) "
            "VALUES (:id, :faq, 1, 'Non-seed question', 'Non-seed answer')"
        ),
        {"id": version_id, "faq": faq_id},
    )
    await db_session.execute(
        text("UPDATE faqs SET published_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": faq_id},
    )
    return faq_id


async def test_apply_is_idempotent_and_reset_restores_non_seed_state(
    api, db_session
) -> None:
    admin_id = await create_profile(
        db_session, role="Admin", email="seed-admin@example.test"
    )
    editor_id = await create_profile(
        db_session, role="Editor", email=SEED_EDITOR_EMAIL
    )
    hero_version = await seed_non_seed_hero(db_session)
    non_seed_faq = await seed_non_seed_faq(db_session)
    plan = build_dataset(SeedActors(admin_id, editor_id), today=date(2026, 12, 1))
    storage = FakeSeedStorage()

    first = await apply_seed(db_session, plan, storage)

    assert first.inserted > 0
    assert first.uploads == len(plan.media)
    assert len(storage.uploads) == len(plan.media)

    site = await api.client.get("/api/v1/public/site")
    landing = await api.client.get("/api/v1/public/landing")
    legal = await api.client.get("/api/v1/public/legal/privacy")

    assert site.status_code == 200
    assert site.json()["legal_name"] == "Leafclutch Sample Ltd"
    assert site.json()["seo_defaults"]["default_social_image_url"].startswith(
        "https://test-project.supabase.co/storage/v1/object/public/"
    )
    assert landing.status_code == 200
    assert {section["key"] for section in landing.json()["sections"]} == {
        "hero",
        "proof_figures",
        "services",
        "not_sure",
        "featured_work",
        "how_we_work",
        "about",
        "testimonials",
        "faqs",
        "contact",
    }
    assert {project["slug"] for project in landing.json()["featured_projects"]} == {
        "sample-project-one",
        "sample-project-two",
    }
    assert legal.status_code == 200
    assert "Sample privacy notice" in legal.json()["title"]
    draft_state = await db_session.scalar(
        text(
            "SELECT draft_state FROM projects WHERE slug = 'sample-project-one'"
        )
    )
    assert draft_state == "in_review"

    second = await apply_seed(db_session, plan, storage)

    assert second.inserted == 0
    assert second.updated == 0
    assert second.restored == 0
    assert second.uploads == 0
    assert len(storage.uploads) == len(plan.media)

    await reset_seed(db_session, plan)

    site_after = await api.client.get("/api/v1/public/site")
    landing_after = await api.client.get("/api/v1/public/landing")
    assert site_after.status_code == 404
    assert landing_after.status_code == 200
    assert [section["key"] for section in landing_after.json()["sections"]] == [
        "hero"
    ]
    assert landing_after.json()["sections"][0]["payload"]["headline"] == (
        "Non-seed hero"
    )
    assert landing_after.json()["featured_projects"] == []
    assert [faq["question"] for faq in landing_after.json()["faqs"]] == [
        "Non-seed question"
    ]
    assert await db_session.scalar(
        text(
            "SELECT count(*) FROM faqs "
            "WHERE id = :id AND deleted_at IS NULL"
        ),
        {"id": non_seed_faq},
    ) == 1
    assert await db_session.scalar(
        text("SELECT count(*) FROM users WHERE id = :id"), {"id": admin_id}
    ) == 1

    hero_pointer = await db_session.scalar(
        text(
            "SELECT published_version_id FROM page_sections "
            "WHERE section_key = 'hero'"
        )
    )
    assert hero_pointer == hero_version

    third = await apply_seed(db_session, plan, storage)

    assert third.inserted > 0
    site_again = await api.client.get("/api/v1/public/site")
    assert site_again.status_code == 200
    assert site_again.json()["legal_name"] == "Leafclutch Sample Ltd"
