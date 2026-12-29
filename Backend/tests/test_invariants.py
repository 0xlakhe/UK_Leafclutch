from sqlalchemy import text

from app.db.ids import uuid7
from app.features.public_site.published import (
    published_projects_query,
    published_proof_items_query,
)
from migrations.guards import APP_TABLES
from tests.conftest import (
    create_auth_user,
    create_enquiry,
    create_privacy_version,
    create_private_media,
    create_project,
    create_proof_item,
    create_user,
    expect_db_error,
)


async def test_pointer_cannot_reference_another_items_version(db) -> None:
    first_id, second_id, first_version, second_version = (uuid7() for _ in range(4))
    await db.execute(
        text("INSERT INTO faqs (id) VALUES (:first), (:second)"),
        {"first": first_id, "second": second_id},
    )
    await db.execute(
        text(
            "INSERT INTO faq_versions (id, faq_id, version_number, question, answer) "
            "VALUES (:first_version, :first, 1, 'Q', 'A'), "
            "(:second_version, :second, 1, 'Q', 'A')"
        ),
        {
            "first_version": first_version,
            "second_version": second_version,
            "first": first_id,
            "second": second_id,
        },
    )
    async with expect_db_error(db, "fk_faqs_draft_version_identity"):
        await db.execute(
            text("UPDATE faqs SET draft_version_id = :version WHERE id = :id"),
            {"version": second_version, "id": first_id},
        )


async def test_versions_are_immutable(db) -> None:
    faq_id, version_id = uuid7(), uuid7()
    await db.execute(text("INSERT INTO faqs (id) VALUES (:id)"), {"id": faq_id})
    await db.execute(
        text(
            "INSERT INTO faq_versions (id, faq_id, version_number, question, answer) "
            "VALUES (:version, :id, 1, 'Q', 'A')"
        ),
        {"version": version_id, "id": faq_id},
    )
    async with expect_db_error(db, "append-only"):
        await db.execute(
            text("UPDATE faq_versions SET answer = 'Changed' WHERE id = :id"),
            {"id": version_id},
        )


async def test_project_publish_requires_approval_then_succeeds(db) -> None:
    project_id, version_id = await create_project(db)
    async with expect_db_error(db, "requires an active, unexpired approval"):
        await db.execute(
            text("UPDATE projects SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": project_id},
        )
    evidence_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals (id, project_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE)"
        ),
        {"id": uuid7(), "version": version_id, "media": evidence_id},
    )
    await db.execute(
        text("UPDATE projects SET published_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": project_id},
    )
    assert len((await db.execute(published_projects_query())).all()) == 1


async def test_proof_item_publish_requires_approval_then_succeeds(db) -> None:
    item_id, version_id = await create_proof_item(db)
    async with expect_db_error(
        db, "publishing a proof item requires an active, unexpired approval"
    ):
        await db.execute(
            text("UPDATE proof_items SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": item_id},
        )
    assert len((await db.execute(published_proof_items_query())).all()) == 0

    evidence_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals (id, proof_item_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE)"
        ),
        {"id": uuid7(), "version": version_id, "media": evidence_id},
    )
    await db.execute(
        text("UPDATE proof_items SET published_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": item_id},
    )
    rows = (await db.execute(published_proof_items_query())).all()
    assert [row[0] for row in rows] == [item_id]


async def test_proof_item_kind_is_immutable(db) -> None:
    item_id, _ = await create_proof_item(db)
    async with expect_db_error(db, "kind is immutable"):
        await db.execute(
            text("UPDATE proof_items SET kind = 'logo' WHERE id = :id"), {"id": item_id}
        )


async def test_expired_approval_is_hidden_from_public_project_and_proof_reads(db) -> None:
    project_id, project_version_id = await create_project(db)
    proof_id, proof_version_id = await create_proof_item(db)
    evidence_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals (id, project_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE - 2)"
        ),
        {"id": uuid7(), "version": project_version_id, "media": evidence_id},
    )
    second_evidence_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals (id, proof_item_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE - 2)"
        ),
        {"id": uuid7(), "version": proof_version_id, "media": second_evidence_id},
    )
    await db.execute(
        text("UPDATE projects SET published_version_id = :version WHERE id = :id"),
        {"version": project_version_id, "id": project_id},
    )
    await db.execute(
        text("UPDATE proof_items SET published_version_id = :version WHERE id = :id"),
        {"version": proof_version_id, "id": proof_id},
    )
    assert len((await db.execute(published_projects_query())).all()) == 1
    assert len((await db.execute(published_proof_items_query())).all()) == 1
    await db.execute(
        text("UPDATE approvals SET expires_on = CURRENT_DATE - 1")
    )
    assert len((await db.execute(published_projects_query())).all()) == 0
    assert len((await db.execute(published_proof_items_query())).all()) == 0


