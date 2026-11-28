"""P7.1c2: session revocation through a SECURITY DEFINER function.

The runtime role has no ``auth`` schema access. Disabling a staff user calls
``public.revoke_user_sessions(uuid)``, which owns the ``auth.sessions`` delete.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import text

from tests.conftest import create_auth_user, expect_db_error


async def test_revoke_user_sessions_deletes_only_the_target_and_returns_the_count(
    db,
) -> None:
    target_id = await create_auth_user(db)
    other_id = await create_auth_user(db)
    for user_id in (target_id, target_id, other_id):
        await db.execute(
            text("INSERT INTO auth.sessions (user_id) VALUES (:id)"),
            {"id": user_id},
        )

    revoked = await db.scalar(
        text("SELECT public.revoke_user_sessions(:id)"), {"id": target_id}
    )

    assert revoked == 2
    assert (
        await db.scalar(
            text("SELECT count(*) FROM auth.sessions WHERE user_id = :id"),
            {"id": target_id},
        )
        == 0
    )
    assert (
        await db.scalar(
            text("SELECT count(*) FROM auth.sessions WHERE user_id = :id"),
            {"id": other_id},
        )
        == 1
    )


async def test_function_is_security_definer_with_pinned_search_path(db) -> None:
    row = (
        await db.execute(
            text(
                "SELECT p.prosecdef, p.proconfig, p.proowner::regrole::text AS owner, "
                "pg_get_function_result(p.oid) AS result, "
                "pg_get_function_arguments(p.oid) AS arguments "
                "FROM pg_proc p "
                "WHERE p.oid = 'public.revoke_user_sessions(uuid)'::regprocedure"
            )
        )
    ).one()

    assert row.prosecdef is True
    assert row.proconfig == ["search_path=public, pg_temp"]
    assert row.result == "integer"
    assert row.arguments == "target_user uuid"
    # The function is owned by the role that applied the migration, so its
    # SECURITY DEFINER body runs with the auth-schema access that role has.
    assert row.owner == await db.scalar(text("SELECT current_user"))


async def test_public_and_supabase_api_roles_cannot_execute_the_function(db) -> None:
    public_grants = await db.scalar(
        text(
            "SELECT count(*) FROM pg_proc p, "
            "aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) acl "
            "WHERE p.oid = 'public.revoke_user_sessions(uuid)'::regprocedure "
            "AND acl.grantee = 0 AND acl.privilege_type = 'EXECUTE'"
        )
    )

    assert public_grants == 0
    for role in ("anon", "authenticated"):
        assert (
            await db.scalar(
                text(
                    "SELECT has_function_privilege("
                    ":role, 'public.revoke_user_sessions(uuid)', 'EXECUTE')"
                ),
                {"role": role},
            )
            is False
        )


async def test_runtime_role_can_execute_the_function_but_not_touch_auth_tables(
    db,
) -> None:
    target_id = await create_auth_user(db)
    await db.execute(
        text("INSERT INTO auth.sessions (user_id) VALUES (:id)"),
        {"id": target_id},
    )

    await db.execute(
        text(
            "DO $$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leafclutch_api') "
            "THEN CREATE ROLE leafclutch_api NOLOGIN; "
            "END IF; END $$;"
        )
    )
    # Model the runtime-role script: no auth schema, no auth table privileges,
    # USAGE on public and EXECUTE on the revocation function only.
    await db.execute(text("REVOKE ALL ON SCHEMA auth FROM leafclutch_api"))
    await db.execute(
        text("REVOKE ALL ON ALL TABLES IN SCHEMA auth FROM leafclutch_api")
    )
    await db.execute(text("GRANT USAGE ON SCHEMA public TO leafclutch_api"))
    await db.execute(
        text(
            "GRANT EXECUTE ON FUNCTION public.revoke_user_sessions(uuid) "
            "TO leafclutch_api"
        )
    )
    assert await db.scalar(
        text(
            "SELECT has_function_privilege('leafclutch_api', "
            "'public.revoke_user_sessions(uuid)', 'EXECUTE')"
        )
    )
    assert not await db.scalar(
        text("SELECT has_schema_privilege('leafclutch_api', 'auth', 'USAGE')")
    )

    await db.execute(text("SET LOCAL ROLE leafclutch_api"))
    try:
        revoked = await db.scalar(
            text("SELECT public.revoke_user_sessions(:id)"), {"id": target_id}
        )
        assert revoked == 1

        async with expect_db_error(db, "permission denied"):
            await db.execute(
                text("DELETE FROM auth.sessions WHERE user_id = :id"),
                {"id": target_id},
            )
        async with expect_db_error(db, "permission denied"):
            await db.scalar(text("SELECT count(*) FROM auth.sessions"))
        async with expect_db_error(db, "permission denied"):
            await db.scalar(text("SELECT user_id FROM auth.sessions"))
    finally:
        await db.execute(text("RESET ROLE"))

    assert (
        await db.scalar(
            text("SELECT count(*) FROM auth.sessions WHERE user_id = :id"),
            {"id": target_id},
        )
        == 0
    )


def test_runtime_role_script_grants_execute_and_no_auth_access() -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "create_runtime_role.sql"
    ).read_text()

    assert (
        "GRANT EXECUTE ON FUNCTION public.revoke_user_sessions(uuid) "
        "TO leafclutch_api;" in script
    )
    assert "GRANT USAGE ON SCHEMA auth" not in script
    assert "GRANT DELETE ON auth.sessions" not in script
    assert "GRANT SELECT (user_id) ON auth.sessions" not in script
    assert "has_function_privilege(" in script
    assert "format('auth.%I', table_name)" in script
    assert "PUBLIC can execute public.revoke_user_sessions(uuid)" in script

