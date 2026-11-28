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
-- role when absent, rotates the password on every run, converges the `public`
-- grants and applies the `auth` grants.
--
-- Grants:
--   * CONNECT through PostgreSQL's PUBLIC grant; USAGE on `public` and `auth`
--   * SELECT, INSERT, UPDATE, DELETE on every `public` table (including
--     `alembic_version`, which the runtime never writes)
--   * USAGE, SELECT on every `public` sequence
--   * DELETE on `auth.sessions`, plus column-level SELECT on `user_id` because
--     PostgreSQL requires SELECT on columns read by the DELETE predicate
--   * default privileges for future `public` tables and sequences created by
--     the role running this script (the migration role)
--   * no persistent DDL, no superuser, no CREATEDB/CREATEROLE/REPLICATION, and
--     no access to any other `auth` table
--
-- The `public` grants are converged on every run. The `auth` grants are added
-- without revoking unrelated `auth` privileges, because a hosted Supabase
-- `postgres` may not own the `auth` schema. The final check fails closed if
-- `leafclutch_api` did not receive USAGE on `auth`; see the hosted-Supabase
-- note in `docs/schema.md` before retrying.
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
-- Schema-level privileges: USAGE only; CREATE is explicitly refused on
-- `public`. The `auth` USAGE grant may be a no-op on hosted Supabase; the
-- check at the end of this script catches that.
REVOKE ALL ON SCHEMA public FROM leafclutch_api;
GRANT USAGE ON SCHEMA public TO leafclutch_api;
GRANT USAGE ON SCHEMA auth TO leafclutch_api;

-- Application data. DELETE is required by the retention worker and an Admin
-- hard delete; the append-only triggers still block ordinary audit deletes.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM leafclutch_api;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM leafclutch_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO leafclutch_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO leafclutch_api;

-- The only `auth` access: disabling a staff user deletes their sessions.
-- PostgreSQL requires SELECT on the predicate column for DELETE, so grant it
-- at column level only; session tokens and every other auth table stay closed.
-- No broad revoke on `auth`: `postgres` may not own those tables on Supabase.
GRANT DELETE ON auth.sessions TO leafclutch_api;
GRANT SELECT (user_id) ON auth.sessions TO leafclutch_api;

-- Future tables and sequences created by the migration role in `public`.
-- Default privileges follow the role that runs this script, so run it as the
-- same role that applies Alembic revisions.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO leafclutch_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO leafclutch_api;

-- Fail closed instead of leaving a role that cannot disable a staff user.
-- Hosted Supabase's `postgres` has USAGE on `auth` without grant option, so the
-- GRANT above is a no-op there; see docs/schema.md "Supabase and RLS setup".
DO $$
BEGIN
    IF has_database_privilege(
        'leafclutch_api', current_database(), 'CREATE'
    ) THEN
        RAISE EXCEPTION
            'leafclutch_api has CREATE on the database';
    END IF;
    IF NOT has_schema_privilege('leafclutch_api', 'auth', 'USAGE') THEN
        RAISE EXCEPTION
            'leafclutch_api has no USAGE on schema auth; the migration role cannot grant it';
    END IF;
    IF NOT has_table_privilege('leafclutch_api', 'auth.sessions', 'DELETE') THEN
        RAISE EXCEPTION
            'leafclutch_api has no DELETE on auth.sessions';
    END IF;
    IF has_table_privilege('leafclutch_api', 'auth.users', 'SELECT')
       OR has_table_privilege('leafclutch_api', 'auth.users', 'INSERT')
       OR has_table_privilege('leafclutch_api', 'auth.users', 'UPDATE')
       OR has_table_privilege('leafclutch_api', 'auth.users', 'DELETE') THEN
        RAISE EXCEPTION
            'leafclutch_api has access to auth.users';
    END IF;
    IF has_table_privilege('leafclutch_api', 'auth.sessions', 'SELECT')
       OR has_table_privilege('leafclutch_api', 'auth.sessions', 'INSERT')
       OR has_table_privilege('leafclutch_api', 'auth.sessions', 'UPDATE') THEN
        RAISE EXCEPTION
            'leafclutch_api has more than DELETE on auth.sessions';
    END IF;
END
$$;

-- Read-only summary for the operator; no password is returned.
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
FROM pg_roles
WHERE rolname = 'leafclutch_api';