async def test_legal_approver_must_differ_and_publish_requires_approval(db) -> None:
    author_id = await create_user(db)
    page_id = await db.scalar(text("SELECT id FROM legal_pages WHERE page_key = 'terms'"))
    async with expect_db_error(db, "approver_differs"):
        await db.execute(
            text(
                "INSERT INTO legal_page_versions "
                "(id, legal_page_id, version_number, title, body, effective_on, author_id, "
                "approver_id, approved_at) VALUES (:version, :page, 1, 'Terms', 'Body', "
                "CURRENT_DATE, :author, :author, now())"
            ),
            {"version": uuid7(), "page": page_id, "author": author_id},
        )
    version_id = await create_privacy_version(db, author_id)
    privacy_id = await db.scalar(text("SELECT id FROM legal_pages WHERE page_key = 'privacy'"))
    async with expect_db_error(db, "requires approval"):
        await db.execute(
            text("UPDATE legal_pages SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": privacy_id},
        )

    # Approving a draft creates a new immutable version rather than updating the draft.
    approver_id = await create_user(db)
    approved_version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO legal_page_versions "
            "(id, legal_page_id, version_number, title, body, effective_on, author_id, "
            "approver_id, approved_at) SELECT :new_version, legal_page_id, 2, title, body, "
            "effective_on, author_id, :approver, now() FROM legal_page_versions WHERE id = :old_version"
        ),
        {
            "new_version": approved_version_id,
            "old_version": version_id,
            "approver": approver_id,
        },
    )
    await db.execute(
        text(
            "UPDATE legal_pages SET draft_version_id = :version, "
            "published_version_id = :version WHERE id = :id"
        ),
        {"version": approved_version_id, "id": privacy_id},
    )
    assert await db.scalar(
        text("SELECT published_version_id FROM legal_pages WHERE id = :id"), {"id": privacy_id}
    ) == approved_version_id


async def test_last_admin_cannot_be_disabled_demoted_or_deleted(db) -> None:
    admin_id = await create_user(db)
    async with expect_db_error(db, "last active Admin"):
        await db.execute(
            text("UPDATE users SET disabled_at = now() WHERE id = :id"), {"id": admin_id}
        )
    async with expect_db_error(db, "last active Admin"):
        await db.execute(
            text("UPDATE users SET role = 'Editor' WHERE id = :id"), {"id": admin_id}
        )
    async with expect_db_error(db, "never deleted"):
        await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": admin_id})


async def test_another_active_admin_allows_disabling(db) -> None:
    first_id = await create_user(db)
    await create_user(db)
    await db.execute(text("UPDATE users SET disabled_at = now() WHERE id = :id"), {"id": first_id})
    assert await db.scalar(text("SELECT disabled_at IS NOT NULL FROM users WHERE id = :id"), {"id": first_id})


async def test_application_table_count_is_27(db) -> None:
    tables = set(await db.scalars(
        text(
            "SELECT relname FROM pg_class "
            "WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' "
            "AND relname <> 'alembic_version'"
        )
    ))
    assert tables == set(APP_TABLES)
    assert len(tables) == 27


