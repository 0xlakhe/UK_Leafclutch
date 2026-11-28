-- Local development and test stub for the table Supabase Auth owns.
--
-- This file is mounted into the local Docker Postgres and is never executed
-- against a Supabase project. On Supabase, `auth.users` already exists and
-- Alembic only adds the foreign key from public.users.
--
-- The stub carries the columns this application and its tests touch. Do not
-- add Supabase internals here; the application never reads them.

CREATE SCHEMA IF NOT EXISTS auth;

CREATE TABLE IF NOT EXISTS auth.users (
    id uuid PRIMARY KEY,
    email text,
    created_at timestamptz NOT NULL DEFAULT now()
);
