import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    create_async_engine,
)

# Tests run against the local Docker database and roll their data back. The
# repository's `.env` may point at a Supabase project, so select the test
# database explicitly and fail closed if it is not local. Never point the
# suite at Supabase, staging or production.
TEST_DATABASE_URL = os.environ.get(
    "LEAFCLUTCH_TEST_DATABASE_URL",
    "postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch",
)
if urlparse(TEST_DATABASE_URL).hostname not in {"localhost", "127.0.0.1", "::1"}:
    raise RuntimeError(
        "Tests must use a local PostgreSQL database; set "
        "LEAFCLUTCH_TEST_DATABASE_URL to the local Docker instance."
    )
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

# Supabase values are inert placeholders. Tests inject a locally generated
# JWKS and a mocked Admin API; nothing here can reach a real project.
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
os.environ["SUPABASE_SECRET_KEY"] = "sb_secret_test"
os.environ["SUPABASE_JWKS_URL"] = (
    "https://test-project.supabase.co/auth/v1/.well-known/jwks.json"
)
os.environ["SUPABASE_JWT_ISSUER"] = "https://test-project.supabase.co/auth/v1"
os.environ["SUPABASE_JWT_AUDIENCE"] = "authenticated"
os.environ["BFF_SHARED_SECRET"] = "test-bff-secret"

# Enquiry settings are inert test values; Turnstile is injected as a fake and
# the outbox worker is only ever given a fake sender.
os.environ["TURNSTILE_SECRET_KEY"] = "test-turnstile-secret"
os.environ["ENQUIRY_NOTIFY_EMAIL"] = "enquiries@example.test"
os.environ["ENQUIRY_FALLBACK_EMAIL"] = "hello@example.test"
os.environ["EMAIL_FROM"] = "Leafclutch <no-reply@example.test>"
os.environ["EMAIL_REPLY_TO"] = "hello@example.test"

# The private Next.js revalidation hook stays unconfigured in tests; publishing
# must never reach a real frontend route.
os.environ["NEXT_REVALIDATE_URL"] = ""
os.environ["REVALIDATE_SECRET"] = ""

# Sentry is a safe no-op in tests; no event may leave the process.
os.environ["SENTRY_DSN"] = ""
os.environ["SENTRY_ENVIRONMENT"] = "test"

from app.core.config import get_settings  # noqa: E402

if TYPE_CHECKING:
    from app.core.rate_limit import FixedWindowRateLimiter
    from tests.auth_helpers import FakeSupabaseAdmin
    from tests.enquiry_helpers import FakeTurnstileVerifier
    from tests.media_helpers import FakeStorage

TEST_ISSUER = os.environ["SUPABASE_JWT_ISSUER"]
TEST_AUDIENCE = os.environ["SUPABASE_JWT_AUDIENCE"]
TEST_BFF_SECRET = os.environ["BFF_SHARED_SECRET"]


@pytest_asyncio.fixture
async def db() -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()
    await engine.dispose()


@asynccontextmanager
async def expect_db_error(connection: AsyncConnection, match: str | None = None):
    with pytest.raises(DBAPIError) as raised:
        async with connection.begin_nested():
            yield
    if match:
        assert match in str(raised.value)


async def create_auth_user(connection: AsyncConnection, email: str | None = None):
    """Insert the local Supabase ``auth.users`` stub row a profile needs."""
    from app.db.ids import uuid7

    user_id = uuid7()
    await connection.execute(
        text("INSERT INTO auth.users (id, email) VALUES (:id, :email)"),
        {"id": user_id, "email": email or f"{user_id.hex}@example.test"},
    )
    return user_id


async def create_user(connection: AsyncConnection, role: str = "Admin"):
    user_id = await create_auth_user(connection)
    await connection.execute(
        text(
            "INSERT INTO users (id, name, email, role) "
            "VALUES (:id, :name, :email, :role)"
        ),
        {
            "id": user_id,
            "name": "Test user",
            "email": f"{user_id.hex}@example.test",
            "role": role,
        },
    )
    return user_id


async def create_private_media(connection: AsyncConnection, uploader_id=None):
    from app.db.ids import uuid7

    media_id = uuid7()
    await connection.execute(
        text(
            "INSERT INTO media "
            "(id, bucket, object_key, original_filename, mime_type, byte_size, checksum, "
            "visibility, uploader_user_id) "
            "VALUES (:id, 'evidence', :key, 'evidence.pdf', 'application/pdf', 1, 'abc', "
            "'private', :uploader)"
        ),
        {"id": media_id, "key": f"{media_id.hex}.pdf", "uploader": uploader_id},
    )
    return media_id


async def create_project(connection: AsyncConnection, service_category_id=None):
    from app.db.ids import uuid7

    project_id = uuid7()
    version_id = uuid7()
    await connection.execute(
        text("INSERT INTO projects (id, slug) VALUES (:id, :slug)"),
        {"id": project_id, "slug": f"project-{project_id.hex}"},
    )
    await connection.execute(
        text(
            "INSERT INTO project_versions "
            "(id, project_id, version_number, title, client_need, work_done, "
            "service_category_id) "
            "VALUES (:version, :project, 1, 'Title', 'Need', 'Work', :category)"
        ),
        {
            "version": version_id,
            "project": project_id,
            "category": service_category_id,
        },
    )
    return project_id, version_id