async def test_followup_indexes_and_existing_public_partial_indexes(db) -> None:
    ordered_tables = (
        "faqs",
        "products",
        "projects",
        "proof_items",
        "service_categories",
        "services",
    )
    expected = {
        "ix_media_live_created_at": (
            "media",
            "CREATE INDEX ix_media_live_created_at ON public.media "
            "USING btree (created_at DESC, id DESC) "
            "WHERE (deleted_at IS NULL)",
        ),
        "ix_enquiries_created_at": (
            "enquiries",
            "CREATE INDEX ix_enquiries_created_at ON public.enquiries "
            "USING btree (created_at DESC, id DESC)",
        ),
    }
    for table in ordered_tables:
        expected[f"ix_{table}_live_order"] = (
            table,
            f"CREATE INDEX ix_{table}_live_order ON public.{table} "
            "USING btree (published_sort_order, id) "
            "WHERE (deleted_at IS NULL)",
        )
        expected[f"ix_{table}_published_order"] = (
            table,
            f"CREATE INDEX ix_{table}_published_order ON public.{table} "
            "USING btree (published_sort_order) "
            "WHERE ((published_version_id IS NOT NULL) "
            "AND (deleted_at IS NULL))",
        )

    rows = (
        await db.execute(
            text(
                "SELECT indexname, tablename, indexdef FROM pg_indexes "
                "WHERE schemaname = 'public' "
                "AND indexname = ANY(CAST(:names AS text[]))"
            ),
            {"names": list(expected)},
        )
    ).all()
    actual = {name: (table, definition) for name, table, definition in rows}
    assert actual == expected


async def test_product_version_author_is_nullable_user_fk(db) -> None:
    column = (
        await db.execute(
            text(
                "SELECT is_nullable, udt_name FROM information_schema.columns "
                "WHERE table_schema = 'public' "
                "AND table_name = 'product_versions' "
                "AND column_name = 'author_id'"
            )
        )
    ).one_or_none()
    assert column is not None
    assert column.is_nullable == "YES"
    assert column.udt_name == "uuid"

    fk = (
        await db.execute(
            text(
                "SELECT con.conname, pg_get_constraintdef(con.oid) AS definition "
                "FROM pg_constraint con "
                "JOIN pg_attribute att ON att.attrelid = con.conrelid "
                "AND att.attnum = ANY(con.conkey) "
                "WHERE con.conrelid = 'public.product_versions'::regclass "
                "AND con.contype = 'f' AND att.attname = 'author_id'"
            )
        )
    ).one_or_none()
    assert fk is not None
    assert fk.conname == "product_versions_author_id_fkey"
    assert fk.definition == (
        "FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE RESTRICT"
    )

    product_id = uuid7()
    await db.execute(
        text("INSERT INTO products (id, slug) VALUES (:id, :slug)"),
        {"id": product_id, "slug": f"author-fk-{product_id.hex}"},
    )
    legacy_version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, name, summary, author_id) "
            "VALUES (:id, :product, 1, 'Legacy', 'Summary', NULL)"
        ),
        {"id": legacy_version_id, "product": product_id},
    )
    author_id = await create_user(db)
    authored_version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, name, summary, author_id) "
            "VALUES (:id, :product, 2, 'Authored', 'Summary', :author)"
        ),
        {
            "id": authored_version_id,
            "product": product_id,
            "author": author_id,
        },
    )
    async with expect_db_error(db, "product_versions_author_id_fkey"):
        await db.execute(
            text(
                "INSERT INTO product_versions "
                "(id, product_id, version_number, name, summary, author_id) "
                "VALUES (:id, :product, 3, 'Unknown', 'Summary', :author)"
            ),
            {
                "id": uuid7(),
                "product": product_id,
                "author": uuid7(),
            },
        )
    async with expect_db_error(db, "append-only"):
        await db.execute(
            text(
                "UPDATE product_versions SET author_id = :author "
                "WHERE id = :id"
            ),
            {"author": author_id, "id": authored_version_id},
        )


async def test_custom_auth_tables_are_removed(db) -> None:
    tables = set(await db.scalars(
        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    ))
    assert {
        "sessions", "password_reset_tokens", "recovery_codes", "login_attempts"
    }.isdisjoint(tables)


async def test_users_profile_columns_are_supabase_owned(db) -> None:
    columns = set(await db.scalars(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'users'"
        )
    ))
    assert columns == {
        "id", "name", "email", "role", "disabled_at", "last_sign_in_at",
        "mfa_enrolled_at", "last_seen_at", "created_at", "updated_at",
    }
    assert {"password_hash", "totp_secret", "totp_enabled_at"}.isdisjoint(columns)


