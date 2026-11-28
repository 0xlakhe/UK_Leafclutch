-- Local development and test stub for the tables Supabase Auth owns.
--
-- This file is mounted into the local Docker Postgres and is never executed
-- against a Supabase project. On Supabase, `auth.users` and `auth.sessions`
-- already exist and Alembic only adds the foreign key from public.users.
--
-- The stub carries the columns this application and its tests touch. Do not
-- add Supabase internals here; the application never reads them, except for
-- deleting a disabled user's session rows.

CREATE SCHEMA IF NOT EXISTS auth;

CREATE TABLE IF NOT EXISTS auth.users (
    id uuid PRIMARY KEY,
    email text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auth.sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_auth_sessions_user_id ON auth.sessions (user_id);
