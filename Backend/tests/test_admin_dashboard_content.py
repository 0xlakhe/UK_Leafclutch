from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import event, text

from app.db.ids import uuid7
from tests.admin_dashboard_helpers import (
    BASE,
    _approval,
    _category,
    _faq,
    _freeze_london_today,
    _hide_seed_content,
    _legal_page,
    _media,
    _page_section,
    _project,
    _proof,
    _service,
)
from tests.auth_helpers import create_profile, mint_token
from tests.test_admin_users import bearer, staff_headers


async def test_dashboard_auth_and_headers(api, db_session, keypair) -> None:
    private_key, _ = keypair

    missing = await api.client.get(BASE)
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "invalid_token"

    invalid = await api.client.get(BASE, headers=bearer("not-a-token"))
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "invalid_token"

    outsider = await api.client.get(
        BASE, headers=bearer(mint_token(private_key, sub=uuid4()))
    )
    assert outsider.status_code == 403
    assert outsider.json()["error"]["code"] == "forbidden"

    _, aal1 = await staff_headers(db_session, private_key, aal="aal1")
    aal1_response = await api.client.get(BASE, headers=aal1)
    assert aal1_response.status_code == 403
    assert aal1_response.json()["error"]["code"] == "mfa_required"

    _, disabled = await staff_headers(db_session, private_key, disabled=True)
    disabled_response = await api.client.get(BASE, headers=disabled)
    assert disabled_response.status_code == 403
    assert disabled_response.json()["error"]["code"] == "forbidden"

    _, idle = await staff_headers(
        db_session,
        private_key,
        last_seen_at=datetime.now(UTC) - timedelta(hours=13),
    )
    idle_response = await api.client.get(BASE, headers=idle)
    assert idle_response.status_code == 401
    assert idle_response.json()["error"]["code"] == "session_idle"

    _, admin = await staff_headers(
        db_session,
        private_key,
        role="Admin",
        mfa_enrolled_at=datetime.now(UTC),
    )
    admin_response = await api.client.get(BASE, headers=admin)
    assert admin_response.status_code == 200
    assert admin_response.headers["Cache-Control"] == "no-store"
    assert admin_response.headers["X-Robots-Tag"] == "noindex"
    assert admin_response.headers["X-Request-ID"]

    _, editor = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    editor_response = await api.client.get(BASE, headers=editor)
    assert editor_response.status_code == 200
    assert editor_response.headers["Cache-Control"] == "no-store"
    assert editor_response.headers["X-Robots-Tag"] == "noindex"
    assert editor_response.headers["X-Request-ID"]

async def test_dashboard_window_days_default_custom_and_validation(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )

    default = await api.client.get(BASE, headers=headers)
    assert default.status_code == 200
    body = default.json()
    assert body["window_days"] == 30
    assert body["generated_at"].endswith("Z")
    generated = datetime.fromisoformat(
        body["generated_at"].replace("Z", "+00:00")
    )
    assert abs((datetime.now(UTC) - generated).total_seconds()) < 60

    for window in (1, 7, 365):
        response = await api.client.get(
            BASE, headers=headers, params={"window_days": window}
        )
        assert response.status_code == 200, window
        assert response.json()["window_days"] == window

    for invalid in ("0", "366"):
        response = await api.client.get(
            BASE, headers=headers, params={"window_days": invalid}
        )
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert "window_days" in error["fields"]