async def test_users_profile_requires_auth_user_and_cannot_outlive_it(db) -> None:
    unknown_id = uuid7()
    async with expect_db_error(db, "fk_users_auth_user"):
        await db.execute(
            text(
                "INSERT INTO users (id, name, email, role) "
                "VALUES (:id, 'Test user', 'unknown@example.test', 'Admin')"
            ),
            {"id": unknown_id},
        )

    auth_id = await create_auth_user(db)
    await db.execute(
        text(
            "INSERT INTO users (id, name, email, role) "
            "VALUES (:id, 'Test user', :email, 'Admin')"
        ),
        {"id": auth_id, "email": f"{auth_id.hex}@example.test"},
    )
    async with expect_db_error(db, "fk_users_auth_user"):
        await db.execute(text("DELETE FROM auth.users WHERE id = :id"), {"id": auth_id})

    orphan_id = await create_auth_user(db)
    await db.execute(text("DELETE FROM auth.users WHERE id = :id"), {"id": orphan_id})
    assert await db.scalar(
        text("SELECT count(*) FROM auth.users WHERE id = :id"), {"id": orphan_id}
    ) == 0


async def test_invite_has_name_and_seven_day_cap(db) -> None:
    invite_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO invites (id, name, email, role, token_hash, expires_at) "
            "VALUES (:id, 'Invited Name', 'invitee@example.test', 'Editor', :hash, "
            "now() + INTERVAL '7 days')"
        ),
        {"id": invite_id, "hash": f"{invite_id.hex}{'0' * 32}"},
    )
    assert await db.scalar(
        text("SELECT name FROM invites WHERE id = :id"), {"id": invite_id}
    ) == "Invited Name"

    async with expect_db_error(db, "ck_invites_seven_day_expiry"):
        await db.execute(
            text(
                "INSERT INTO invites (id, name, email, role, token_hash, expires_at) "
                "VALUES (:id, 'Invited Name', 'late@example.test', 'Editor', :hash, "
                "now() + INTERVAL '8 days')"
            ),
            {"id": uuid7(), "hash": f"{uuid7().hex}{'0' * 32}"},
        )
    async with expect_db_error(db, "null value"):
        await db.execute(
            text(
                "INSERT INTO invites (id, email, role, token_hash, expires_at) "
                "VALUES (:id, 'noname@example.test', 'Editor', :hash, "
                "now() + INTERVAL '7 days')"
            ),
            {"id": uuid7(), "hash": f"{uuid7().hex}{'0' * 32}"},
        )


async def create_published_category(db):
    category_id, category_version_id = uuid7(), uuid7()
    await db.execute(
        text("INSERT INTO service_categories (id, slug) VALUES (:id, :slug)"),
        {"id": category_id, "slug": f"category-{category_id.hex}"},
    )
    await db.execute(
        text(
            "INSERT INTO service_category_versions "
            "(id, service_category_id, version_number, name) VALUES (:id, :category, 1, 'Category')"
        ),
        {"id": category_version_id, "category": category_id},
    )
    await db.execute(
        text("UPDATE service_categories SET published_version_id = :version WHERE id = :id"),
        {"version": category_version_id, "id": category_id},
    )
    return category_id


async def create_published_category_and_service(db):
    category_id = await create_published_category(db)
    service_id, service_version_id = uuid7(), uuid7()
    await db.execute(
        text("INSERT INTO services (id, slug) VALUES (:id, :slug)"),
        {"id": service_id, "slug": f"service-{service_id.hex}"},
    )
    await db.execute(
        text(
            "INSERT INTO service_versions "
            "(id, service_id, service_category_id, version_number, title, short_description) "
            "VALUES (:id, :service, :category, 1, 'Service', 'Description')"
        ),
        {"id": service_version_id, "service": service_id, "category": category_id},
    )
    await db.execute(
        text("UPDATE services SET published_version_id = :version WHERE id = :id"),
        {"version": service_version_id, "id": service_id},
    )
    return category_id, service_id


async def test_category_unpublish_and_deletion_dependencies(db) -> None:
    category_id, service_id = await create_published_category_and_service(db)
    async with expect_db_error(db, "cannot be unpublished"):
        await db.execute(
            text("UPDATE service_categories SET published_version_id = NULL WHERE id = :id"),
            {"id": category_id},
        )
    await db.execute(text("UPDATE services SET published_version_id = NULL WHERE id = :id"), {"id": service_id})
    async with expect_db_error(db, "cannot be deleted"):
        await db.execute(
            text("UPDATE service_categories SET deleted_at = now() WHERE id = :id"),
            {"id": category_id},
        )
    async with expect_db_error(db, "cannot be deleted"):
        await db.execute(text("DELETE FROM service_categories WHERE id = :id"), {"id": category_id})


