from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.admin_project_helpers import (
    APPROVALS,
    CATEGORIES,
    PREVIEW,
    PROJECTS,
    PROOF_ITEMS,
    approval_audit,
    create_category,
    create_project,
    create_proof_item,
    landing,
    london_date,
    private_evidence,
    project_data,
    publish,
    read_detail,
    record_approval,
    save_draft,
    staff_headers,
    upload_media,
)


async def test_editor_creates_a_project_with_ordered_media_and_immutable_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    category = await create_category(api, headers, slug="web")
    cover_id = await upload_media(api, headers, alt_text="Project cover")
    screenshot_id = await upload_media(api, headers, alt_text="Screenshot")

    project = await create_project(
        api,
        headers,
        category_id=category["id"],
        media=[
            {"media_id": screenshot_id, "role": "screenshot", "sort_order": 1},
            {"media_id": cover_id, "role": "cover", "sort_order": 0},
        ],
    )

    assert project["collection"] == "projects"
    assert project["slug"] == "alpha-project"
    assert project["draft"]["data"]["collection"] == "projects"
    assert project["draft"]["data"]["media"] == [
        {"media_id": cover_id, "role": "cover", "sort_order": 0},
        {"media_id": screenshot_id, "role": "screenshot", "sort_order": 1},
    ]
    first_version_id = project["draft"]["id"]

    listed = await api.client.get(
        PROJECTS, params={"category_id": category["id"]}, headers=headers
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [project["id"]]

    found = await api.client.get(PROJECTS, params={"q": "alpha"}, headers=headers)
    assert [item["id"] for item in found.json()["items"]] == [project["id"]]

    edited = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(
            title="Edited project",
            category_id=category["id"],
            media=[
                {"media_id": cover_id, "role": "cover", "sort_order": 0},
            ],
        ),
        expected_version_id=first_version_id,
    )
    assert edited.status_code == 200, edited.text
    second_version_id = edited.json()["id"]
    assert second_version_id != first_version_id

    original = await api.client.get(
        f"{PROJECTS}/{project['id']}/versions/{first_version_id}",
        headers=headers,
    )
    assert original.status_code == 200
    assert original.json()["data"]["title"] == "Alpha project"
    assert len(original.json()["data"]["media"]) == 2

    stale = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(title="Stale edit"),
        expected_version_id=first_version_id,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE project_versions SET title = 'Changed' WHERE id = :id"),
                {"id": first_version_id},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE project_media SET sort_order = 9 "
                    "WHERE project_version_id = :id"
                ),
                {"id": first_version_id},
            )

    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["draft"]["id"] == second_version_id
    assert detail["published"] is None

async def test_project_preview_is_staff_only_and_marks_the_draft(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    project = await create_project(
        api, admin_headers, title="PREVIEW-PROJECT-MARKER"
    )

    preview = await api.client.get(
        f"{PREVIEW}/projects/{project['id']}", headers=editor_headers
    )
    assert preview.status_code == 200, preview.text
    assert preview.headers["cache-control"] == "no-store"
    assert preview.headers["x-robots-tag"] == "noindex"
    assert preview.json()["draft"]["data"]["title"] == "PREVIEW-PROJECT-MARKER"

    anonymous = await api.client.get(f"{PREVIEW}/projects/{project['id']}")
    assert anonymous.status_code == 401

    public = await landing(api)
    assert "PREVIEW-PROJECT-MARKER" not in str(public)

async def test_project_media_must_be_live_public_media(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    private_id = await upload_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
    )
    public_id = await upload_media(api, headers)
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": public_id},
    )

    private_media = await api.client.post(
        PROJECTS,
        json={
            "slug": "private-media",
            "data": project_data(
                media=[
                    {"media_id": private_id, "role": "cover", "sort_order": 0}
                ]
            ),
        },
        headers=headers,
    )
    assert private_media.status_code == 422
    assert "data.media" in private_media.json()["error"]["fields"]

    deleted_media = await api.client.post(
        PROJECTS,
        json={
            "slug": "deleted-media",
            "data": project_data(
                media=[
                    {"media_id": public_id, "role": "cover", "sort_order": 0}
                ]
            ),
        },
        headers=headers,
    )
    assert deleted_media.status_code == 422
    assert "data.media" in deleted_media.json()["error"]["fields"]