async def test_dashboard_role_scoping_and_editor_queries(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    editor_id, _ = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    editor_headers = bearer(
        mint_token(
            private_key,
            sub=editor_id,
            aal="aal2",
            extra={"role": "Admin", "user_metadata": {"role": "Admin"}},
        )
    )
    editor_headers_with_headers = {
        **editor_headers,
        "X-Role": "Admin",
        "X-Required-Role": "Admin",
    }
    await _hide_seed_content(db_session)
    base = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    draft_faq_id, _, _ = await _faq(
        db_session,
        draft_question="Editor draft FAQ",
        updated_at=base + timedelta(minutes=1),
        updated_by=editor_id,
    )
    _, _, _ = await _faq(
        db_session,
        draft_question="Editor published FAQ",
        same_version=True,
        updated_at=base + timedelta(minutes=2),
    )
    project_id, project_version_id, _ = await _project(
        db_session,
        draft_title="Editor project",
        updated_at=base + timedelta(minutes=3),
    )
    assert project_version_id is not None
    evidence_id = await _media(db_session, "private")
    await _media(db_session, "public")
    today = _freeze_london_today(monkeypatch)
    approval_id = await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=1),
        expires_on=today + timedelta(days=5),
        project_version_id=project_version_id,
    )

    statements: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.split()).lower())

    connection = db_session.bind.sync_connection
    event.listen(connection, "before_cursor_execute", capture)
    try:
        editor_response = await api.client.get(
            BASE,
            headers=editor_headers_with_headers,
            params={"window_days": 30, "role": "Admin"},
        )
    finally:
        event.remove(connection, "before_cursor_execute", capture)

    assert editor_response.status_code == 200
    editor_body = editor_response.json()
    assert set(editor_body) == {
        "generated_at",
        "window_days",
        "content",
        "approvals",
        "media",
        "enquiries",
        "staff",
        "activity",
        "recent_activity",
    }
    assert editor_body["enquiries"] is None
    assert editor_body["staff"] is None
    assert editor_body["activity"] is None
    assert editor_body["recent_activity"] is None
    assert editor_body["content"]["pipeline"] == {
        "draft": 2,
        "in_review": 0,
        "unpublished_changes": 0,
        "published": 1,
        "total": 3,
    }
    assert editor_body["content"]["by_collection"] == [
        {"collection": "page-sections", "total": 0, "to_review": 0},
        {"collection": "services", "total": 0, "to_review": 0},
        {"collection": "service-categories", "total": 0, "to_review": 0},
        {"collection": "projects", "total": 1, "to_review": 1},
        {"collection": "proof-items", "total": 0, "to_review": 0},
        {"collection": "faqs", "total": 2, "to_review": 1},
        {"collection": "legal-pages", "total": 0, "to_review": 0},
    ]
    assert editor_body["content"]["review_queue"] == {
        "total": 2,
        "items": [
            {
                "id": str(project_id),
                "title": "Editor project",
                "collection": "projects",
                "status": "draft",
                "owner": None,
                "updated_at": "2026-07-01T12:03:00Z",
            },
            {
                "id": str(draft_faq_id),
                "title": "Editor draft FAQ",
                "collection": "faqs",
                "status": "draft",
                "owner": "Test user",
                "updated_at": "2026-07-01T12:01:00Z",
            },
        ],
    }
    assert editor_body["approvals"] == {
        "active": 1,
        "next_expiry": (today + timedelta(days=5)).isoformat(),
        "expiring": [
            {
                "id": str(approval_id),
                "record_id": str(project_id),
                "record_title": "Editor project",
                "record_kind": "Project approval",
                "expires_on": (today + timedelta(days=5)).isoformat(),
                "days_left": 5,
            }
        ],
        "expiring_window_days": 14,
    }
    assert editor_body["media"] == {"total": 2, "private": 1}

    for statement in statements:
        assert "from enquiries" not in statement
        assert "from invites" not in statement
        assert "from audit_log" not in statement
        assert "count(users.id)" not in statement

    _, admin_headers = await staff_headers(
        db_session,
        private_key,
        role="Admin",
        mfa_enrolled_at=datetime.now(UTC),
    )
    admin_response = await api.client.get(BASE, headers=admin_headers)
    assert admin_response.status_code == 200
    admin_body = admin_response.json()
    assert admin_body["enquiries"] is not None
    assert admin_body["staff"] is not None
    assert admin_body["activity"] is not None
    assert admin_body["recent_activity"] is not None
    assert "expiry_window_days" not in admin_body
    assert "audit" not in admin_body
    assert "totals" not in admin_body["content"]
    assert "collections" not in admin_body["content"]
    assert set(admin_body["content"]) == {
        "pipeline",
        "by_collection",
        "review_queue",
    }
    assert set(admin_body["approvals"]) == {
        "active",
        "next_expiry",
        "expiring",
        "expiring_window_days",
    }
    assert set(admin_body["media"]) == {"total", "private"}
    assert set(admin_body["enquiries"]) == {
        "total",
        "new",
        "in_progress",
        "closed",
        "oldest_unanswered_days",
    }
    assert set(admin_body["staff"]) == {
        "active",
        "mfa_enrolled",
        "pending_invites",
    }
    assert set(admin_body["activity"]) == {
        "publishes",
        "edits",
        "contributors",
        "last_change_at",
    }

