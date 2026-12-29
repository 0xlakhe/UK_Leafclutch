"""Development seed guards, determinism, idempotency and reset."""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db.ids import uuid7
from scripts.seed_dev import (
    SEED_ADMIN_EMAIL,
    SEED_EDITOR_EMAIL,
    LocalSeedStorage,
    SeedActors,
    SeedGuardError,
    SeedStorageError,
    apply_local_seed,
    apply_seed,
    build_dataset,
    check_local_seed_environment,
    check_seed_environment,
    local_seed_settings,
    main,
    parse_args,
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


def test_local_seed_uses_the_local_database_and_never_supabase(
    monkeypatch,
) -> None:
    monkeypatch.delenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", raising=False)
    hosted = seed_settings(
        migration_database_url=POOL_URL,
        supabase_jwks_url=f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json",
        supabase_jwt_issuer=f"{SUPABASE_URL}/auth/v1",
        bff_shared_secret="hosted-bff-secret",
        turnstile_secret_key="hosted-turnstile-secret",
        resend_api_key="hosted-resend-secret",
        seed_editor_password="hosted-editor-password",
        next_revalidate_url="https://example.test/revalidate",
        revalidate_secret="hosted-revalidate-secret",
        sentry_dsn="https://public@example.test/1",
    )

    settings = local_seed_settings(hosted)

    assert settings.database_url == LOCAL_URL
    assert settings.migration_database_url is None
    assert settings.supabase_url is None
    assert settings.supabase_secret_key is None
    assert settings.supabase_jwks_url is None
    assert settings.supabase_jwt_issuer is None
    assert settings.bff_shared_secret is None
    assert settings.turnstile_secret_key is None
    assert settings.resend_api_key is None
    assert settings.seed_editor_password is None
    assert settings.next_revalidate_url is None
    assert settings.revalidate_secret is None
    assert settings.sentry_dsn is None
    assert hosted.database_url == POOL_URL
    assert hosted.supabase_secret_key == "sb_secret_test"
    check_local_seed_environment(settings)


def test_local_seed_settings_discard_hosted_environment_without_env_file(
    monkeypatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", POOL_URL)
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setenv("BFF_SHARED_SECRET", "hosted-bff-secret")
    monkeypatch.setenv("RESEND_API_KEY", "hosted-resend-secret")
    monkeypatch.delenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", raising=False)

    settings = local_seed_settings()

    assert settings.database_url == LOCAL_URL
    assert settings.supabase_url is None
    assert settings.supabase_secret_key is None
    assert settings.bff_shared_secret is None
    assert settings.resend_api_key is None
    check_local_seed_environment(settings)


def test_local_seed_settings_ignore_a_hosted_dotenv_file(
    tmp_path, monkeypatch
) -> None:
    (tmp_path / ".env").write_text(
        "\n".join(
            (
                "APP_ENV=production",
                f"DATABASE_URL={POOL_URL}",
                f"SUPABASE_URL={SUPABASE_URL}",
                "SUPABASE_SECRET_KEY=sb_secret_hosted",
                "BFF_SHARED_SECRET=hosted-bff-secret",
                "RESEND_API_KEY=hosted-resend-secret",
                "SEED_EDITOR_PASSWORD=hosted-editor-password",
                "NEXT_REVALIDATE_URL=https://example.test/revalidate",
                "REVALIDATE_SECRET=hosted-revalidate-secret",
                "SENTRY_DSN=https://public@example.test/1",
            )
        )
    )
    for name in (
        "APP_ENV",
        "DATABASE_URL",
        "MIGRATION_DATABASE_URL",
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_JWKS_URL",
        "SUPABASE_JWT_ISSUER",
        "BFF_SHARED_SECRET",
        "TURNSTILE_SECRET_KEY",
        "RESEND_API_KEY",
        "SEED_EDITOR_PASSWORD",
        "NEXT_REVALIDATE_URL",
        "REVALIDATE_SECRET",
        "SENTRY_DSN",
        "LEAFCLUTCH_LOCAL_SEED_DATABASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)

    settings = local_seed_settings()

    assert settings.app_env == "development"
    assert settings.database_url == LOCAL_URL
    assert settings.supabase_url is None
    assert settings.supabase_secret_key is None
    assert settings.bff_shared_secret is None
    assert settings.resend_api_key is None
    assert settings.seed_editor_password is None
    assert settings.next_revalidate_url is None
    assert settings.revalidate_secret is None
    assert settings.sentry_dsn is None
    check_local_seed_environment(settings)


def test_local_seed_refuses_hosted_or_remote_database_targets(monkeypatch) -> None:
    monkeypatch.delenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", raising=False)
    hosted = [
        POOL_URL,
        "postgresql+asyncpg://postgres:pw@db.otherref.supabase.co:5432/postgres",
        "postgresql+asyncpg://leafclutch:leafclutch@192.168.1.10:5432/leafclutch",
    ]
    for database_url in hosted:
        with pytest.raises(SeedGuardError):
            check_local_seed_environment(
                local_seed_settings(seed_settings(), database_url=database_url)
            )

    with pytest.raises(SeedGuardError):
        check_local_seed_environment(
            local_seed_settings(seed_settings(app_env="production"))
        )

    with pytest.raises(SeedGuardError):
        check_local_seed_environment(seed_settings(database_url=LOCAL_URL))

    for supabase_override in (
        {
            "supabase_url": None,
            "supabase_secret_key": None,
            "supabase_jwks_url": "https://x.test/jwks",
        },
        {
            "supabase_url": None,
            "supabase_secret_key": None,
            "supabase_jwt_issuer": "https://x.test/auth",
        },
    ):
        with pytest.raises(SeedGuardError):
            check_local_seed_environment(
                seed_settings(database_url=LOCAL_URL, **supabase_override)
            )

    monkeypatch.setenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", POOL_URL)
    with pytest.raises(SeedGuardError):
        check_local_seed_environment(local_seed_settings(seed_settings()))


def test_local_seed_accepts_an_explicit_localhost_override(monkeypatch) -> None:
    override = "postgresql+asyncpg://leafclutch:leafclutch@127.0.0.1:5432/leafclutch"
    monkeypatch.setenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", override)

    settings = local_seed_settings(seed_settings())

    assert settings.database_url == override
    check_local_seed_environment(settings)


def test_seed_cli_has_an_explicit_local_mode_and_refuses_hosted_override(
    monkeypatch, capsys
) -> None:
    import scripts.seed_dev as seed_dev

    assert parse_args(["--local", "--yes"]).local is True
    assert parse_args(["--yes"]).local is False

    def forbidden_get_settings():
        raise AssertionError("local seed must not load the hosted .env settings")

    monkeypatch.setattr(seed_dev, "get_settings", forbidden_get_settings)
    monkeypatch.setenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", POOL_URL)
    assert main(["--local", "--yes"]) == 1
    captured = capsys.readouterr()
    assert "Seed refused" in captured.err
    assert "local" in captured.err.lower()


async def test_local_seed_storage_stays_within_its_media_root(tmp_path) -> None:
    storage = LocalSeedStorage(tmp_path)
    outside = tmp_path.parent / "escape.txt"

    for bucket, object_key in (
        ("..", "escape.txt"),
        ("site-media", "../../escape.txt"),
        ("/tmp", "escape.txt"),
    ):
        with pytest.raises(SeedStorageError):
            await storage.upload(
                bucket=bucket,
                object_key=object_key,
                content_type="text/plain",
                data=b"escape",
            )
    assert not outside.exists()

    await storage.upload(
        bucket="site-media",
        object_key="sample/media/file.txt",
        content_type="text/plain",
        data=b"safe",
    )
    assert (tmp_path / "site-media" / "sample" / "media" / "file.txt").read_bytes() == (
        b"safe"
    )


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


async def test_local_seed_uses_local_actors_storage_and_is_repeatable(
    api, db_session, tmp_path, monkeypatch
) -> None:
    import scripts.seed_dev as seed_dev

    class ForbiddenHttpClient:
        def __init__(self, *args, **kwargs) -> None:
            raise AssertionError("local seed must not make HTTP calls")

    monkeypatch.setattr(seed_dev.httpx, "AsyncClient", ForbiddenHttpClient)
    monkeypatch.delenv("LEAFCLUTCH_LOCAL_SEED_DATABASE_URL", raising=False)
    storage = LocalSeedStorage(tmp_path)

    first, setup = await apply_local_seed(
        db_session, storage, today=date(2026, 12, 1)
    )

    assert setup.created_admin is True
    assert setup.created_editor is True
    assert setup.actors.admin_id != setup.actors.editor_id
    assert first.inserted > 0
    plan = build_dataset(setup.actors, today=date(2026, 12, 1))
    assert first.uploads == len(plan.media)
    for media in plan.media:
        assert (tmp_path / media.bucket / media.object_key).is_file()

    roles = dict(
        (
            await db_session.execute(text("SELECT email, role FROM users"))
        ).all()
    )
    assert roles[SEED_ADMIN_EMAIL] == "Admin"
    assert roles[SEED_EDITOR_EMAIL] == "Editor"
    auth_rows = await db_session.scalar(
        text(
            "SELECT count(*) FROM auth.users "
            "WHERE email IN (:admin, :editor)"
        ),
        {"admin": SEED_ADMIN_EMAIL, "editor": SEED_EDITOR_EMAIL},
    )
    assert auth_rows == 2

    site = await api.client.get("/api/v1/public/site")
    assert site.status_code == 200
    assert site.json()["legal_name"] == "Leafclutch Sample Ltd"

    second, setup_again = await apply_local_seed(
        db_session, storage, today=date(2026, 12, 1)
    )
    assert second.inserted == 0
    assert second.updated == 0
    assert second.restored == 0
    assert second.uploads == 0
    assert setup_again.created_admin is False
    assert setup_again.created_editor is False
    assert setup_again.actors == setup.actors

    reset = await reset_seed(db_session, build_dataset(None, today=date(2026, 12, 1)))
    assert reset.updated > 0
    assert (await api.client.get("/api/v1/public/site")).status_code == 404
    assert await db_session.scalar(
        text("SELECT count(*) FROM users WHERE email = :email"),
        {"email": SEED_EDITOR_EMAIL},
    ) == 1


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
    seeded_product_author = await db_session.scalar(
        text(
            "SELECT v.author_id FROM product_versions v "
            "JOIN products p ON p.draft_version_id = v.id "
            "WHERE p.slug = 'sample-product-1'"
        )
    )
    assert seeded_product_author == editor_id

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