async def test_published_project_blocks_category_unpublish(db) -> None:
    category_id = await create_published_category(db)
    project_id, version_id = await create_project(db, service_category_id=category_id)
    evidence_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals (id, project_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE)"
        ),
        {"id": uuid7(), "version": version_id, "media": evidence_id},
    )
    await db.execute(
        text("UPDATE projects SET published_version_id = :version WHERE id = :id"),
        {"version": version_id, "id": project_id},
    )

    async with expect_db_error(db, "a category used by published content cannot be unpublished"):
        await db.execute(
            text("UPDATE service_categories SET published_version_id = NULL WHERE id = :id"),
            {"id": category_id},
        )
    assert await db.scalar(
        text("SELECT published_version_id FROM service_categories WHERE id = :id"),
        {"id": category_id},
    ) is not None

    await db.execute(
        text("UPDATE projects SET published_version_id = NULL WHERE id = :id"),
        {"id": project_id},
    )
    await db.execute(
        text("UPDATE service_categories SET published_version_id = NULL WHERE id = :id"),
        {"id": category_id},
    )
    assert await db.scalar(
        text("SELECT published_version_id FROM service_categories WHERE id = :id"),
        {"id": category_id},
    ) is None


async def test_enquiry_delete_cascades_notes_and_outbox(db) -> None:
    enquiry_id = await create_enquiry(db)
    note_id = uuid7()
    outbox_id = uuid7()
    await db.execute(
        text("INSERT INTO enquiry_notes (id, enquiry_id, body) VALUES (:id, :enquiry, 'Note')"),
        {"id": note_id, "enquiry": enquiry_id},
    )
    await db.execute(
        text(
            "INSERT INTO email_outbox (id, kind, recipient, subject, text_body, enquiry_id) "
            "VALUES (:id, 'enquiry_internal', 'admin@example.test', 'Subject', 'Body', :enquiry)"
        ),
        {"id": outbox_id, "enquiry": enquiry_id},
    )
    await db.execute(text("DELETE FROM enquiries WHERE id = :id"), {"id": enquiry_id})
    assert await db.scalar(text("SELECT count(*) FROM enquiry_notes WHERE id = :id"), {"id": note_id}) == 0
    assert await db.scalar(text("SELECT count(*) FROM email_outbox WHERE id = :id"), {"id": outbox_id}) == 0


async def test_audit_is_append_only(db) -> None:
    audit_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO audit_log (id, action, entity_type, summary) "
            "VALUES (:id, 'test', 'faq', 'Summary')"
        ),
        {"id": audit_id},
    )
    async with expect_db_error(db, "append-only"):
        await db.execute(text("UPDATE audit_log SET summary = 'Changed' WHERE id = :id"), {"id": audit_id})
    async with expect_db_error(db, "append-only"):
        await db.execute(text("DELETE FROM audit_log WHERE id = :id"), {"id": audit_id})


async def test_audit_retention_only_deletes_rows_older_than_twelve_months(db) -> None:
    old_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO audit_log (id, action, entity_type, summary, created_at) "
            "VALUES (:id, 'test', 'faq', 'Old', now() - INTERVAL '13 months')"
        ),
        {"id": old_id},
    )
    await db.execute(text("SET LOCAL leafclutch.audit_retention = 'on'"))
    await db.execute(text("DELETE FROM audit_log WHERE id = :id"), {"id": old_id})
    assert await db.scalar(text("SELECT count(*) FROM audit_log WHERE id = :id"), {"id": old_id}) == 0


async def test_structural_seed_keys_and_order(db) -> None:
    rows = (await db.execute(text("SELECT section_key, position FROM page_sections ORDER BY position"))).all()
    assert rows == [
        ("hero", 1), ("proof_figures", 2), ("services", 3), ("not_sure", 4),
        ("featured_work", 5), ("how_we_work", 6), ("about", 7),
        ("testimonials", 8), ("faqs", 9), ("contact", 10),
    ]
    assert set(await db.scalars(text("SELECT page_key FROM legal_pages"))) == {
        "privacy", "cookies", "terms", "accessibility"
    }
    assert await db.scalar(text("SELECT settings_key FROM site_settings")) == "site"
    assert await db.scalar(text("SELECT count(*) FROM services")) == 0
    assert await db.scalar(text("SELECT count(*) FROM products")) == 0