async def test_dashboard_pipeline_buckets_and_exclusions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)

    draft_id, _, _ = await _faq(db_session, draft_question="Draft FAQ")
    in_review_id, _, _ = await _faq(
        db_session,
        draft_question="In review FAQ",
        draft_state="in_review",
    )
    published_id, _, _ = await _faq(
        db_session,
        draft_question="Published FAQ",
        same_version=True,
    )
    changes_id, _, _ = await _faq(
        db_session,
        published_question="Published older version",
        draft_question="Newer draft version",
        draft_state="in_review",
    )
    await _faq(
        db_session,
        draft_question="Soft deleted draft",
        deleted=True,
    )

    product_id = uuid7()
    product_version_id = uuid7()
    await db_session.execute(
        text("INSERT INTO products (id, slug) VALUES (:id, :slug)"),
        {"id": product_id, "slug": f"product-{product_id.hex}"},
    )
    await db_session.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, name, summary) "
            "VALUES (:id, :product, 1, 'Product', 'Summary')"
        ),
        {"id": product_version_id, "product": product_id},
    )
    await db_session.execute(
        text("UPDATE products SET draft_version_id = :version WHERE id = :id"),
        {"version": product_version_id, "id": product_id},
    )
    await db_session.flush()

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["pipeline"] == {
        "draft": 1,
        "in_review": 1,
        "unpublished_changes": 1,
        "published": 1,
        "total": 4,
    }
    assert content["review_queue"]["total"] == 3
    assert {item["id"] for item in content["review_queue"]["items"]} == {
        str(draft_id),
        str(in_review_id),
        str(changes_id),
    }
    assert str(published_id) not in response.text
    assert str(product_id) not in response.text

async def test_dashboard_by_collection_exact_rows(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)

    category_clean, _, _ = await _category(
        db_session, draft_name="Web", same_version=True
    )
    category_draft, _, _ = await _category(
        db_session, draft_name="Draft category"
    )
    await _service(
        db_session,
        category_id=category_clean,
        draft_title="Draft service",
        draft_state="draft",
    )
    await _service(
        db_session,
        category_id=category_clean,
        draft_title="Published service",
        same_version=True,
    )
    await _project(
        db_session,
        draft_title="Draft project",
    )
    await _faq(
        db_session,
        published_question="Old FAQ",
        draft_question="Newer FAQ draft",
    )
    await _page_section(
        db_session,
        section_key="hero",
        position=1,
    )
    await _legal_page(
        db_session,
        author_id=admin_id,
        page_key="terms",
        draft_title="Terms",
    )
    assert category_draft

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["by_collection"] == [
        {"collection": "page-sections", "total": 1, "to_review": 1},
        {"collection": "services", "total": 2, "to_review": 1},
        {"collection": "service-categories", "total": 2, "to_review": 1},
        {"collection": "projects", "total": 1, "to_review": 1},
        {"collection": "proof-items", "total": 0, "to_review": 0},
        {"collection": "faqs", "total": 1, "to_review": 1},
        {"collection": "legal-pages", "total": 1, "to_review": 1},
    ]
    for row in content["by_collection"]:
        assert set(row) == {"collection", "total", "to_review"}
    pipeline = content["pipeline"]
    assert pipeline["total"] == 8
    assert pipeline["published"] == 2
    assert pipeline["draft"] == 5
    assert pipeline["in_review"] == 0
    assert pipeline["unpublished_changes"] == 1
    non_published = (
        pipeline["draft"]
        + pipeline["in_review"]
        + pipeline["unpublished_changes"]
    )
    assert sum(row["to_review"] for row in content["by_collection"]) == non_published
    assert content["review_queue"]["total"] == non_published

