#!/usr/bin/env bash
# Apply the local Supabase auth.users stub to an existing Docker volume.
# New volumes get it automatically from docker/init/01-supabase-auth-stub.sql.
set -euo pipefail

cd "$(dirname "$0")/.."
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U leafclutch -d leafclutch \
  < docker/init/01-supabase-auth-stub.sql
