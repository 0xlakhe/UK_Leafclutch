-- Least-privilege runtime role for the FastAPI API, email worker and retention job.
--
-- Run as the migration/owner role (Supabase `postgres`) after `alembic upgrade head`.
-- `MIGRATION_DATABASE_URL` is the SQLAlchemy URL, so strip `+asyncpg` (and any
-- asyncpg-only query parameter) for psql:
--
--   ADMIN_PSQL_URL="${MIGRATION_DATABASE_URL/postgresql+asyncpg/postgresql}"
--   read -rsp 'Runtime database password: ' RUNTIME_DB_PASSWORD; echo
--   psql "$ADMIN_PSQL_URL" \
--     --set=ON_ERROR_STOP=1 \
--     --set=runtime_password="$RUNTIME_DB_PASSWORD" \
--     --file=scripts/create_runtime_role.sql
--   unset RUNTIME_DB_PASSWORD ADMIN_PSQL_URL
--
-- The password is a psql variable and is never stored in this file, the
-- repository, shell history or a log. The script is idempotent: it creates the
-- role when absent, rotates the password on every run, and converges the
-- `public` grants.
--
-- Grants:
--   * CONNECT through PostgreSQL's PUBLIC grant; USAGE on `public`, no USAGE on
--     `auth` and no CREATE on the database or either schema
--   * SELECT, INSERT, UPDATE, DELETE on every `public` table (including
--     `alembic_version`, which the runtime never writes)
--   * USAGE, SELECT on every `public` sequence
--   * EXECUTE on `public.revoke_user_sessions(uuid)`, the SECURITY DEFINER
--     function that deletes one user's `auth.sessions` rows as the migration
--     role (revision `b4e7c2a9d1f5`)
--   * default privileges for future `public` tables and sequences created by
--     the role running this script (the migration role)
--   * no persistent DDL, no superuser, no CREATEDB/CREATEROLE/REPLICATION, and
--     no access to any `auth` table
--
-- The script never grants anything in the `auth` schema. Hosted Supabase's
-- `postgres` may not own that schema, and the SECURITY DEFINER function removes
-- the need. If an older run left `auth` grants on this role, the final check
-- fails closed; remove them as the `auth` schema owner (`supabase_admin`) or
-- recreate the role before rerunning. See docs/schema.md "Supabase and RLS
-- setup".
--
-- The role keeps BYPASSRLS because RLS stays enabled as an anonymous-access
-- backstop: `public` has no policies and the API authorises in the service
-- layer. RLS is not the Admin/Editor authorisation model.

\set ON_ERROR_STOP on

\if :{?runtime_password}
\else
    \warn 'runtime_password is required: pass -v runtime_password=...'
    DO $$ BEGIN RAISE EXCEPTION 'runtime_password is required'; END $$;
\endif

-- Create once; the ALTER below rotates the password and pins the attributes.
SELECT format(
    'CREATE ROLE %I WITH LOGIN BYPASSRLS NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION',
    'leafclutch_api'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leafclutch_api')
\gexec

ALTER ROLE leafclutch_api WITH
    LOGIN
    PASSWORD :'runtime_password'
    BYPASSRLS
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOREPLICATION;

-- Database-level privileges: PostgreSQL grants CONNECT to PUBLIC by default, and
-- a new role has no CREATE on the database. The final check rejects a manual
-- CREATE grant rather than revoking a database ACL the migration role may not
-- own. TEMPORARY also comes from PUBLIC; temp tables are session-local.
--
-- Schema-level privileges: USAGE only on `public`; CREATE is explicitly refused.
-- The role needs no `auth` schema access because the SECURITY DEFINER function
-- runs the session delete as the migration role.
REVOKE ALL ON SCHEMA public FROM leafclutch_api;
GRANT USAGE ON SCHEMA public TO leafclutch_api;

-- Application data. DELETE is required by the retention worker and an Admin
-- hard delete; the append-only triggers still block ordinary audit deletes.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM leafclutch_api;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM leafclutch_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO leafclutch_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO leafclutch_api;

-- Session revocation for a disabled staff user. The function is SECURITY
-- DEFINER and owned by the migration role, so this EXECUTE grant is the only
-- privilege the runtime role needs; it has no `auth` schema or table grant.
GRANT EXECUTE ON FUNCTION public.revoke_user_sessions(uuid) TO leafclutch_api;

-- Future tables and sequences created by the migration role in `public`.
-- Default privileges follow the role that runs this script, so run it as the
-- same role that applies Alembic revisions.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO leafclutch_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO leafclutch_api;

-- Fail closed instead of leaving a role that cannot disable a staff user or
-- that has broader `auth` access than the revocation function needs.
DO $$
DECLARE
    table_name text;
    privilege_name text;
BEGIN
    IF has_database_privilege(
        'leafclutch_api', current_database(), 'CREATE'
    ) THEN
        RAISE EXCEPTION
            'leafclutch_api has CREATE on the database';
    END IF;
    IF to_regprocedure('public.revoke_user_sessions(uuid)') IS NULL THEN
        RAISE EXCEPTION
            'public.revoke_user_sessions(uuid) is missing; run alembic upgrade head first';
    END IF;
    IF NOT has_function_privilege(
        'leafclutch_api', 'public.revoke_user_sessions(uuid)', 'EXECUTE'
    ) THEN
        RAISE EXCEPTION
            'leafclutch_api cannot execute public.revoke_user_sessions(uuid)';
    END IF;
    IF EXISTS (
        SELECT 1 FROM pg_proc
        WHERE oid = 'public.revoke_user_sessions(uuid)'::regprocedure
          AND (
              NOT prosecdef
              OR NOT (proconfig @> ARRAY['search_path=public, pg_temp'])
          )
    ) THEN
        RAISE EXCEPTION
            'public.revoke_user_sessions(uuid) must be SECURITY DEFINER with search_path=public, pg_temp';
    END IF;
    IF EXISTS (
        SELECT 1 FROM pg_proc p,
             aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) acl
        WHERE p.oid = 'public.revoke_user_sessions(uuid)'::regprocedure
          AND acl.grantee = 0
          AND acl.privilege_type = 'EXECUTE'
    ) THEN
        RAISE EXCEPTION
            'PUBLIC can execute public.revoke_user_sessions(uuid)';
    END IF;

    -- The function is the only `auth` access, so any direct privilege on an
    -- `auth` table is a fail-closed configuration error.
    FOR table_name IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'auth' AND c.relkind IN ('r', 'p')
    LOOP
        FOREACH privilege_name IN ARRAY ARRAY[
            'SELECT', 'INSERT', 'UPDATE', 'DELETE'
        ] LOOP
            IF has_table_privilege(
                'leafclutch_api',
                format('auth.%I', table_name),
                privilege_name
            ) THEN
                RAISE EXCEPTION
                    'leafclutch_api has % on auth.%',
                    privilege_name,
                    table_name;
            END IF;
        END LOOP;
    END LOOP;
END
$$;

-- Read-only summary for the operator; no password is returned.
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
FROM pg_roles
WHERE rolname = 'leafclutch_api';