async def test_rls_enabled_on_every_app_table_and_anon_denied(db) -> None:
    rows = (await db.execute(
        text(
            "SELECT relname, relrowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace "
            "AND relname = ANY(CAST(:tables AS text[])) ORDER BY relname"
        ).bindparams(tables=list(APP_TABLES))
    )).all()
    assert len(rows) == 27
    assert all(row.relrowsecurity for row in rows)
    await create_user(db)
    await db.execute(text("GRANT SELECT ON users TO anon"))
    await db.execute(text("SET ROLE anon"))
    try:
        assert await db.scalar(text("SELECT count(*) FROM users")) == 0
    finally:
        await db.execute(text("RESET ROLE"))


async def test_product_uk_gate_media_alt_and_settings_singleton(db) -> None:
    product_id, version_id = uuid7(), uuid7()
    await db.execute(
        text("INSERT INTO products (id, slug) VALUES (:id, :slug)"),
        {"id": product_id, "slug": f"product-{product_id.hex}"},
    )
    await db.execute(
        text(
            "INSERT INTO product_versions (id, product_id, version_number, name, summary) "
            "VALUES (:id, :product, 1, 'Product', 'Summary')"
        ),
        {"id": version_id, "product": product_id},
    )
    async with expect_db_error(db, "requires UK approval"):
        await db.execute(
            text("UPDATE products SET published_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": product_id},
        )
    approver_id = await create_user(db)
    approved_version_id = uuid7()
    await db.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, name, summary, approved_for_uk, "
            "approved_by_user_id, approved_at) SELECT :new_version, product_id, 2, name, summary, "
            "true, :approver, now() FROM product_versions WHERE id = :old_version"
        ),
        {
            "new_version": approved_version_id,
            "old_version": version_id,
            "approver": approver_id,
        },
    )
    await db.execute(
        text(
            "UPDATE products SET draft_version_id = :version, "
            "published_version_id = :version WHERE id = :id"
        ),
        {"version": approved_version_id, "id": product_id},
    )
    assert await db.scalar(
        text("SELECT published_version_id FROM products WHERE id = :id"), {"id": product_id}
    ) == approved_version_id

    async with expect_db_error(db, "public_image_alt"): 
        await db.execute(
            text(
                "INSERT INTO media (id, bucket, object_key, original_filename, mime_type, "
                "byte_size, checksum, visibility) VALUES (:id, 'public', :key, 'image.png', "
                "'image/png', 1, 'abc', 'public')"
            ),
            {"id": uuid7(), "key": f"{uuid7().hex}.png"},
        )
    async with expect_db_error(db, "public_image_alt"):
        await db.execute(
            text(
                "INSERT INTO media (id, bucket, object_key, original_filename, mime_type, "
                "byte_size, checksum, visibility) VALUES (:id, 'public', :key, 'image.png', "
                "'IMAGE/PNG', 1, 'abc', 'public')"
            ),
            {"id": uuid7(), "key": f"{uuid7().hex}.png"},
        )
    async with expect_db_error(db):
        await db.execute(text("INSERT INTO site_settings (id) VALUES (:id)"), {"id": uuid7()})


async def test_one_active_approval_and_private_evidence(db) -> None:
    project_id, version_id = await create_project(db)
    evidence_id = await create_private_media(db)
    await db.execute(
        text(
            "INSERT INTO approvals (id, project_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE)"
        ),
        {"id": uuid7(), "version": version_id, "media": evidence_id},
    )
    async with expect_db_error(db, "uq_approvals_active_project_version"):
        await db.execute(
            text(
                "INSERT INTO approvals (id, project_version_id, evidence_media_id, approved_by, approved_on) "
                "VALUES (:id, :version, :media, 'Client approver', CURRENT_DATE)"
            ),
            {"id": uuid7(), "version": version_id, "media": evidence_id},
        )
    async with expect_db_error(db, "must remain private"):
        await db.execute(text("UPDATE media SET visibility = 'public' WHERE id = :id"), {"id": evidence_id})
