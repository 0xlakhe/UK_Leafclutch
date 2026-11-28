"""add a security-definer function that revokes one user's sessions

Revision ID: b4e7c2a9d1f5
Revises: 5f1c8a2d7b64
Create Date: 2026-11-28 23:30:00

Hosted Supabase's ``postgres`` role cannot grant ``USAGE`` on the ``auth``
schema, so the runtime role cannot delete ``auth.sessions`` directly. This
function owns that delete as the migration role instead. It is the only
``auth`` access the runtime role needs, and it is granted by
``scripts/create_runtime_role.sql`` rather than here, so the migration does not
depend on the runtime role existing yet.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "b4e7c2a9d1f5"
down_revision: Union[str, None] = "5f1c8a2d7b64"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FUNCTION_SQL = r"""
CREATE OR REPLACE FUNCTION public.revoke_user_sessions(target_user uuid)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    revoked integer;
BEGIN
    DELETE FROM auth.sessions WHERE user_id = target_user;
    GET DIAGNOSTICS revoked = ROW_COUNT;
    RETURN revoked;
END;
$$;
"""

RESTRICT_EXECUTE_SQL = r"""
DO $$
DECLARE
    role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY[
        'anon', 'authenticated', 'service_role'
    ] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format(
                'REVOKE ALL ON FUNCTION public.revoke_user_sessions(uuid)'
                ' FROM %I',
                role_name
            );
        END IF;
    END LOOP;
END;
$$;
"""


def upgrade() -> None:
    op.execute(FUNCTION_SQL)
    op.execute(
        "REVOKE ALL ON FUNCTION public.revoke_user_sessions(uuid) FROM PUBLIC"
    )
    op.execute(RESTRICT_EXECUTE_SQL)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.revoke_user_sessions(uuid)")