async def test_project_publish_requires_the_exact_version_approval(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    category = await create_category(api, headers, slug="approved-project")
    await publish(api, headers, CATEGORIES, category["id"])
    cover_id = await upload_media(api, headers, alt_text="Approved cover")
    evidence_id = await private_evidence(api, headers)

    project = await create_project(
        api,
        headers,
        category_id=category["id"],
        media=[{"media_id": cover_id, "role": "cover", "sort_order": 0}],
    )
    version_one = project["draft"]["id"]

    blocked = await publish(api, headers, PROJECTS, project["id"])
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    recorded = await record_approval(
        api,
        headers,
        project_version_id=version_one,
        evidence_id=evidence_id,
    )
    assert recorded.status_code == 201, recorded.text
    approval = recorded.json()
    assert approval["project_version_id"] == version_one
    assert approval["proof_item_version_id"] is None
    assert approval["approved_by"] == "CLIENT-CONTACT-NAME"
    assert approval["active"] is True
    assert approval["evidence_media_id"] == evidence_id
    assert "evidence_url" not in approval

    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["approval"]["id"] == approval["id"]
    assert detail["approval"]["active"] is True

    published = await publish(api, headers, PROJECTS, project["id"])
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == version_one

    body = await landing(api)
    assert [item["title"] for item in body["featured_projects"]] == [
        "Alpha project"
    ]
    assert body["featured_projects"][0]["media"][0]["media"]["id"] == cover_id

    edited = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(title="Second version", category_id=category["id"]),
        expected_version_id=version_one,
    )
    assert edited.status_code == 200, edited.text
    version_two = edited.json()["id"]

    stale_approval = await publish(api, headers, PROJECTS, project["id"])
    assert stale_approval.status_code == 409
    assert stale_approval.json()["error"]["code"] == "approval_required"

    replacement = await record_approval(
        api,
        headers,
        project_version_id=version_two,
        evidence_id=evidence_id,
        expires_on=london_date() + timedelta(days=365),
    )
    assert replacement.status_code == 201, replacement.text
    published_two = await publish(api, headers, PROJECTS, project["id"])
    assert published_two.status_code == 200, published_two.text
    assert [item["title"] for item in (await landing(api))["featured_projects"]] == [
        "Second version"
    ]

    active = await api.client.get(
        APPROVALS,
        params={"project_version_id": version_two, "status": "active"},
        headers=headers,
    )
    assert active.status_code == 200
    assert [item["id"] for item in active.json()["items"]] == [
        replacement.json()["id"]
    ]

    first_revoke = await api.client.post(
        f"{APPROVALS}/{replacement.json()['id']}/revoke", headers=headers
    )
    assert first_revoke.status_code == 200, first_revoke.text
    assert first_revoke.json()["active"] is False
    assert first_revoke.json()["revoked_at"] is not None

    assert (await landing(api))["featured_projects"] == []

    again = await api.client.post(
        f"{APPROVALS}/{replacement.json()['id']}/revoke", headers=headers
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_state"

    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["approval"]["active"] is False

    audit = await approval_audit(db_session)
    assert {row["action"] for row in audit} == {
        "approval.record",
        "approval.revoke",
    }
    serialised = " ".join(
        f"{row['summary']} {row['changes']}" for row in audit
    )
    assert "CLIENT-CONTACT-NAME" not in serialised
    assert "permission.pdf" not in serialised
    assert "storage/v1" not in serialised

async def test_project_with_unpublished_category_cannot_be_published(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    category = await create_category(api, headers, slug="unpublished-category")
    project = await create_project(
        api,
        headers,
        slug="blocked-project",
        title="Blocked project",
        category_id=category["id"],
    )
    approval = await record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert approval.status_code == 201

    blocked = await publish(api, headers, PROJECTS, project["id"])

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"
    assert "category" in blocked.json()["error"]["message"].lower()
    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["published_version_id"] is None

    assert (
        await publish(api, headers, CATEGORIES, category["id"])
    ).status_code == 200
    published = await publish(api, headers, PROJECTS, project["id"])
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == project["draft"]["id"]

    uncategorised = await create_project(
        api, headers, slug="uncategorised-project", title="Uncategorised"
    )
    assert (
        await record_approval(
            api,
            headers,
            project_version_id=uncategorised["draft"]["id"],
            evidence_id=evidence_id,
        )
    ).status_code == 201
    assert (
        await publish(api, headers, PROJECTS, uncategorised["id"])
    ).status_code == 200

async def test_category_dependency_counts_project_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    category = await create_category(api, headers, slug="project-category")
    await publish(api, headers, CATEGORIES, category["id"])

    project = await create_project(
        api, headers, category_id=category["id"], title="Dependent project"
    )

    delete_draft_reference = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )
    assert delete_draft_reference.status_code == 409
    assert (
        delete_draft_reference.json()["error"]["code"] == "category_in_use"
    )

    await record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert (
        await publish(api, headers, PROJECTS, project["id"])
    ).status_code == 200

    unpublish = await api.client.post(
        f"{CATEGORIES}/{category['id']}/unpublish", headers=headers
    )
    assert unpublish.status_code == 409
    assert unpublish.json()["error"]["code"] == "category_in_use"
    delete_published_reference = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )
    assert delete_published_reference.status_code == 409

    with pytest.raises(DBAPIError, match="cannot be unpublished"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE service_categories SET published_version_id = NULL "
                    "WHERE id = :id"
                ),
                {"id": category["id"]},
            )

    with pytest.raises(DBAPIError, match="cannot be deleted"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE service_categories SET deleted_at = now() WHERE id = :id"),
                {"id": category["id"]},
            )

    assert (
        await api.client.post(
            f"{PROJECTS}/{project['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    assert (
        await api.client.delete(
            f"{PROJECTS}/{project['id']}", headers=headers
        )
    ).status_code == 204
    retained_version = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )
    assert retained_version.status_code == 409
    assert retained_version.json()["error"]["code"] == "category_in_use"

    free = await create_category(api, headers, slug="free-project-category")
    await publish(api, headers, CATEGORIES, free["id"])
    assert (
        await api.client.post(
            f"{CATEGORIES}/{free['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    assert (
        await api.client.delete(f"{CATEGORIES}/{free['id']}", headers=headers)
    ).status_code == 204

async def test_project_order_and_rollback_restore_versions_and_media(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    first_cover = await upload_media(api, headers, alt_text="First cover")
    second_cover = await upload_media(api, headers, alt_text="Second cover")

    first = await create_project(
        api,
        headers,
        slug="first-project",
        title="FIRST-PROJECT",
        media=[{"media_id": first_cover, "role": "cover", "sort_order": 0}],
    )
    second = await create_project(
        api,
        headers,
        slug="second-project",
        title="SECOND-PROJECT",
        media=[{"media_id": second_cover, "role": "cover", "sort_order": 0}],
    )
    for project in (first, second):
        approval = await record_approval(
            api,
            headers,
            project_version_id=project["draft"]["id"],
            evidence_id=evidence_id,
        )
        assert approval.status_code == 201
        assert (
            await publish(api, headers, PROJECTS, project["id"])
        ).status_code == 200

    order = await api.client.post(
        f"{PROJECTS}/order",
        json={
            "items": [
                {"id": second["id"], "position": 1},
                {"id": first["id"], "position": 2},
            ]
        },
        headers=headers,
    )
    assert order.status_code == 200, order.text
    assert [item["id"] for item in order.json()["items"]] == [
        second["id"],
        first["id"],
    ]
    assert [
        item["title"] for item in (await landing(api))["featured_projects"]
    ] == ["SECOND-PROJECT", "FIRST-PROJECT"]

    edited = await save_draft(
        api,
        PROJECTS,
        first["id"],
        headers,
        project_data(
            title="FIRST-PROJECT-EDITED",
            media=[{"media_id": second_cover, "role": "cover", "sort_order": 0}],
        ),
        expected_version_id=first["draft"]["id"],
    )
    assert edited.status_code == 200, edited.text
    edited_version = edited.json()["id"]
    approval = await record_approval(
        api,
        headers,
        project_version_id=edited_version,
        evidence_id=evidence_id,
    )
    assert approval.status_code == 201
    assert (
        await publish(api, headers, PROJECTS, first["id"])
    ).status_code == 200
    live = await landing(api)
    assert [item["title"] for item in live["featured_projects"]] == [
        "SECOND-PROJECT",
        "FIRST-PROJECT-EDITED",
    ]
    assert live["featured_projects"][1]["media"][0]["media"]["id"] == second_cover

    original_approval = await api.client.get(
        APPROVALS,
        params={
            "project_version_id": first["draft"]["id"],
            "status": "active",
        },
        headers=headers,
    )
    # The first version still carries its own active approval from publishing.
    assert len(original_approval.json()["items"]) == 1
    assert (
        await api.client.post(
            f"{APPROVALS}/{original_approval.json()['items'][0]['id']}/revoke",
            headers=headers,
        )
    ).status_code == 200

    blocked = await api.client.post(
        f"{PROJECTS}/{first['id']}/rollback",
        json={"version_id": first["draft"]["id"]},
        headers=headers,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    fresh = await record_approval(
        api,
        headers,
        project_version_id=first["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert fresh.status_code == 201, fresh.text
    rolled_back = await api.client.post(
        f"{PROJECTS}/{first['id']}/rollback",
        json={"version_id": first["draft"]["id"]},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    assert rolled_back.json()["published_version_id"] == first["draft"]["id"]
    live = await landing(api)
    assert [item["title"] for item in live["featured_projects"]] == [
        "SECOND-PROJECT",
        "FIRST-PROJECT",
    ]
    assert live["featured_projects"][1]["media"][0]["media"]["id"] == first_cover

async def test_project_and_proof_soft_delete_hide_public_content(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    cover_id = await upload_media(api, headers, alt_text="Deleted cover")

    project = await create_project(
        api,
        headers,
        slug="deleted-project",
        title="DELETED-PROJECT",
        media=[{"media_id": cover_id, "role": "cover", "sort_order": 0}],
    )
    await record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert (await publish(api, headers, PROJECTS, project["id"])).status_code == 200
    unpublished = await api.client.post(
        f"{PROJECTS}/{project['id']}/unpublish", headers=headers
    )
    assert unpublished.status_code == 200, unpublished.text
    assert unpublished.json()["draft"]["data"]["media"] == [
        {"media_id": cover_id, "role": "cover", "sort_order": 0}
    ]
    deleted = await api.client.delete(
        f"{PROJECTS}/{project['id']}", headers=headers
    )
    assert deleted.status_code == 204

    proof = await create_proof_item(
        api, headers, kind="figure", label="DELETED-FIGURE"
    )
    await record_approval(
        api,
        headers,
        proof_item_version_id=proof["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert (await publish(api, headers, PROOF_ITEMS, proof["id"])).status_code == 200
    assert (
        await api.client.post(
            f"{PROOF_ITEMS}/{proof['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    assert (
        await api.client.delete(
            f"{PROOF_ITEMS}/{proof['id']}", headers=headers
        )
    ).status_code == 204

    body = await landing(api)
    assert body["featured_projects"] == []
    assert body["proof_figures"] == []
    assert "DELETED-PROJECT" not in str(body)
    assert "DELETED-FIGURE" not in str(body)

    missing = await api.client.get(
        f"{PROJECTS}/{project['id']}", headers=headers
    )
    assert missing.status_code == 404
