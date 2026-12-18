from __future__ import annotations

from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.admin_project_helpers import (
    APPROVALS,
    PREVIEW,
    PROJECTS,
    PROOF_ITEMS,
    PUBLIC_LANDING,
    create_project,
    create_proof_item,
    landing,
    london_date,
    private_evidence,
    project_data,
    proof_data,
    publish,
    record_approval,
    save_draft,
    staff_headers,
    upload_media,
)


async def test_proof_items_are_created_by_kind_with_validated_jsonb(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    logo_media = await upload_media(api, headers, alt_text="Acme logo")

    figure = await create_proof_item(api, headers, kind="figure")
    testimonial = await create_proof_item(
        api, headers, kind="testimonial", quote="A real quote."
    )
    logo = await create_proof_item(
        api, headers, kind="logo", media_id=logo_media
    )

    assert figure["kind"] == "figure"
    assert figure["draft"]["data"]["payload"]["kind"] == "figure"
    assert testimonial["kind"] == "testimonial"
    assert logo["draft"]["data"]["media_id"] == logo_media

    filtered = await api.client.get(
        PROOF_ITEMS, params={"kind": "logo"}, headers=headers
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [logo["id"]]

    mismatched = await api.client.post(
        PROOF_ITEMS,
        json={
            "kind": "figure",
            "data": proof_data(kind="testimonial"),
        },
        headers=headers,
    )
    assert mismatched.status_code == 422
    assert mismatched.json()["error"]["code"] == "validation_error"

    changed_kind = await save_draft(
        api,
        PROOF_ITEMS,
        figure["id"],
        headers,
        proof_data(kind="testimonial"),
        expected_version_id=figure["draft"]["id"],
    )
    assert changed_kind.status_code == 422
    assert "data.payload.kind" in changed_kind.json()["error"]["fields"]

    with pytest.raises(DBAPIError, match="kind is immutable"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE proof_items SET kind = 'logo' WHERE id = :id"),
                {"id": figure["id"]},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE proof_item_versions SET payload = '{}'::jsonb "
                    "WHERE id = :id"
                ),
                {"id": figure["draft"]["id"]},
            )

async def test_proof_item_preview_and_versions_show_the_draft_to_staff(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    item = await create_proof_item(
        api, headers, kind="testimonial", quote="FIRST-DRAFT-QUOTE"
    )

    edited = await save_draft(
        api,
        PROOF_ITEMS,
        item["id"],
        headers,
        proof_data(kind="testimonial", quote="SECOND-DRAFT-QUOTE"),
        expected_version_id=item["draft"]["id"],
    )
    assert edited.status_code == 200, edited.text

    preview = await api.client.get(
        f"{PREVIEW}/proof-items/{item['id']}", headers=headers
    )
    assert preview.status_code == 200
    assert preview.json()["draft"]["data"]["payload"]["quote"] == (
        "SECOND-DRAFT-QUOTE"
    )

    versions = await api.client.get(
        f"{PROOF_ITEMS}/{item['id']}/versions", headers=headers
    )
    assert versions.status_code == 200
    assert len(versions.json()["items"]) == 2

    stale = await save_draft(
        api,
        PROOF_ITEMS,
        item["id"],
        headers,
        proof_data(kind="testimonial", quote="STALE-QUOTE"),
        expected_version_id=item["draft"]["id"],
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    public = await landing(api)
    assert "SECOND-DRAFT-QUOTE" not in str(public)

async def test_expired_or_revoked_approval_hides_published_content(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)

    project = await create_project(api, headers, title="EXPIRING-PROJECT")
    version_id = project["draft"]["id"]
    await record_approval(
        api,
        headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
        approved_on=london_date() - timedelta(days=2),
        expires_on=london_date() + timedelta(days=10),
    )
    assert (await publish(api, headers, PROJECTS, project["id"])).status_code == 200
    assert [item["title"] for item in (await landing(api))["featured_projects"]] == [
        "EXPIRING-PROJECT"
    ]

    await db_session.execute(
        text(
            "UPDATE approvals SET expires_on = CURRENT_DATE - 1 "
            "WHERE project_version_id = :version"
        ),
        {"version": version_id},
    )
    assert (await landing(api))["featured_projects"] == []

    edited = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(title="Expired approval version"),
        expected_version_id=version_id,
    )
    assert edited.status_code == 200
    no_approval = await publish(api, headers, PROJECTS, project["id"])
    assert no_approval.status_code == 409
    assert no_approval.json()["error"]["code"] == "approval_required"

    expired_approval = await record_approval(
        api,
        headers,
        project_version_id=edited.json()["id"],
        evidence_id=evidence_id,
        approved_on=london_date() - timedelta(days=3),
        expires_on=london_date() - timedelta(days=1),
    )
    assert expired_approval.status_code == 201
    expired = await publish(api, headers, PROJECTS, project["id"])
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "approval_expired"
    expired_rows = await api.client.get(
        APPROVALS,
        params={
            "project_version_id": edited.json()["id"],
            "status": "expired",
        },
        headers=headers,
    )
    assert [row["id"] for row in expired_rows.json()["items"]] == [
        expired_approval.json()["id"]
    ]
    assert expired_rows.json()["items"][0]["active"] is False

    proof = await create_proof_item(
        api, headers, kind="figure", label="EXPIRING-FIGURE"
    )
    proof_version = proof["draft"]["id"]
    await record_approval(
        api,
        headers,
        proof_item_version_id=proof_version,
        evidence_id=evidence_id,
        approved_on=london_date() - timedelta(days=2),
        expires_on=london_date() + timedelta(days=10),
    )
    assert (
        await publish(api, headers, PROOF_ITEMS, proof["id"])
    ).status_code == 200
    assert [item["label"] for item in (await landing(api))["proof_figures"]] == [
        "EXPIRING-FIGURE"
    ]
    await db_session.execute(
        text(
            "UPDATE approvals SET expires_on = CURRENT_DATE - 1 "
            "WHERE proof_item_version_id = :version"
        ),
        {"version": proof_version},
    )
    assert (await landing(api))["proof_figures"] == []

    future = await create_project(api, headers, slug="future", title="FUTURE-PROJECT")
    await record_approval(
        api,
        headers,
        project_version_id=future["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=london_date() + timedelta(days=2),
    )
    not_yet = await publish(api, headers, PROJECTS, future["id"])
    assert not_yet.status_code == 409
    assert not_yet.json()["error"]["code"] == "approval_required"

async def test_approval_contract_validation_and_role_guards(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )
    project = await create_project(api, admin_headers)
    version_id = project["draft"]["id"]
    evidence_id = await private_evidence(api, admin_headers)
    public_id = await upload_media(api, admin_headers)
    deleted_private = await private_evidence(api, admin_headers)
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": deleted_private},
    )

    assert (
        await api.client.get(APPROVALS, headers=editor_headers)
    ).status_code == 200
    editor_post = await record_approval(
        api,
        editor_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
    )
    assert editor_post.status_code == 403
    assert editor_post.json()["error"]["code"] == "forbidden"

    missing_mfa = await record_approval(
        api,
        aal1_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
    )
    assert missing_mfa.status_code == 403
    assert missing_mfa.json()["error"]["code"] == "mfa_required"
    assert (
        await api.client.get(APPROVALS, headers=aal1_headers)
    ).json()["error"]["code"] == "mfa_required"
    assert (
        await api.client.get(APPROVALS)
    ).status_code == 401

    neither = await api.client.post(
        APPROVALS,
        json={
            "approved_by": "Client",
            "approved_on": london_date().isoformat(),
            "evidence_media_id": evidence_id,
        },
        headers=admin_headers,
    )
    assert neither.status_code == 422

    both = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        proof_item_version_id=str(UUID(int=1)),
        evidence_id=evidence_id,
    )
    assert both.status_code == 422

    reversed_dates = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
        approved_on=london_date(),
        expires_on=london_date() - timedelta(days=1),
    )
    assert reversed_dates.status_code == 422

    public_evidence = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=public_id,
    )
    assert public_evidence.status_code == 422
    assert "evidence_media_id" in public_evidence.json()["error"]["fields"]

    deleted_evidence = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=deleted_private,
    )
    assert deleted_evidence.status_code == 422
    assert "evidence_media_id" in deleted_evidence.json()["error"]["fields"]

    unknown_version = await record_approval(
        api,
        admin_headers,
        project_version_id=str(UUID(int=2)),
        evidence_id=evidence_id,
    )
    assert unknown_version.status_code == 404
    assert unknown_version.json()["error"]["code"] == "not_found"

    no_expiry = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
    )
    assert no_expiry.status_code == 201
    assert no_expiry.json()["expires_on"] is None
    assert no_expiry.json()["active"] is True

    superseded = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
        expires_on=london_date() + timedelta(days=30),
    )
    assert superseded.status_code == 201, superseded.text
    assert superseded.json()["id"] != no_expiry.json()["id"]
    active_rows = await api.client.get(
        APPROVALS,
        params={"project_version_id": version_id, "status": "active"},
        headers=admin_headers,
    )
    assert [row["id"] for row in active_rows.json()["items"]] == [
        superseded.json()["id"]
    ]
    revoked_rows = await api.client.get(
        APPROVALS,
        params={"project_version_id": version_id, "status": "revoked"},
        headers=admin_headers,
    )
    assert [row["id"] for row in revoked_rows.json()["items"]] == [
        no_expiry.json()["id"]
    ]
    assert revoked_rows.json()["items"][0]["revoked_at"] is not None

    editor_publish = await publish(api, editor_headers, PROJECTS, project["id"])
    assert editor_publish.status_code == 403
    aal1_publish = await publish(api, aal1_headers, PROJECTS, project["id"])
    assert aal1_publish.status_code == 403
    assert aal1_publish.json()["error"]["code"] == "mfa_required"

