"""P5.1, P5.2 and P5.4: projects, proof items, approvals and category dependency.

The suite runs against the local Docker PostgreSQL through the shared
transactional fixtures. Tokens are minted locally, Storage is the fake adapter
and the Next.js revalidation hook stays unconfigured. Audit assertions check
that client contact names, evidence object keys and editorial copy never reach
an audit row.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text

from tests.auth_helpers import create_profile, mint_token

PROJECTS = "/api/v1/admin/content/projects"

PROOF_ITEMS = "/api/v1/admin/content/proof-items"

CATEGORIES = "/api/v1/admin/content/service-categories"

APPROVALS = "/api/v1/admin/approvals"

MEDIA = "/api/v1/admin/media"

UPLOADS = f"{MEDIA}/uploads"

PREVIEW = "/api/v1/admin/preview"

PUBLIC_LANDING = "/api/v1/public/landing"

def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}

async def staff_headers(
    db_session,
    private_key,
    *,
    role: str = "Admin",
    aal: str = "aal2",
    name: str | None = None,
) -> tuple[UUID, dict[str, str]]:
    user_id = await create_profile(
        db_session,
        role=role,
        name=name or f"{role} user",
        last_seen_at=datetime.now(UTC),
    )
    return user_id, bearer(mint_token(private_key, sub=user_id, aal=aal))

async def upload_media(
    api,
    headers: dict[str, str],
    *,
    visibility: str = "public",
    mime_type: str = "image/jpeg",
    filename: str = "image.jpg",
    byte_size: int = 1024,
    alt_text: str | None = "A project image",
) -> str:
    payload: dict[str, Any] = {
        "filename": filename,
        "mime_type": mime_type,
        "byte_size": byte_size,
        "visibility": visibility,
    }
    if alt_text is not None:
        payload["alt_text"] = alt_text
    presigned = await api.client.post(UPLOADS, json=payload, headers=headers)
    assert presigned.status_code == 201, presigned.text
    upload = presigned.json()
    completed = await api.client.post(
        MEDIA,
        json={
            "bucket": upload["bucket"],
            "object_key": upload["object_key"],
            "original_filename": filename,
            "mime_type": mime_type,
            "byte_size": byte_size,
            "checksum": "sha256:test",
            "width": 1200,
            "height": 800,
            "alt_text": alt_text,
            "visibility": visibility,
        },
        headers=headers,
    )
    assert completed.status_code == 201, completed.text
    return completed.json()["id"]

async def create_category(api, headers: dict[str, str], *, slug: str) -> dict[str, Any]:
    response = await api.client.post(
        CATEGORIES,
        json={
            "slug": slug,
            "data": {
                "collection": "service-categories",
                "name": f"Category {slug}",
            },
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()

async def publish(api, headers: dict[str, str], path: str, item_id: str):
    return await api.client.post(f"{path}/{item_id}/publish", headers=headers)

def project_data(
    *,
    title: str = "Alpha project",
    category_id: UUID | str | None = None,
    media: list[dict[str, Any]] | None = None,
    result: str | None = "A real result",
) -> dict[str, Any]:
    return {
        "collection": "projects",
        "title": title,
        "client_need": "A conversion-focused site.",
        "work_done": "Design and build.",
        "result": result,
        "technologies": ["Python", "PostgreSQL"],
        "service_category_id": str(category_id) if category_id else None,
        "media": media or [],
    }

async def create_project(
    api,
    headers: dict[str, str],
    *,
    slug: str = "alpha-project",
    title: str = "Alpha project",
    category_id: UUID | str | None = None,
    media: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    response = await api.client.post(
        PROJECTS,
        json={
            "slug": slug,
            "data": project_data(
                title=title, category_id=category_id, media=media
            ),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()

def proof_data(
    *,
    kind: str = "figure",
    media_id: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    payloads: dict[str, dict[str, Any]] = {
        "figure": {
            "kind": "figure",
            "value": "24",
            "label": "Projects delivered",
        },
        "testimonial": {
            "kind": "testimonial",
            "quote": "They shipped on time.",
            "attribution_name": "Alex Example",
        },
        "logo": {
            "kind": "logo",
            "organisation_name": "Acme",
            "website_url": "https://acme.example",
        },
    }
    payload = {**payloads[kind], **overrides}
    return {
        "collection": "proof-items",
        "media_id": media_id,
        "payload": payload,
    }

async def create_proof_item(
    api,
    headers: dict[str, str],
    *,
    kind: str = "figure",
    media_id: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    response = await api.client.post(
        PROOF_ITEMS,
        json={"kind": kind, "data": proof_data(kind=kind, media_id=media_id, **overrides)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()

async def save_draft(
    api,
    path: str,
    item_id: str,
    headers: dict[str, str],
    data: dict[str, Any],
    *,
    expected_version_id: str | None = None,
):
    body: dict[str, Any] = {"data": data}
    if expected_version_id is not None:
        body["expected_version_id"] = expected_version_id
    return await api.client.put(
        f"{path}/{item_id}/draft", json=body, headers=headers
    )

async def read_detail(api, path: str, item_id: str, headers: dict[str, str]) -> dict[str, Any]:
    response = await api.client.get(f"{path}/{item_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()

async def landing(api) -> dict[str, Any]:
    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200, response.text
    return response.json()

def london_date() -> date:
    return datetime.now(UTC).astimezone(ZoneInfo("Europe/London")).date()

async def private_evidence(api, headers: dict[str, str]) -> str:
    return await upload_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="permission.pdf",
        alt_text=None,
    )

async def record_approval(
    api,
    headers: dict[str, str],
    *,
    evidence_id: str,
    project_version_id: str | None = None,
    proof_item_version_id: str | None = None,
    approved_on: date | None = None,
    expires_on: date | None = None,
    approved_by: str = "CLIENT-CONTACT-NAME",
):
    return await api.client.post(
        APPROVALS,
        json={
            "project_version_id": project_version_id,
            "proof_item_version_id": proof_item_version_id,
            "approved_by": approved_by,
            "approved_on": (approved_on or london_date()).isoformat(),
            "expires_on": expires_on.isoformat() if expires_on else None,
            "evidence_media_id": evidence_id,
        },
        headers=headers,
    )

async def approval_audit(db_session) -> list[dict[str, Any]]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_type, entity_id, summary, "
                "changes::text AS changes FROM audit_log "
                "WHERE action LIKE 'approval.%' ORDER BY created_at, id"
            )
        )
    ).all()
    return [row._asdict() for row in rows]