async def test_dashboard_review_queue_titles_owner_status_and_scope(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)

    owner_id = await create_profile(
        db_session,
        role="Editor",
        name="Queue Owner",
        email="queue.owner@example.test",
    )
    base = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    created: list[tuple[UUID, datetime]] = []

    def stamp(index: int) -> datetime:
        return base + timedelta(minutes=index)

    category_id, _, _ = await _category(
        db_session,
        draft_name="Category draft name",
        updated_at=stamp(0),
        updated_by=owner_id,
    )
    created.append((category_id, stamp(0)))

    service_draft_id, _, _ = await _service(
        db_session,
        category_id=category_id,
        draft_title="Service draft title",
        draft_state="in_review",
        updated_at=stamp(1),
    )
    created.append((service_draft_id, stamp(1)))

    service_fallback_id, _, _ = await _service(
        db_session,
        category_id=category_id,
        draft_title=None,
        published_title="Service published fallback",
        updated_at=stamp(2),
    )
    created.append((service_fallback_id, stamp(2)))

    project_draft_id, _, _ = await _project(
        db_session,
        draft_title="Project draft title",
        updated_at=stamp(3),
    )
    created.append((project_draft_id, stamp(3)))

    service_changes_id, _, _ = await _service(
        db_session,
        category_id=category_id,
        published_title="Service published title",
        draft_title="Service newer draft title",
        draft_state="in_review",
        updated_at=stamp(4),
        updated_by=owner_id,
    )
    created.append((service_changes_id, stamp(4)))

    for index, kind in enumerate(("figure", "testimonial", "logo"), start=5):
        proof_id, _, _ = await _proof(
            db_session,
            kind=kind,
            updated_at=stamp(index),
        )
        created.append((proof_id, stamp(index)))

    faq_id, _, _ = await _faq(
        db_session,
        draft_question="FAQ draft question?",
        updated_at=stamp(8),
        updated_by=owner_id,
    )
    created.append((faq_id, stamp(8)))

    legal_id, _, _ = await _legal_page(
        db_session,
        author_id=admin_id,
        page_key="terms",
        draft_title="Terms draft title",
        updated_at=stamp(9),
    )
    created.append((legal_id, stamp(9)))

    section_id, _, _ = await _page_section(
        db_session,
        section_key="hero",
        position=1,
        updated_at=stamp(10),
        updated_by=owner_id,
    )
    created.append((section_id, stamp(10)))

    published_clean_id, _, _ = await _faq(
        db_session,
        draft_question="Published clean FAQ",
        same_version=True,
        updated_at=stamp(20),
    )
    deleted_id, _, _ = await _faq(
        db_session,
        draft_question="Deleted draft FAQ",
        deleted=True,
        updated_at=stamp(21),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    assert queue["total"] == len(created) == 11
    items = queue["items"]
    assert len(items) == 11
    expected_order = sorted(
        created,
        key=lambda pair: (pair[1], str(pair[0])),
        reverse=True,
    )
    assert [item["id"] for item in items] == [
        str(item_id) for item_id, _ in expected_order
    ]
    for item in items:
        assert set(item) == {
            "id",
            "title",
            "collection",
            "status",
            "owner",
            "updated_at",
        }

    by_id = {item["id"]: item for item in items}
    assert by_id[str(category_id)] == {
        "id": str(category_id),
        "title": "Category draft name",
        "collection": "service-categories",
        "status": "draft",
        "owner": "Queue Owner",
        "updated_at": "2026-12-10T12:00:00Z",
    }
    assert by_id[str(service_draft_id)] == {
        "id": str(service_draft_id),
        "title": "Service draft title",
        "collection": "services",
        "status": "in_review",
        "owner": None,
        "updated_at": "2026-12-10T12:01:00Z",
    }
    assert by_id[str(service_fallback_id)]["title"] == (
        "Service published fallback"
    )
    assert by_id[str(service_fallback_id)]["collection"] == "services"
    assert by_id[str(service_fallback_id)]["status"] == "draft"
    assert by_id[str(project_draft_id)]["title"] == "Project draft title"
    assert by_id[str(service_changes_id)]["title"] == (
        "Service newer draft title"
    )
    assert by_id[str(service_changes_id)]["collection"] == "services"
    assert by_id[str(service_changes_id)]["status"] == "in_review"
    assert by_id[str(service_changes_id)]["owner"] == "Queue Owner"
    proof_titles = sorted(
        by_id[str(item_id)]["title"]
        for item_id, _ in created[5:8]
    )
    assert proof_titles == ["figure", "logo", "testimonial"]
    assert by_id[str(faq_id)]["title"] == "FAQ draft question?"
    assert by_id[str(faq_id)]["owner"] == "Queue Owner"
    assert by_id[str(legal_id)]["title"] == "Terms draft title"
    assert by_id[str(section_id)]["title"] == "hero"
    assert by_id[str(section_id)]["owner"] == "Queue Owner"
    assert str(published_clean_id) not in response.text
    assert str(deleted_id) not in response.text
    assert "queue.owner@example.test" not in response.text

async def test_dashboard_review_queue_page_section_raw_titles(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)
    labels = {
        "hero": "Hero",
        "proof_figures": "Proof figures",
        "services": "Services",
        "not_sure": "Not sure",
        "featured_work": "Featured work",
        "how_we_work": "How we work",
        "about": "About",
        "testimonials": "Testimonials",
        "faqs": "FAQs",
        "contact": "Contact",
    }
    base = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    created: dict[str, UUID] = {}
    for index, key in enumerate(labels):
        section_id, _, _ = await _page_section(
            db_session,
            section_key=key,
            position=index + 1,
            updated_at=base + timedelta(minutes=index),
        )
        created[key] = section_id

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["pipeline"]["draft"] == 10
    assert content["pipeline"]["total"] == 10
    assert content["by_collection"][0] == {"collection": "page-sections", "total": 10, "to_review": 10}
    assert content["review_queue"]["total"] == 10
    by_id = {
        item["id"]: item for item in content["review_queue"]["items"]
    }
    for key in labels:
        item = by_id[str(created[key])]
        assert item["title"] == key
        assert item["collection"] == "page-sections"

async def test_dashboard_review_queue_cap_order_and_total(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)
    base = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    records: list[tuple[UUID, datetime]] = []
    for index in range(55):
        if index < 53:
            updated_at = base + timedelta(seconds=index)
        else:
            updated_at = base + timedelta(seconds=60)
        if index % 2 == 0:
            item_id, _, _ = await _faq(
                db_session,
                draft_question=f"FAQ {index}",
                updated_at=updated_at,
            )
        else:
            item_id, _, _ = await _project(
                db_session,
                draft_title=f"Project {index}",
                updated_at=updated_at,
            )
        records.append((item_id, updated_at))

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    assert queue["total"] == 55
    assert len(queue["items"]) == 50
    expected = sorted(
        records,
        key=lambda pair: (pair[1], str(pair[0])),
        reverse=True,
    )
    assert [item["id"] for item in queue["items"]] == [
        str(item_id) for item_id, _ in expected[:50]
    ]
    shown = {item["id"] for item in queue["items"]}
    for item_id, _ in expected[50:]:
        assert str(item_id) not in shown

async def test_dashboard_review_queue_seeded_versionless_legal_titles(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    rows = (
        await db_session.execute(
            text(
                "SELECT id, page_key FROM legal_pages "
                "WHERE page_key IN ('privacy', 'cookies', 'terms', 'accessibility') "
                "AND deleted_at IS NULL"
            )
        )
    ).all()
    assert {row.page_key for row in rows} == {
        "privacy",
        "cookies",
        "terms",
        "accessibility",
    }

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    by_id = {item["id"]: item for item in queue["items"]}
    for row in rows:
        item = by_id[str(row.id)]
        assert item["title"] == row.page_key
        assert item["collection"] == "legal-pages"
        assert item["status"] == "draft"

async def test_dashboard_review_queue_versionless_identity_fallbacks(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)
    base = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)

    service_id = uuid7()
    service_slug = f"versionless-service-{service_id.hex}"
    category_id = uuid7()
    category_slug = f"versionless-category-{category_id.hex}"
    project_id = uuid7()
    project_slug = f"versionless-project-{project_id.hex}"
    faq_id = uuid7()
    section_id = uuid7()
    proof_id = uuid7()

    await db_session.execute(
        text(
            "INSERT INTO services (id, slug, updated_at) "
            "VALUES (:id, :slug, :updated_at)"
        ),
        {
            "id": service_id,
            "slug": service_slug,
            "updated_at": base + timedelta(minutes=1),
        },
    )
    await db_session.execute(
        text(
            "INSERT INTO service_categories (id, slug, updated_at) "
            "VALUES (:id, :slug, :updated_at)"
        ),
        {
            "id": category_id,
            "slug": category_slug,
            "updated_at": base + timedelta(minutes=2),
        },
    )
    await db_session.execute(
        text(
            "INSERT INTO projects (id, slug, updated_at) "
            "VALUES (:id, :slug, :updated_at)"
        ),
        {
            "id": project_id,
            "slug": project_slug,
            "updated_at": base + timedelta(minutes=3),
        },
    )
    await db_session.execute(
        text("INSERT INTO faqs (id, updated_at) VALUES (:id, :updated_at)"),
        {"id": faq_id, "updated_at": base + timedelta(minutes=4)},
    )
    await db_session.execute(
        text(
            "INSERT INTO page_sections (id, section_key, position, updated_at) "
            "VALUES (:id, 'hero', 1, :updated_at)"
        ),
        {"id": section_id, "updated_at": base + timedelta(minutes=5)},
    )
    await db_session.execute(
        text(
            "INSERT INTO proof_items (id, kind, updated_at) "
            "VALUES (:id, 'figure', :updated_at)"
        ),
        {"id": proof_id, "updated_at": base + timedelta(minutes=6)},
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    assert queue["total"] == 6
    by_id = {item["id"]: item for item in queue["items"]}
    expected_titles = {
        str(service_id): service_slug,
        str(category_id): category_slug,
        str(project_id): project_slug,
        str(faq_id): "",
        str(section_id): "hero",
        str(proof_id): "figure",
    }
    for item_id, title in expected_titles.items():
        assert by_id[item_id]["title"] == title