async def test_proof_approval_keeps_evidence_private_and_gates_publishing(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    logo_id = await upload_media(api, headers, alt_text="Client logo")
    evidence_id = await private_evidence(api, headers)
    item = await create_proof_item(
        api, headers, kind="logo", media_id=logo_id
    )

    blocked = await publish(api, headers, PROOF_ITEMS, item["id"])
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    recorded = await record_approval(
        api,
        headers,
        proof_item_version_id=item["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert recorded.status_code == 201, recorded.text
    published = await publish(api, headers, PROOF_ITEMS, item["id"])
    assert published.status_code == 200, published.text

    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200
    body = response.json()
    [logo] = body["client_logos"]
    assert logo["organisation_name"] == "Acme"
    assert logo["media"]["id"] == logo_id
    assert evidence_id not in response.text
    assert "CLIENT-CONTACT-NAME" not in response.text
    assert "permission.pdf" not in response.text

    revoked = await api.client.post(
        f"{APPROVALS}/{recorded.json()['id']}/revoke", headers=headers
    )
    assert revoked.status_code == 200
    assert (await landing(api))["client_logos"] == []

async def test_public_landing_lists_only_approved_unexpired_projects(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)

    visible = await create_project(api, headers, slug="visible", title="VISIBLE")
    expired = await create_project(api, headers, slug="expired", title="EXPIRED")
    revoked = await create_project(api, headers, slug="revoked", title="REVOKED")
    await create_project(
        api, headers, slug="unapproved", title="UNAPPROVED"
    )

    for project, marker in ((visible, "VISIBLE"), (expired, "EXPIRED")):
        approval = await record_approval(
            api,
            headers,
            project_version_id=project["draft"]["id"],
            evidence_id=evidence_id,
            expires_on=london_date() + timedelta(days=10),
        )
        assert approval.status_code == 201
        assert (
            await publish(api, headers, PROJECTS, project["id"])
        ).status_code == 200

    revoked_approval = await record_approval(
        api,
        headers,
        project_version_id=revoked["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert revoked_approval.status_code == 201
    assert (
        await publish(api, headers, PROJECTS, revoked["id"])
    ).status_code == 200
    assert (
        await api.client.post(
            f"{APPROVALS}/{revoked_approval.json()['id']}/revoke",
            headers=headers,
        )
    ).status_code == 200

    await db_session.execute(
        text(
            "UPDATE approvals SET approved_on = CURRENT_DATE - 2, "
            "expires_on = CURRENT_DATE - 1 "
            "WHERE project_version_id = :version"
        ),
        {"version": expired["draft"]["id"]},
    )

    body = await landing(api)
    assert [item["title"] for item in body["featured_projects"]] == ["VISIBLE"]
    for marker in ("EXPIRED", "REVOKED", "UNAPPROVED"):
        assert marker not in str(body)

async def test_proof_item_order_and_rollback_restore_the_published_pointer(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    logo_media = await upload_media(api, headers, alt_text="Client logo")

    figure_one = await create_proof_item(
        api, headers, kind="figure", label="FIRST-FIGURE"
    )
    figure_two = await create_proof_item(
        api, headers, kind="figure", label="SECOND-FIGURE"
    )
    for item in (figure_one, figure_two):
        assert (
            await record_approval(
                api,
                headers,
                proof_item_version_id=item["draft"]["id"],
                evidence_id=evidence_id,
            )
        ).status_code == 201
        assert (
            await publish(api, headers, PROOF_ITEMS, item["id"])
        ).status_code == 200

    order = await api.client.post(
        f"{PROOF_ITEMS}/order",
        json={
            "items": [
                {"id": figure_two["id"], "position": 1},
                {"id": figure_one["id"], "position": 2},
            ]
        },
        headers=headers,
    )
    assert order.status_code == 200, order.text
    assert [item["label"] for item in (await landing(api))["proof_figures"]] == [
        "SECOND-FIGURE",
        "FIRST-FIGURE",
    ]

    logo = await create_proof_item(
        api, headers, kind="logo", media_id=logo_media
    )
    first_version = logo["draft"]["id"]
    first_approval = await record_approval(
        api,
        headers,
        proof_item_version_id=first_version,
        evidence_id=evidence_id,
    )
    assert first_approval.status_code == 201
    assert (
        await publish(api, headers, PROOF_ITEMS, logo["id"])
    ).status_code == 200

    edited = await save_draft(
        api,
        PROOF_ITEMS,
        logo["id"],
        headers,
        proof_data(
            kind="logo",
            media_id=logo_media,
            organisation_name="BETA-ORGANISATION",
        ),
        expected_version_id=first_version,
    )
    assert edited.status_code == 200, edited.text
    second_version = edited.json()["id"]
    assert (
        await record_approval(
            api,
            headers,
            proof_item_version_id=second_version,
            evidence_id=evidence_id,
        )
    ).status_code == 201
    assert (
        await publish(api, headers, PROOF_ITEMS, logo["id"])
    ).status_code == 200
    [published_logo] = (await landing(api))["client_logos"]
    assert published_logo["organisation_name"] == "BETA-ORGANISATION"

    rolled_back = await api.client.post(
        f"{PROOF_ITEMS}/{logo['id']}/rollback",
        json={"version_id": first_version},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    [published_logo] = (await landing(api))["client_logos"]
    assert published_logo["organisation_name"] == "Acme"