async def create_proof_item(connection: AsyncConnection):
    import json

    from app.db.ids import uuid7

    item_id = uuid7()
    version_id = uuid7()
    await connection.execute(
        text("INSERT INTO proof_items (id, kind) VALUES (:id, 'figure')"), {"id": item_id}
    )
    await connection.execute(
        text(
            "INSERT INTO proof_item_versions (id, proof_item_id, version_number, payload) "
            "VALUES (:version, :item, 1, CAST(:payload AS jsonb))"
        ),
        {
            "version": version_id,
            "item": item_id,
            "payload": json.dumps({"kind": "figure", "value": "1", "label": "Label"}),
        },
    )
    return item_id, version_id


async def create_privacy_version(connection: AsyncConnection, author_id):
    from app.db.ids import uuid7

    page_id = await connection.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = 'privacy'")
    )
    version_id = uuid7()
    await connection.execute(
        text(
            "INSERT INTO legal_page_versions "
            "(id, legal_page_id, version_number, title, body, effective_on, author_id) "
            "VALUES (:version, :page, 1, 'Privacy', 'Body', CURRENT_DATE, :author)"
        ),
        {"version": version_id, "page": page_id, "author": author_id},
    )
    return version_id


async def create_enquiry(connection: AsyncConnection):
    from app.db.ids import uuid7

    author_id = await create_user(connection)
    privacy_version_id = await create_privacy_version(connection, author_id)
    enquiry_id = uuid7()
    await connection.execute(
        text(
            "INSERT INTO enquiries "
            "(id, name, email, service_label, message, source_page, "
            "consent_notice_version_id, consent_notice_version_label) "
            "VALUES (:id, 'Name', :email, 'Service', 'Message', '/', :version, 'Version 1')"
        ),
        {"id": enquiry_id, "email": f"{enquiry_id.hex}@example.test", "version": privacy_version_id},
    )
    return enquiry_id


@pytest.fixture(scope="session")
def keypair():
    from tests.auth_helpers import generate_keypair

    return generate_keypair()


@pytest.fixture
def verifier(keypair):
    from app.core.security import StaticJwksProvider, SupabaseTokenVerifier
    from tests.auth_helpers import KID, public_key

    _, jwk = keypair
    return SupabaseTokenVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwks=StaticJwksProvider({KID: public_key(jwk)}),
    )


@pytest_asyncio.fixture
async def db_session(db: AsyncConnection) -> AsyncIterator[AsyncSession]:
    """A session joined to the test transaction so commits become savepoints."""
    async with AsyncSession(
        bind=db,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    ) as session:
        yield session


@dataclass
class ApiHarness:
    client: AsyncClient
    admin: "FakeSupabaseAdmin"
    session: AsyncSession
    turnstile: "FakeTurnstileVerifier"
    rate_limiter: "FixedWindowRateLimiter"
    storage: "FakeStorage"


@pytest_asyncio.fixture
async def api(db_session: AsyncSession, verifier) -> AsyncIterator[ApiHarness]:
    from app.core.rate_limit import FixedWindowRateLimiter
    from app.db.session import get_session
    from app.features.auth.dependencies import (
        get_supabase_admin_client,
        get_token_verifier,
    )
    from app.features.enquiries.dependencies import (
        get_rate_limiter,
        get_turnstile_verifier,
    )
    from app.features.media.dependencies import get_storage_adapter
    from app.main import app
    from tests.auth_helpers import FakeSupabaseAdmin
    from tests.enquiry_helpers import FakeTurnstileVerifier
    from tests.media_helpers import FakeStorage

    admin = FakeSupabaseAdmin()
    turnstile = FakeTurnstileVerifier()
    rate_limiter = FixedWindowRateLimiter()
    storage = FakeStorage()

    async def create_auth_stub(email: str, user_id) -> None:
        await db_session.execute(
            text("INSERT INTO auth.users (id, email) VALUES (:id, :email)"),
            {"id": user_id, "email": email},
        )

    admin.on_create = create_auth_stub

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    app.dependency_overrides[get_supabase_admin_client] = lambda: admin
    app.dependency_overrides[get_rate_limiter] = lambda: rate_limiter
    app.dependency_overrides[get_turnstile_verifier] = lambda: turnstile
    app.dependency_overrides[get_storage_adapter] = lambda: storage
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={
                "X-BFF-Secret": TEST_BFF_SECRET,
                "X-Client-IP": "127.0.0.1",
            },
        ) as client:
            yield ApiHarness(
                client=client,
                admin=admin,
                session=db_session,
                turnstile=turnstile,
                rate_limiter=rate_limiter,
                storage=storage,
            )
    finally:
        app.dependency_overrides.clear()
