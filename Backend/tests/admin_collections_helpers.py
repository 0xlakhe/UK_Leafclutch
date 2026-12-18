"""P4.3-P4.6: services, categories, FAQs, site settings and legal pages.

The tests use the local Docker PostgreSQL through the shared transactional
fixtures. Tokens are minted locally; no Supabase project or Next.js hook is
called. Audit assertions check that editorial copy never reaches an audit row.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text

from tests.auth_helpers import create_profile, mint_token

SERVICES = "/api/v1/admin/content/services"

CATEGORIES = "/api/v1/admin/content/service-categories"

PROJECTS = "/api/v1/admin/content/projects"

PROOF_ITEMS = "/api/v1/admin/content/proof-items"

FAQS = "/api/v1/admin/content/faqs"

LEGAL = "/api/v1/admin/content/legal-pages"

SETTINGS = "/api/v1/admin/content/site-settings"

PREVIEW = "/api/v1/admin/preview"

PUBLIC_LANDING = "/api/v1/public/landing"

PUBLIC_SITE = "/api/v1/public/site"

PUBLIC_LEGAL = "/api/v1/public/legal"

LEGAL_KEYS = ["privacy", "cookies", "terms", "accessibility"]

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

def service_data(
    category_id: UUID | str,
    *,
    title: str = "Web development",
    short_description: str = "Sites that convert.",
) -> dict[str, Any]:
    return {
        "collection": "services",
        "category_id": str(category_id),
        "title": title,
        "short_description": short_description,
    }

def category_data(*, name: str = "Build") -> dict[str, Any]:
    return {"collection": "service-categories", "name": name}

def faq_data(*, question: str = "How long?", answer: str = "Six weeks.") -> dict[str, Any]:
    return {"collection": "faqs", "question": question, "answer": answer}

def settings_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "collection": "site-settings",
        "legal_name": "Leafclutch UK Ltd",
        "country_of_incorporation": "England and Wales",
        "geographic_address": "1 Example Street, London",
        "contact_email": "hello@example.test",
        "phone": None,
        "home_registry": "Companies House",
        "registration_number": "00000000",
        "head_office_location": "London",
        "legal_form": "Private limited company",
        "limited_liability_status": "Limited liability",
        "insolvency_information": None,
        "vat_number": None,
        "working_hours": [
            {"day": "Monday", "closed": False, "opens": "09:00", "closes": "17:00"},
            {"day": "Sunday", "closed": True},
        ],
        "footer_links": [{"label": "Privacy", "href": "/privacy"}],
        "seo_defaults": {
            "meta_title": "Leafclutch",
            "meta_description": "Websites for UK clients.",
        },
    }
    data.update(overrides)
    return data

def legal_data(
    *,
    title: str = "Privacy notice",
    body: str = "# Privacy\n\nWe handle data carefully.",
    effective_on: str = "2026-11-28",
) -> dict[str, Any]:
    return {
        "collection": "legal-pages",
        "title": title,
        "body": body,
        "effective_on": effective_on,
    }

async def create_item(api, path: str, headers: dict[str, str], payload: dict[str, Any]):
    return await api.client.post(path, json=payload, headers=headers)

async def create_category(
    api, headers: dict[str, str], *, slug: str, name: str = "Build"
) -> dict[str, Any]:
    response = await create_item(
        api, CATEGORIES, headers, {"slug": slug, "data": category_data(name=name)}
    )
    assert response.status_code == 201, response.text
    return response.json()

async def create_service(
    api,
    headers: dict[str, str],
    *,
    slug: str,
    category_id: UUID | str,
    title: str = "Web development",
) -> dict[str, Any]:
    response = await create_item(
        api,
        SERVICES,
        headers,
        {
            "slug": slug,
            "data": service_data(category_id, title=title),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()

async def save_draft(
    api,
    path: str,
    item_id: UUID | str,
    headers: dict[str, str],
    data: dict[str, Any],
    *,
    expected_version_id: str | None = None,
    if_match: str | None = None,
):
    body: dict[str, Any] = {"data": data}
    if expected_version_id is not None:
        body["expected_version_id"] = expected_version_id
    request_headers = dict(headers)
    if if_match is not None:
        request_headers["If-Match"] = if_match
    return await api.client.put(
        f"{path}/{item_id}/draft", json=body, headers=request_headers
    )

async def publish(
    api, path: str, item_id: UUID | str, headers: dict[str, str]
):
    return await api.client.post(f"{path}/{item_id}/publish", headers=headers)

async def order(
    api, path: str, headers: dict[str, str], items: list[tuple[UUID | str, int]]
):
    return await api.client.post(
        f"{path}/order",
        json={"items": [{"id": str(item), "position": position} for item, position in items]},
        headers=headers,
    )

async def content_audit(db_session) -> list[dict[str, Any]]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_type, entity_id, actor_user_id, summary, "
                "changes::text AS changes FROM audit_log "
                "WHERE action LIKE 'content.%' OR action = 'legal.approve' "
                "ORDER BY created_at, id"
            )
        )
    ).all()
    return [row._asdict() for row in rows]

async def legal_id(db_session, key: str) -> UUID:
    value = await db_session.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = :key"), {"key": key}
    )
    assert value is not None
    return value

async def settings_id(db_session) -> UUID:
    value = await db_session.scalar(
        text("SELECT id FROM site_settings WHERE settings_key = 'site'")
    )
    assert value is not None
    return value

async def landing_services(api) -> list[dict[str, Any]]:
    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200
    return response.json()["services"]

async def create_faq(
    api,
    headers: dict[str, str],
    *,
    question: str,
    answer: str = "An answer.",
) -> dict[str, Any]:
    response = await create_item(
        api, FAQS, headers, {"data": faq_data(question=question, answer=answer)}
    )
    assert response.status_code == 201, response.text
    return response.json()

async def landing_faqs(api) -> list[dict[str, Any]]:
    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200
    return response.json()["faqs"]

async def approve(
    api,
    item_id: UUID | str,
    headers: dict[str, str],
    version_id: str,
):
    return await api.client.post(
        f"/api/v1/admin/legal-pages/{item_id}/approve",
        json={"version_id": version_id},
        headers=headers,
    )
