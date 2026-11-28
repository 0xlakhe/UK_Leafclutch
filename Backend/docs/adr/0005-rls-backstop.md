# ADR 0005: RLS as a backstop

Status: accepted.

Every application table has deny-by-default RLS with no anon/authenticated policies, the Data API remains off, and FastAPI alone uses a server-only privileged role. Consequently Admin/Editor authorisation belongs in the application; RLS limits accidental public exposure rather than implementing staff permissions.
