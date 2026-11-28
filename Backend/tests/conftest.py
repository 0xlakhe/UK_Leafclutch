from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.core.config import get_settings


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
    from app.db.types import uuid7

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
    from app.db.types import uuid7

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
    from app.db.types import uuid7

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

    from app.db.types import uuid7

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
    from app.db.types import uuid7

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
    from app.db.types import uuid7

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
